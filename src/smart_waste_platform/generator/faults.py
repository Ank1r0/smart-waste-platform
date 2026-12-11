"""Turn the truth into the MQTT stream a real town would produce, faults included.

Bin faults change how a bin behaves for a while:
- a wrong clock: every timestamp it sends is off by the same amount
- an outage (no network): no heartbeats, and its drop-offs are sent in one burst when it's back

Message faults hit single messages:
- a duplicate (QoS 1 resend), broken JSON, a bad value, an unknown or a blocked card

Every fault goes into the fault log, with what the platform is expected to do about it.
Rates follow SPEC §7. Set them all to zero with FaultSpec.none() for a clean stream.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Self

from smart_waste_platform.generator.bins import BinHistory
from smart_waste_platform.generator.events import EventSpec, local_midnight
from smart_waste_platform.generator.messages import dropoff_payload, encode, status_payload, topic
from smart_waste_platform.generator.models import (
    Device,
    FaultKind,
    FaultRecord,
    Message,
    TownData,
)

LATE_AFTER = timedelta(hours=1)  # message contract §7

EXPECTED: dict[FaultKind, str] = {
    "duplicate": "stored once, duplicate count + 1",
    "outage": "no heartbeats in this window: offline alert after 3 missed heartbeats",
    "late": "stored with the late flag, counted in the month it happened",
    "malformed_json": "dead_letter: invalid_json",
    "bad_value": "dead_letter: schema_error",
    "unknown_card": "stored, flagged unknown_card, not billable",
    "blocked_card": "stored, flagged blocked_card, not billable",
    "clock_drift": "clock_drift alert; drop-off times corrected by the measured offset",
}


@dataclass(frozen=True)
class FaultSpec:
    duplicate: float = 0.02  # share of drop-off messages sent twice
    outage_per_bin_day: float = 0.01  # chance a bin loses its network on a given day
    malformed_json: float = 0.003  # share of messages cut off
    bad_value: float = 0.002  # share of messages with a value outside the contract
    unknown_card: float = 0.003  # share of drop-offs with a card the town never issued
    blocked_card: float = 0.002  # share of drop-offs with a blocked card
    clock_drift_bins: float = 1 / 30  # share of bins with a wrong clock

    @classmethod
    def none(cls) -> Self:
        return cls(0, 0, 0, 0, 0, 0, 0)


@dataclass(frozen=True)
class _Outage:
    start: datetime
    end: datetime


def build_stream(
    town: TownData,
    history: BinHistory,
    event_spec: EventSpec,
    spec: FaultSpec,
    rng: random.Random,
) -> tuple[tuple[Message, ...], tuple[FaultRecord, ...]]:
    devices = {d.device_id: d for d in town.devices}
    town_id = town.town.town_id
    log: list[FaultRecord] = []
    clock_offsets = _plan_clock_drift(town.devices, spec, rng, log)
    outages = _plan_outages(town.devices, event_spec, spec, rng, log)
    known_cards = {c.card_id for c in town.cards}  # only for lookups, never iterated
    blocked_cards = [c.card_id for c in town.cards if c.status == "blocked"]

    messages: list[Message] = []
    sent_after_outage: dict[tuple[str, datetime], int] = {}
    for dropoff in history.dropoffs:
        device_id = dropoff.device_id
        payload = dropoff_payload(
            dropoff, devices[device_id].firmware or "", clock_offsets.get(device_id, 0)
        )
        publish_at = dropoff.ts + _network_delay(rng)
        outage = _outage_at(dropoff.ts, outages.get(device_id, []))
        if outage is not None:
            # Saved on the bin, then sent in order, one per second, when the network is back.
            key = (device_id, outage.start)
            sent_after_outage[key] = sent_after_outage.get(key, 0) + 1
            publish_at = outage.end + timedelta(seconds=sent_after_outage[key])
            delay = publish_at - dropoff.ts
            if delay > LATE_AFTER:
                log.append(_record("late", device_id, "dropoff", dropoff.seq, f"{delay} late"))

        text, fault = _break_dropoff(payload, spec, known_cards, blocked_cards, rng)
        if fault is not None:
            log.append(_record(fault[0], device_id, "dropoff", dropoff.seq, fault[1]))
        message = Message(
            publish_at=publish_at, topic=topic(town_id, device_id, "dropoff"), qos=1, payload=text
        )
        messages.append(message)

        if rng.random() < spec.duplicate:
            resend_after = timedelta(seconds=rng.randint(1, 30))
            messages.append(message.model_copy(update={"publish_at": publish_at + resend_after}))
            log.append(
                _record(
                    "duplicate", device_id, "dropoff", dropoff.seq, f"resent {resend_after} later"
                )
            )

    for reading in history.statuses:
        device_id = reading.device_id
        if _outage_at(reading.ts, outages.get(device_id, [])) is not None:
            continue  # heartbeats are only sent live, so they're lost during an outage
        payload = status_payload(
            reading, devices[device_id].firmware or "", clock_offsets.get(device_id, 0)
        )
        text, fault = _break_status(payload, spec, rng)
        if fault is not None:
            log.append(_record(fault[0], device_id, "status", reading.seq, fault[1]))
        messages.append(
            Message(
                publish_at=reading.ts + _network_delay(rng),
                topic=topic(town_id, device_id, "status"),
                qos=0,
                payload=text,
            )
        )

    messages.sort(key=lambda m: (m.publish_at, m.topic, m.payload))
    return tuple(messages), tuple(log)


def _record(
    fault: FaultKind,
    device_id: str,
    message: Literal["dropoff", "status"],
    seq: int,
    detail: str,
) -> FaultRecord:
    return FaultRecord(
        fault=fault,
        device_id=device_id,
        message=message,
        seq=seq,
        detail=detail,
        expected=EXPECTED[fault],
    )


def _network_delay(rng: random.Random) -> timedelta:
    """Time from the event to the broker over a mobile network."""
    return timedelta(milliseconds=rng.randint(500, 3000))


def _plan_clock_drift(
    devices: tuple[Device, ...], spec: FaultSpec, rng: random.Random, log: list[FaultRecord]
) -> dict[str, int]:
    offsets: dict[str, int] = {}
    for device in devices:
        if rng.random() < spec.clock_drift_bins:
            offset = rng.choice((-1, 1)) * rng.randint(600, 7200)  # 10 minutes to 2 hours
            offsets[device.device_id] = offset
            direction = "fast" if offset > 0 else "slow"
            log.append(
                FaultRecord(
                    fault="clock_drift",
                    device_id=device.device_id,
                    offset_s=offset,
                    detail=f"clock {abs(offset)} s {direction}",
                    expected=EXPECTED["clock_drift"],
                )
            )
    return offsets


def _plan_outages(
    devices: tuple[Device, ...],
    event_spec: EventSpec,
    spec: FaultSpec,
    rng: random.Random,
    log: list[FaultRecord],
) -> dict[str, list[_Outage]]:
    outages: dict[str, list[_Outage]] = {}
    for device in devices:
        windows: list[_Outage] = []
        for day_number in range(event_spec.days):
            if rng.random() >= spec.outage_per_bin_day:
                continue
            day = event_spec.start + timedelta(days=day_number)
            start = local_midnight(day) + timedelta(seconds=rng.randrange(86_400))
            # ESTIMATE: most outages are short (10 minutes to 2 hours), some last up to 2 days.
            short = rng.random() < 0.8
            minutes = rng.randint(10, 120) if short else rng.randint(180, 2880)
            if windows and start < windows[-1].end:
                continue  # still offline from the previous outage
            outage = _Outage(start, start + timedelta(minutes=minutes))
            windows.append(outage)
            log.append(
                FaultRecord(
                    fault="outage",
                    device_id=device.device_id,
                    start=outage.start,
                    end=outage.end,
                    detail=f"no network for {minutes} minutes",
                    expected=EXPECTED["outage"],
                )
            )
        if windows:
            outages[device.device_id] = windows
    return outages


def _outage_at(ts: datetime, windows: list[_Outage]) -> _Outage | None:
    for window in windows:
        if window.start <= ts < window.end:
            return window
    return None


def _break_dropoff(
    payload: dict[str, object],
    spec: FaultSpec,
    known_cards: set[str],
    blocked_cards: list[str],
    rng: random.Random,
) -> tuple[str, tuple[FaultKind, str] | None]:
    """Maybe break one drop-off message. At most one fault per message."""
    roll = rng.random()
    limit = spec.malformed_json
    if roll < limit:
        return _cut_off(encode(payload), rng), ("malformed_json", "payload cut off")
    limit += spec.bad_value
    if roll < limit:
        bad = dict(payload)
        if rng.random() < 0.5:
            bad["fraction"] = "metallo"
            return encode(bad), ("bad_value", "fraction 'metallo' does not exist")
        amount_field = "volume_l" if "volume_l" in bad else "weight_g"
        bad[amount_field] = -20
        return encode(bad), ("bad_value", f"{amount_field} -20")
    limit += spec.unknown_card
    if roll < limit:
        card_id = _unknown_card_id(known_cards, rng)
        return encode({**payload, "card_id": card_id}), ("unknown_card", f"card {card_id}")
    limit += spec.blocked_card
    if roll < limit and blocked_cards:
        card_id = rng.choice(blocked_cards)
        return encode({**payload, "card_id": card_id}), ("blocked_card", f"card {card_id}")
    return encode(payload), None


def _break_status(
    payload: dict[str, object], spec: FaultSpec, rng: random.Random
) -> tuple[str, tuple[FaultKind, str] | None]:
    """Maybe break one status message. At most one fault per message."""
    roll = rng.random()
    if roll < spec.malformed_json:
        return _cut_off(encode(payload), rng), ("malformed_json", "payload cut off")
    if roll < spec.malformed_json + spec.bad_value:
        return encode({**payload, "fill_pct": 140}), ("bad_value", "fill_pct 140")
    return encode(payload), None


def _cut_off(text: str, rng: random.Random) -> str:
    """Lose the end of the message, like a broken transmission.

    The cut is always after the `seq` field and the first letters of the next key, so the
    broken text still shows which bin and message it was, and no two broken messages are equal.
    Any JSON object cut before its closing brace is invalid JSON.
    """
    after_seq = text.index(",", text.index('"seq":')) + 3
    return text[: rng.randint(after_seq, len(text) - 2)]


def _unknown_card_id(known_cards: set[str], rng: random.Random) -> str:
    while True:
        card_id = f"RF-{rng.getrandbits(24):06X}"
        if card_id not in known_cards:
            return card_id
