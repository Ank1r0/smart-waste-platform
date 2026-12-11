"""The MQTT stream: clean, and with faults. Fixtures come from conftest.py."""

import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta

import pytest
from conftest import EVENT_SPEC

from smart_waste_platform.generator.bins import BinHistory
from smart_waste_platform.generator.faults import LATE_AFTER, FaultSpec, build_stream
from smart_waste_platform.generator.messages import format_ts
from smart_waste_platform.generator.models import FRACTIONS, FaultRecord, Message, TownData

Stream = tuple[tuple[Message, ...], tuple[FaultRecord, ...]]

DROPOFF_FIELDS = {"v", "device_id", "seq", "card_id", "fraction", "ts", "fw"}
STATUS_FIELDS = {
    "v",
    "device_id",
    "seq",
    "fill_pct",
    "battery_v",
    "signal_dbm",
    "reason",
    "ts",
    "fw",
}
UTC_SECONDS = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


@pytest.fixture(scope="module")
def clean(town: TownData, history: BinHistory) -> Stream:
    return build_stream(town, history, EVENT_SPEC, FaultSpec.none(), random.Random(1))


@pytest.fixture(scope="module")
def faulty(town: TownData, history: BinHistory) -> Stream:
    return build_stream(town, history, EVENT_SPEC, FaultSpec(), random.Random(1))


def _kind(message: Message) -> str:
    return message.topic.rsplit("/", 1)[1]


def _parse(payload: str) -> dict[str, object] | None:
    try:
        parsed: dict[str, object] = json.loads(payload)
    except json.JSONDecodeError:
        return None
    return parsed


def _faults(stream: Stream, kind: str) -> list[FaultRecord]:
    return [f for f in stream[1] if f.fault == kind]


def _first_publish_of_each_dropoff(stream: Stream) -> dict[tuple[object, object], datetime]:
    """(device_id, seq) -> first publish time, for every readable drop-off message."""
    first: dict[tuple[object, object], datetime] = {}
    for message in stream[0]:
        payload = _parse(message.payload) if _kind(message) == "dropoff" else None
        if payload is not None:
            key = (payload["device_id"], payload["seq"])
            first[key] = min(first.get(key, message.publish_at), message.publish_at)
    return first


# --- Clean stream: one correct message per true event ---


def test_clean_stream_has_one_message_per_true_event(history: BinHistory, clean: Stream) -> None:
    messages, faults = clean
    assert faults == ()
    assert Counter(_kind(m) for m in messages) == {
        "dropoff": len(history.dropoffs),
        "status": len(history.statuses),
    }


def test_clean_dropoffs_match_the_truth_and_the_contract(
    history: BinHistory, clean: Stream
) -> None:
    truth = {(d.device_id, d.seq): d for d in history.dropoffs}
    for message in clean[0]:
        if _kind(message) != "dropoff":
            continue
        payload = _parse(message.payload)
        assert payload is not None
        dropoff = truth[(payload["device_id"], payload["seq"])]
        amount_field = "volume_l" if dropoff.volume_l is not None else "weight_g"
        assert set(payload) == DROPOFF_FIELDS | {amount_field}  # no household_id
        assert payload[amount_field] == (dropoff.volume_l or dropoff.weight_g)
        assert payload["card_id"] == dropoff.card_id
        assert payload["fraction"] == dropoff.fraction
        assert payload["ts"] == format_ts(dropoff.ts)
        assert UTC_SECONDS.fullmatch(str(payload["ts"]))
        assert message.topic == f"town/T01/bin/{dropoff.device_id}/dropoff"
        assert message.qos == 1
        assert dropoff.ts < message.publish_at <= dropoff.ts + timedelta(seconds=3)


def test_clean_statuses_follow_the_contract(clean: Stream) -> None:
    for message in clean[0]:
        if _kind(message) == "status":
            payload = _parse(message.payload)
            assert payload is not None
            assert set(payload) == STATUS_FIELDS
            assert message.qos == 0


# --- Faulty stream: every fault is real, logged, and roughly at its planned rate ---


def test_stream_is_in_publish_order(faulty: Stream) -> None:
    times = [m.publish_at for m in faulty[0]]
    assert times == sorted(times)


