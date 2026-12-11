"""The `town` fixture (the full Sandrigo-calibrated town) comes from conftest.py."""

import random
import re
from collections import Counter

from smart_waste_platform.generator import calibration
from smart_waste_platform.generator.models import FRACTIONS, TownData
from smart_waste_platform.generator.town import TownSpec, build_town


def test_same_seed_gives_identical_town() -> None:
    first = build_town(TownSpec(), random.Random(7))
    second = build_town(TownSpec(), random.Random(7))
    assert first.model_dump_json() == second.model_dump_json()


def test_different_seed_gives_different_town() -> None:
    first = build_town(TownSpec(), random.Random(1))
    second = build_town(TownSpec(), random.Random(2))
    assert first.model_dump_json() != second.model_dump_json()


def test_user_counts_match_sandrigo(town: TownData) -> None:
    domestic = Counter(h.members for h in town.households if h.kind == "domestic")
    assert dict(domestic) == calibration.DOMESTIC_HOUSEHOLDS_BY_SIZE
    kinds = Counter(h.kind for h in town.households)
    assert kinds["second_home"] == calibration.SECOND_HOMES
    assert kinds["non_domestic"] == 478


def test_business_areas_add_up_to_the_real_totals(town: TownData) -> None:
    for category in calibration.BUSINESS_CATEGORIES:
        users = [h for h in town.households if h.category == category.code]
        assert len(users) == category.users
        assert sum(h.area_m2 for h in users) == category.total_area_m2
        assert all(h.area_m2 > 0 for h in users)


def test_ids_are_unique_and_well_formed(town: TownData) -> None:
    id_lists = [
        ([h.household_id for h in town.households], r"H\d{5}"),
        ([c.card_id for c in town.cards], r"RF-[0-9A-F]{6}"),
        ([d.device_id for d in town.devices], r"B\d{3}"),
    ]
    for ids, pattern in id_lists:
        assert len(set(ids)) == len(ids)
        assert all(re.fullmatch(pattern, i) for i in ids)


def test_every_user_has_an_active_card(town: TownData) -> None:
    users_with_active_card = {c.household_id for c in town.cards if c.status == "active"}
    assert users_with_active_card == {h.household_id for h in town.households}


def test_blocked_cards_were_blocked_after_being_issued(town: TownData) -> None:
    blocked = [c for c in town.cards if c.status == "blocked"]
    assert blocked, "the default town blocks about 1% of cards"
    for card in blocked:
        assert card.blocked_at is not None
        assert card.issued_at < card.blocked_at


def test_every_zone_has_bins_for_every_fraction(town: TownData) -> None:
    spec = TownSpec()
    assert len(town.devices) == len(spec.zones) * len(FRACTIONS) * spec.bins_per_fraction_per_zone
    bins_per_zone_and_fraction = Counter((d.zone, d.fraction) for d in town.devices)
    assert set(bins_per_zone_and_fraction.values()) == {spec.bins_per_fraction_per_zone}


def test_residual_bin_type_decides_how_users_pay(town: TownData) -> None:
    residual_bin_by_zone = {zone.name: zone.residual_bin for zone in TownSpec().zones}
    for device in town.devices:
        if device.fraction == "secco":
            assert device.zone is not None
            assert device.type == residual_bin_by_zone[device.zone]
    for household in town.households:
        pays_per_kg = residual_bin_by_zone[household.zone] == "press_container"
        assert household.measure_mode == ("kg" if pays_per_kg else "unit")


def test_only_volume_bins_have_an_opening_volume(town: TownData) -> None:
    for device in town.devices:
        if device.type == "press_container":
            assert device.opening_volume_l is None
        else:
            assert device.opening_volume_l is not None and device.opening_volume_l > 0


def test_tiny_town_for_fast_tests() -> None:
    spec = TownSpec(
        domestic_by_size={1: 5, 3: 5},
        second_homes=1,
        business_categories=calibration.BUSINESS_CATEGORIES[:2],  # 13 + 6 users
        bins_per_fraction_per_zone=1,
    )
    data = build_town(spec, random.Random(0))
    assert len(data.households) == 10 + 1 + 13 + 6
    assert len(data.devices) == len(spec.zones) * len(FRACTIONS)
