"""Bins filling up, being emptied and reporting. Fixtures come from conftest.py."""

from collections import Counter, defaultdict

from conftest import EVENT_SPEC

from smart_waste_platform.generator.bins import COLLECTION_WEEKDAYS, BinHistory
from smart_waste_platform.generator.events import ITALY
from smart_waste_platform.generator.models import Attempt, TownData


def test_every_attempt_is_either_accepted_or_refused(
    attempts: tuple[Attempt, ...], history: BinHistory
) -> None:
    assert len(history.dropoffs) + len(history.refused) == len(attempts)


def test_full_bins_refusing_is_rare(attempts: tuple[Attempt, ...], history: BinHistory) -> None:
    assert len(history.refused) / len(attempts) < 0.01


def test_each_bin_counts_its_dropoffs_in_time_order_without_gaps(history: BinHistory) -> None:
    seqs_by_bin: dict[str, list[int]] = defaultdict(list)
    for dropoff in history.dropoffs:  # sorted by time
        seqs_by_bin[dropoff.device_id].append(dropoff.seq)
    for seqs in seqs_by_bin.values():
        assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))


def test_each_bin_counts_its_statuses_without_gaps(history: BinHistory) -> None:
    seqs_by_bin: dict[str, list[int]] = defaultdict(list)
    for status in history.statuses:
        seqs_by_bin[status.device_id].append(status.seq)
    for seqs in seqs_by_bin.values():
        assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))


def test_every_bin_reports_once_an_hour(town: TownData, history: BinHistory) -> None:
    hourly = Counter(s.device_id for s in history.statuses if s.reason != "full")
    assert len(hourly) == len(town.devices)
    assert set(hourly.values()) == {EVENT_SPEC.days * 24}


def test_fill_level_stays_between_0_and_100(history: BinHistory) -> None:
    assert all(0 <= s.fill_pct <= 100 for s in history.statuses)


def test_full_bins_send_a_full_status(history: BinHistory) -> None:
    full = [s for s in history.statuses if s.reason == "full"]
    assert full, "some bins should reach 90% before their collection day"
    assert all(s.fill_pct >= 90 for s in full)


def test_weak_batteries_report_low_battery_once(history: BinHistory) -> None:
    low = Counter(s.device_id for s in history.statuses if s.reason == "low_battery")
    assert low, "about 1 bin in 30 starts with a weak battery"
    assert set(low.values()) == {1}


def test_bins_are_emptied_only_on_their_collection_days_at_5(
    town: TownData, history: BinHistory
) -> None:
    fraction = {d.device_id: d.fraction for d in town.devices}
    assert history.collections
    for collection in history.collections:
        local = collection.ts.astimezone(ITALY)
        assert local.weekday() in COLLECTION_WEEKDAYS[fraction[collection.device_id]]
        assert local.hour == 5