def test_duplicates_resend_exactly_the_same_payload(history: BinHistory, faulty: Stream) -> None:
    copies = Counter(m.payload for m in faulty[0] if _kind(m) == "dropoff")
    resent = sum(n - 1 for n in copies.values())
    duplicates = _faults(faulty, "duplicate")
    assert resent == len(duplicates)
    assert len(duplicates) / len(history.dropoffs) == pytest.approx(0.02, rel=0.25)


def test_malformed_payloads_are_not_json(faulty: Stream) -> None:
    unreadable = {m.payload for m in faulty[0] if _parse(m.payload) is None}
    assert len(unreadable) == len(_faults(faulty, "malformed_json")) > 0


def test_bad_values_break_the_contract(faulty: Stream) -> None:
    bad = set()
    for message in faulty[0]:
        payload = _parse(message.payload)
        if payload is None:
            continue
        if (
            payload.get("fraction", "secco") not in FRACTIONS
            or int(str(payload.get("volume_l", 0))) < 0
            or int(str(payload.get("weight_g", 0))) < 0
            or int(str(payload.get("fill_pct", 0))) > 100
        ):
            bad.add(message.payload)
    assert len(bad) == len(_faults(faulty, "bad_value")) > 0


def test_unknown_and_blocked_cards_appear_only_as_logged(town: TownData, faulty: Stream) -> None:
    known = {c.card_id for c in town.cards}
    blocked = {c.card_id for c in town.cards if c.status == "blocked"}
    unknown_used, blocked_used = set(), set()
    for message in faulty[0]:
        payload = _parse(message.payload) if _kind(message) == "dropoff" else None
        if payload is None:
            continue
        key = (payload["device_id"], payload["seq"])
        if payload["card_id"] not in known:
            unknown_used.add(key)
        elif payload["card_id"] in blocked:
            blocked_used.add(key)
    assert len(unknown_used) == len(_faults(faulty, "unknown_card")) > 0
    assert len(blocked_used) == len(_faults(faulty, "blocked_card")) > 0


def test_a_wrong_clock_shifts_every_timestamp_of_that_bin(
    history: BinHistory, faulty: Stream
) -> None:
    offsets = {f.device_id: f.offset_s for f in _faults(faulty, "clock_drift")}
    assert offsets
    truth = {(d.device_id, d.seq): d.ts for d in history.dropoffs}
    for message in faulty[0]:
        payload = _parse(message.payload) if _kind(message) == "dropoff" else None
        if payload is None or payload["device_id"] not in offsets:
            continue
        offset = offsets[str(payload["device_id"])]
        assert offset is not None
        true_ts = truth[(payload["device_id"], payload["seq"])]
        assert payload["ts"] == format_ts(true_ts + timedelta(seconds=offset))


def test_offline_bins_send_no_heartbeats_and_buffer_their_dropoffs(
    history: BinHistory, faulty: Stream
) -> None:
    outages = _faults(faulty, "outage")
    assert outages
    windows: dict[str, list[tuple[datetime, datetime]]] = {}
    for outage in outages:
        assert outage.start is not None and outage.end is not None
        windows.setdefault(outage.device_id, []).append((outage.start, outage.end))

    sent_statuses = {(s["device_id"], s["seq"]) for s in _readable_statuses(faulty)}
    for status in history.statuses:
        for start, end in windows.get(status.device_id, []):
            if start <= status.ts < end:
                assert (status.device_id, status.seq) not in sent_statuses

    published = _first_publish_of_each_dropoff(faulty)
    for dropoff in history.dropoffs:
        for start, end in windows.get(dropoff.device_id, []):
            key = (dropoff.device_id, dropoff.seq)
            if start <= dropoff.ts < end and key in published:
                assert published[key] > end


def test_late_records_point_to_dropoffs_published_over_an_hour_late(
    history: BinHistory, faulty: Stream
) -> None:
    truth = {(d.device_id, d.seq): d.ts for d in history.dropoffs}
    published = _first_publish_of_each_dropoff(faulty)
    late = _faults(faulty, "late")
    assert late
    for record in late:
        key = (record.device_id, record.seq)
        if key in published:  # unless the message was also cut off
            assert published[key] - truth[key] > LATE_AFTER


def _readable_statuses(stream: Stream) -> list[dict[str, object]]:
    readable = []
    for message in stream[0]:
        payload = _parse(message.payload) if _kind(message) == "status" else None
        if payload is not None:
            readable.append(payload)
    return readable
