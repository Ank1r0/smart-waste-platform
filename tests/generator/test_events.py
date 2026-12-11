"""Attempts: who tries to throw what, where and when. Fixtures come from conftest.py."""

import random
from collections import Counter
from datetime import timedelta

import pytest
from conftest import EVENT_SPEC

from smart_waste_platform.generator.events import (
    ITALY,
    WEEKLY_RATE,
    EventSpec,
    generate_attempts,
)
from smart_waste_platform.generator.models import Attempt, TownData


def test_same_seed_gives_identical_attempts(town: TownData) -> None:
    first = generate_attempts(town, EventSpec(days=3), random.Random(7))
    second = generate_attempts(town, EventSpec(days=3), random.Random(7))
    assert first == second


def test_attempts_are_sorted_by_time(attempts: tuple[Attempt, ...]) -> None:
    times = [a.ts for a in attempts]
    assert times == sorted(times)


def test_attempts_happen_in_the_simulated_days_and_never_at_night(
    attempts: tuple[Attempt, ...],
) -> None:
    last_day = EVENT_SPEC.start + timedelta(days=EVENT_SPEC.days - 1)
    for attempt in attempts:
        local = attempt.ts.astimezone(ITALY)
        assert EVENT_SPEC.start <= local.date() <= last_day
        assert local.hour >= 6


def test_only_households_use_street_bins_not_businesses(
    town: TownData, attempts: tuple[Attempt, ...]
) -> None:
    kind = {h.household_id: h.kind for h in town.households}
    assert {kind[a.household_id] for a in attempts} == {"domestic", "second_home"}


def test_attempts_use_a_bin_in_the_users_zone_for_that_waste_type(
    town: TownData, attempts: tuple[Attempt, ...]
) -> None:
    zone = {h.household_id: h.zone for h in town.households}
    devices = {d.device_id: d for d in town.devices}
    for attempt in attempts:
        device = devices[attempt.device_id]
        assert device.zone == zone[attempt.household_id]
        assert device.fraction == attempt.fraction


def test_volume_bins_get_litres_and_press_containers_get_grams(
    town: TownData, attempts: tuple[Attempt, ...]
) -> None:
    devices = {d.device_id: d for d in town.devices}
    for attempt in attempts:
        device = devices[attempt.device_id]
        if device.type == "press_container":
            assert attempt.volume_l is None
            assert attempt.weight_g is not None and 1000 <= attempt.weight_g <= 6000
        else:
            assert attempt.weight_g is None
            assert attempt.volume_l == device.opening_volume_l


def test_cards_used_are_the_households_own_active_cards(
    town: TownData, attempts: tuple[Attempt, ...]
) -> None:
    active = {(c.card_id, c.household_id) for c in town.cards if c.status == "active"}
    assert all((a.card_id, a.household_id) in active for a in attempts)


def test_residual_rate_matches_the_sandrigo_calibration(
    town: TownData, attempts: tuple[Attempt, ...]
) -> None:
    """A 3-person household drops residual waste about once a week."""
    three_person = {
        h.household_id for h in town.households if h.kind == "domestic" and h.members == 3
    }
    count = sum(1 for a in attempts if a.fraction == "secco" and a.household_id in three_person)
    per_week = count / len(three_person) / (EVENT_SPEC.days / 7)
    base, per_member = WEEKLY_RATE["secco"]
    assert per_week == pytest.approx(base + per_member * 3, rel=0.1)


def test_weekends_are_busier_than_weekdays(attempts: tuple[Attempt, ...]) -> None:
    per_day = Counter(a.ts.astimezone(ITALY).date() for a in attempts)
    weekend = [n for day, n in per_day.items() if day.weekday() >= 5]
    weekday = [n for day, n in per_day.items() if day.weekday() < 5]
    assert sum(weekend) / len(weekend) > sum(weekday) / len(weekday)
