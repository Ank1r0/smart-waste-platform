"""Build the fake town: households, cards and street bins.

All randomness comes from the `rng` passed in, so the same seed always gives the same town.
Numbers marked ESTIMATE are not from a source and can be tuned.
"""

import random
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from smart_waste_platform.generator import calibration
from smart_waste_platform.generator.calibration import BusinessCategory
from smart_waste_platform.generator.models import (
    FRACTIONS,
    Card,
    Device,
    DeviceType,
    Fraction,
    Household,
    HouseholdKind,
    Location,
    MeasureMode,
    Town,
    TownData,
)


@dataclass(frozen=True)
class ZoneSpec:
    """A part of town. All its residual-waste bins are of one type."""

    name: str
    residual_bin: DeviceType
    share: float  # share of users living here
    lat_offset: float  # position north (+) or south (-) of the town centre


# ESTIMATE: three zones, so all three residual bin types exist in one town.
DEFAULT_ZONES: tuple[ZoneSpec, ...] = (
    ZoneSpec("centro", "underground", 0.3, 0.0),
    ZoneSpec("nord", "volume_limiter", 0.4, 0.012),
    ZoneSpec("sud", "press_container", 0.3, -0.012),
)

# ESTIMATE: bin settings.
CAPACITY_L: dict[DeviceType, int] = {
    "volume_limiter": 2400,
    "underground": 5000,
    "press_container": 5000,
}
OPENING_VOLUME_L: dict[Fraction, int] = {
    "secco": 20,
    "umido": 10,
    "carta": 30,
    "plastica": 30,
    "vetro": 20,
}
FIRMWARE: dict[DeviceType, str] = {
    "volume_limiter": "2.4.1",
    "underground": "2.4.1",
    "press_container": "3.1.0",
}
STATUS_INTERVAL_MIN = 60
INSTALLED_AT = datetime(2024, 3, 1, tzinfo=UTC)
FIRST_START_DATE = date(2005, 1, 1)


@dataclass(frozen=True)
class TownSpec:
    """What to build. The defaults are the Sandrigo-calibrated town; tests use smaller ones."""

    town_id: str = "T01"
    name: str = "Sandrigo (synthetic)"
    # Everyone moved in, and every lost card was blocked, before this date.
    as_of: date = date(2026, 1, 1)
    domestic_by_size: dict[int, int] = field(
        default_factory=lambda: dict(calibration.DOMESTIC_HOUSEHOLDS_BY_SIZE)
    )
    second_homes: int = calibration.SECOND_HOMES
    business_categories: tuple[BusinessCategory, ...] = calibration.BUSINESS_CATEGORIES
    zones: tuple[ZoneSpec, ...] = DEFAULT_ZONES
    # ESTIMATE: 10 bins per waste type per zone = 150 street bins, about one per 20 households.
    # With fewer, bins overflow between collections.
    bins_per_fraction_per_zone: int = 10
    second_card_share: float = 0.5  # ESTIMATE: households with 3+ members that get a second card
    blocked_card_share: float = 0.01  # ESTIMATE: cards lost and blocked, each one replaced


@dataclass(frozen=True)
class _UserDraft:
    """A household before it gets an id, a zone and a start date."""

    kind: HouseholdKind
    members: int | None
    category: str | None
    area_m2: Decimal


def build_town(spec: TownSpec, rng: random.Random) -> TownData:
    town = Town(town_id=spec.town_id, name=spec.name, province="VI", timezone="Europe/Rome")
    households = _build_households(spec, rng)
    cards = _build_cards(spec, households, rng)
    devices = _build_devices(spec, rng)
    return TownData(town=town, households=households, cards=cards, devices=devices)


def _build_households(spec: TownSpec, rng: random.Random) -> tuple[Household, ...]:
    drafts: list[_UserDraft] = []
    for members, count in sorted(spec.domestic_by_size.items()):
        for _ in range(count):
            area = _random_area(rng, mean=55 + 15 * members, sd=20)  # ESTIMATE
            drafts.append(_UserDraft("domestic", members, None, area))
    for _ in range(spec.second_homes):
        # Second homes are billed like a 1-member household (Sandrigo rule).
        drafts.append(_UserDraft("second_home", 1, None, _random_area(rng, mean=70, sd=20)))
    for category in spec.business_categories:
        for area in _split_area(category.total_area_m2, category.users, rng):
            drafts.append(_UserDraft("non_domestic", None, category.code, area))

    # Shuffle, so the ids don't reveal the order the users were created in.
    rng.shuffle(drafts)

    zone_weights = [zone.share for zone in spec.zones]
    days_before_as_of = (spec.as_of - FIRST_START_DATE).days
    households: list[Household] = []
    for number, draft in enumerate(drafts, start=1):
        zone = rng.choices(spec.zones, weights=zone_weights)[0]
        households.append(
            Household(
                household_id=f"H{number:05d}",
                town_id=spec.town_id,
                kind=draft.kind,
                members=draft.members,
                category=draft.category,
                area_m2=draft.area_m2,
                zone=zone.name,
                measure_mode=_measure_mode(zone.residual_bin),
                start_date=FIRST_START_DATE + timedelta(days=rng.randrange(days_before_as_of)),
            )
        )
    return tuple(households)


