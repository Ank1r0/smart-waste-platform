"""Simulate each street bin over time.

A bin fills up with drop-offs, is emptied on its collection days, and reports its status every
hour. A full bin refuses to open. When it reaches 90% it sends an extra "full" status, and when
its battery gets low it sends a "low_battery" status once.

The output is the truth: accepted drop-offs (numbered with the bin's `seq`), refused attempts,
status readings and collections. Numbers marked ESTIMATE are not from a source and can be tuned.
"""

import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Literal

from smart_waste_platform.generator.events import ITALY, EventSpec, local_midnight
from smart_waste_platform.generator.models import (
    Attempt,
    Collection,
    Device,
    DropOff,
    Fraction,
    StatusReading,
    StatusReason,
    TownData,
)

# ESTIMATE: collection weekdays per waste type (0 = Monday).
COLLECTION_WEEKDAYS: dict[Fraction, tuple[int, ...]] = {
    "secco": (2,),  # Wednesday
    "umido": (0, 3),  # Monday, Thursday
    "carta": (1, 4),  # Tuesday, Friday
    "plastica": (1, 5),  # Tuesday, Saturday
    "vetro": (4,),  # Friday
}


@dataclass(frozen=True)
class BinSpec:
    collection_weekdays: dict[Fraction, tuple[int, ...]] = field(
        default_factory=lambda: dict(COLLECTION_WEEKDAYS)
    )
    collection_hour: int = 5  # Italian time, before the first drop-offs at 6:00
    full_pct: int = 90  # a "full" status is sent when the fill level reaches this
    press_max_load_kg: int = 1000  # ESTIMATE: what a press container can hold
    low_battery_v: float = 3.45
    weak_battery_share: float = 1 / 30  # ESTIMATE: bins starting with a weak battery


@dataclass(frozen=True)
class BinHistory:
    dropoffs: tuple[DropOff, ...]
    refused: tuple[Attempt, ...]
    statuses: tuple[StatusReading, ...]
    collections: tuple[Collection, ...]


def simulate_bins(
    town: TownData,
    attempts: tuple[Attempt, ...],
    event_spec: EventSpec,
    spec: BinSpec,
    rng: random.Random,
) -> BinHistory:
    attempts_by_bin: dict[str, list[Attempt]] = {}
    for attempt in attempts:
        attempts_by_bin.setdefault(attempt.device_id, []).append(attempt)

    dropoffs: list[DropOff] = []
    refused: list[Attempt] = []
    statuses: list[StatusReading] = []
    collections: list[Collection] = []
    for device in town.devices:
        if device.zone is None:
            continue  # household bins are emptied by truck, not simulated here
        simulator = _BinSimulator(device, spec, rng)
        simulator.run(attempts_by_bin.get(device.device_id, []), event_spec)
        dropoffs.extend(simulator.dropoffs)
        refused.extend(simulator.refused)
        statuses.extend(simulator.statuses)
        collections.extend(simulator.collections)

    return BinHistory(
        dropoffs=tuple(sorted(dropoffs, key=lambda d: (d.ts, d.device_id, d.seq))),
        refused=tuple(sorted(refused, key=lambda a: (a.ts, a.device_id, a.household_id))),
        statuses=tuple(sorted(statuses, key=lambda s: (s.ts, s.device_id, s.seq))),
        collections=tuple(sorted(collections, key=lambda c: (c.ts, c.device_id))),
    )


@dataclass(frozen=True)
class _Tick:
    """One thing that happens to a bin at a moment in time."""

    ts: datetime
    kind: Literal["collection", "attempt", "heartbeat"]
    attempt: Attempt | None = None


# When two things happen at the same second: empty first, then drop-offs, then report.
_TICK_ORDER = {"collection": 0, "attempt": 1, "heartbeat": 2}


class _BinSimulator:
    """The state of one bin, changed tick by tick."""

    def __init__(self, device: Device, spec: BinSpec, rng: random.Random) -> None:
        self.device = device
        self.spec = spec
        self.rng = rng
        self.is_press = device.type == "press_container"
        # Volume bins count litres. Press containers count grams.
        self.capacity = spec.press_max_load_kg * 1000 if self.is_press else device.capacity_l
        self.fill = round(self.capacity * rng.uniform(0.0, 0.4))  # ESTIMATE: starting fill
        self.next_seq = rng.randint(1_000, 50_000)  # the bins have been counting since 2024
        self.next_status_seq = rng.randint(1_000, 20_000)
        weak = rng.random() < spec.weak_battery_share
        self.battery_v = rng.uniform(3.46, 3.52) if weak else rng.uniform(3.75, 4.10)
        self.drain_per_hour = 0.0003 if weak else rng.uniform(0.0001, 0.0002)
        self.signal_dbm = rng.randint(-105, -70)
        self.full_sent = False
        self.low_battery_sent = False

        self.dropoffs: list[DropOff] = []
        self.refused: list[Attempt] = []
        self.statuses: list[StatusReading] = []
        self.collections: list[Collection] = []

    def run(self, attempts: list[Attempt], event_spec: EventSpec) -> None:
        ticks = [_Tick(a.ts, "attempt", a) for a in attempts]
        ticks += self._collection_ticks(event_spec)
        ticks += self._heartbeat_ticks(event_spec)
        ticks.sort(key=lambda t: (t.ts, _TICK_ORDER[t.kind]))  # stable: keeps attempt order
        for tick in ticks:
            if tick.kind == "collection":
                self._collect(tick.ts)
            elif tick.kind == "heartbeat":
                self._heartbeat(tick.ts)
            elif tick.attempt is not None:
                self._try_open(tick.attempt)

    def _collection_ticks(self, event_spec: EventSpec) -> list[_Tick]:
        weekdays = self.spec.collection_weekdays[self.device.fraction]
        ticks: list[_Tick] = []
        for day_number in range(event_spec.days):
            day = event_spec.start + timedelta(days=day_number)
            if day.weekday() in weekdays:
                local = datetime.combine(
                    day, time(self.spec.collection_hour, self.rng.randrange(50)), tzinfo=ITALY
                )
                ticks.append(_Tick(local.astimezone(UTC), "collection"))
        return ticks

    def _heartbeat_ticks(self, event_spec: EventSpec) -> list[_Tick]:
        """One heartbeat per hour, always at the same minute and second for this bin."""
        start = local_midnight(event_spec.start)
        end = local_midnight(event_spec.start + timedelta(days=event_spec.days))
        ts = start + timedelta(seconds=self.rng.randrange(3600))
        ticks: list[_Tick] = []
        while ts < end:
            ticks.append(_Tick(ts, "heartbeat"))
            ts += timedelta(hours=1)
        return ticks

    def _collect(self, ts: datetime) -> None:
        if self.is_press:
            self.collections.append(
                Collection(device_id=self.device.device_id, ts=ts, weight_g=self.fill)
            )
        else:
            self.collections.append(
                Collection(device_id=self.device.device_id, ts=ts, volume_l=self.fill)
            )
        self.fill = 0
        self.full_sent = False

    def _try_open(self, attempt: Attempt) -> None:
        amount = attempt.weight_g if self.is_press else attempt.volume_l
        if amount is None:
            raise ValueError(f"attempt at {attempt.device_id} has no amount")
        if self.fill + amount > self.capacity:
            self.refused.append(attempt)  # the bin is full: the lid stays closed
            return
        self.fill += amount
        self.dropoffs.append(
            DropOff(
                device_id=attempt.device_id,
                seq=self.next_seq,
                ts=attempt.ts,
                household_id=attempt.household_id,
                card_id=attempt.card_id,
                fraction=attempt.fraction,
                volume_l=attempt.volume_l,
                weight_g=attempt.weight_g,
            )
        )
        self.next_seq += 1
        if not self.full_sent and self._fill_pct() >= self.spec.full_pct:
            self.full_sent = True
            self._report(attempt.ts + timedelta(seconds=5), "full")

    def _heartbeat(self, ts: datetime) -> None:
        self.battery_v -= self.drain_per_hour
        reason: StatusReason = "periodic"
        if not self.low_battery_sent and self.battery_v < self.spec.low_battery_v:
            self.low_battery_sent = True
            reason = "low_battery"
        self._report(ts, reason)

    def _report(self, ts: datetime, reason: StatusReason) -> None:
        self.statuses.append(
            StatusReading(
                device_id=self.device.device_id,
                seq=self.next_status_seq,
                ts=ts,
                fill_pct=self._fill_pct(),
                battery_v=round(self.battery_v, 2),
                signal_dbm=self.signal_dbm + self.rng.randint(-3, 3),
                reason=reason,
            )
        )
        self.next_status_seq += 1

    def _fill_pct(self) -> int:
        return min(100, round(100 * self.fill / self.capacity))