def _random_area(rng: random.Random, mean: float, sd: float) -> Decimal:
    """A floor area in whole m², kept between 30 and 250."""
    return Decimal(min(250, max(30, round(rng.gauss(mean, sd)))))


def _split_area(total: Decimal, users: int, rng: random.Random) -> list[Decimal]:
    """Split a category's real total area among its users. The parts add up exactly to the total."""
    if users == 0:
        return []
    # Lognormal weights: most businesses are small, a few are big.
    weights = [rng.lognormvariate(0, 0.8) for _ in range(users)]
    weight_sum = sum(weights)
    cent = Decimal("0.01")
    parts = [
        (total * Decimal(weight / weight_sum)).quantize(cent, rounding=ROUND_HALF_UP)
        for weight in weights[:-1]
    ]
    parts.append(total - sum(parts, Decimal(0)))  # the last one absorbs the rounding
    return parts


def _measure_mode(residual_bin: DeviceType) -> MeasureMode:
    """Press containers weigh the waste, so users there pay per kg. Everyone else pays per unit."""
    return "kg" if residual_bin == "press_container" else "unit"


def _build_cards(
    spec: TownSpec, households: tuple[Household, ...], rng: random.Random
) -> tuple[Card, ...]:
    as_of = datetime.combine(spec.as_of, time(), tzinfo=UTC)
    used_ids: set[str] = set()  # only for checking uniqueness, never iterated (keeps output stable)
    cards: list[Card] = []
    for household in households:
        card_count = 1
        if (household.members or 0) >= 3 and household.kind == "domestic":
            if rng.random() < spec.second_card_share:
                card_count = 2
        for _ in range(card_count):
            issued_at = datetime.combine(
                household.start_date, time(hour=rng.randint(7, 17)), tzinfo=UTC
            )
            if rng.random() < spec.blocked_card_share:
                seconds_until_as_of = int((as_of - issued_at).total_seconds())
                blocked_at = issued_at + timedelta(seconds=rng.randrange(1, seconds_until_as_of))
                cards.append(
                    Card(
                        card_id=_new_card_id(rng, used_ids),
                        household_id=household.household_id,
                        status="blocked",
                        issued_at=issued_at,
                        blocked_at=blocked_at,
                    )
                )
                # The replacement card is issued the moment the old one is blocked.
                issued_at = blocked_at
            cards.append(
                Card(
                    card_id=_new_card_id(rng, used_ids),
                    household_id=household.household_id,
                    status="active",
                    issued_at=issued_at,
                )
            )
    return tuple(cards)


def _new_card_id(rng: random.Random, used_ids: set[str]) -> str:
    while True:
        card_id = f"RF-{rng.getrandbits(24):06X}"
        if card_id not in used_ids:
            used_ids.add(card_id)
            return card_id


def _build_devices(spec: TownSpec, rng: random.Random) -> tuple[Device, ...]:
    devices: list[Device] = []
    for zone in spec.zones:
        for fraction in FRACTIONS:
            bin_type: DeviceType = zone.residual_bin if fraction == "secco" else "volume_limiter"
            for _ in range(spec.bins_per_fraction_per_zone):
                lat = calibration.TOWN_CENTRE_LAT + zone.lat_offset + rng.uniform(-0.004, 0.004)
                lon = calibration.TOWN_CENTRE_LON + rng.uniform(-0.006, 0.006)
                devices.append(
                    Device(
                        device_id=f"B{len(devices) + 1:03d}",
                        town_id=spec.town_id,
                        type=bin_type,
                        fraction=fraction,
                        capacity_l=CAPACITY_L[bin_type],
                        installed_at=INSTALLED_AT,
                        zone=zone.name,
                        location=Location(lat=round(lat, 6), lon=round(lon, 6)),
                        firmware=FIRMWARE[bin_type],
                        opening_volume_l=(
                            None if bin_type == "press_container" else OPENING_VOLUME_L[fraction]
                        ),
                        status_interval_min=STATUS_INTERVAL_MIN,
                    )
                )
    return tuple(devices)
