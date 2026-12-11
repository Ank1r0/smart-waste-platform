"""Generate attempts: who tries to throw what, into which bin, and when.

Each household has an average number of drop-offs per week for each waste type. The actual days
and times are random around that average. Same seed and same town give the same attempts.
Whether the bin opens (it may be full) is decided later, in bins.py.
Numbers marked ESTIMATE are not from a source and can be tuned.

Businesses don't use street bins: their waste goes by truck, which isn't modelled yet.
"""

import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from smart_waste_platform.generator.models import (
    FRACTIONS,
    Attempt,
    Device,
    Fraction,
    Household,
    TownData,
)

ITALY = ZoneInfo("Europe/Rome")

# Drop-offs per week = base + per_member * members.
# Calibration for residual (secco): a 3-person household in Sandrigo empties about 9 x 120 L a year,
# about 21 L a week, so about one 20 L opening a week. The other fractions are ESTIMATES.
WEEKLY_RATE: dict[Fraction, tuple[float, float]] = {
    "secco": (0.30, 0.23),
    "umido": (1.00, 0.50),
    "carta": (0.40, 0.20),
    "plastica": (0.50, 0.25),
    "vetro": (0.20, 0.10),
}

# ESTIMATE: how busy each hour of the day is (Italian time). Nobody drops off between
# midnight and 6:00, which also keeps us away from the daylight-saving switch at night.
HOUR_WEIGHTS: tuple[int, ...] = (
    0, 0, 0, 0, 0, 0,  # 00-05
    2, 6, 8, 6, 4, 3,  # 06-11: morning peak
    3, 3, 2, 2, 3, 4,  # 12-17
    6, 7, 6, 4, 2, 1,  # 18-23: evening peak
)  # fmt: skip

# ESTIMATE: weight of one bag in a press container, in grams (min, max, most likely).
BAG_WEIGHT_G = (1000, 6000, 2500)


@dataclass(frozen=True)
class EventSpec:
    start: date = date(2026, 11, 2)  # first simulated day (Italian date), a Monday
    days: int = 30
    weekend_factor: float = 1.3  # ESTIMATE: Saturdays and Sundays are 30% busier
    second_home_factor: float = 0.15  # ESTIMATE: second homes are rarely used


def local_midnight(day: date) -> datetime:
    """Midnight at the start of `day` in Italy, as a UTC time."""
    return datetime.combine(day, time(), tzinfo=ITALY).astimezone(UTC)


def generate_attempts(town: TownData, spec: EventSpec, rng: random.Random) -> tuple[Attempt, ...]:
    bins = _bins_by_zone_and_fraction(town.devices)
    active_cards = _active_cards_by_household(town)
    attempts: list[Attempt] = []
    for household in town.households:
        attempts.extend(_household_attempts(household, bins, active_cards, spec, rng))
    attempts.sort(key=lambda a: (a.ts, a.device_id, a.household_id))
    return tuple(attempts)


def _household_attempts(
    household: Household,
    bins: dict[tuple[str, Fraction], list[Device]],
    active_cards: dict[str, list[str]],
    spec: EventSpec,
    rng: random.Random,
) -> list[Attempt]:
    if household.kind == "non_domestic" or household.members is None:
        return []
    usage = spec.second_home_factor if household.kind == "second_home" else 1.0
    cards = active_cards[household.household_id]

    attempts: list[Attempt] = []
    for fraction in FRACTIONS:
        favourite_bin = rng.choice(bins[(household.zone, fraction)])
        base, per_member = WEEKLY_RATE[fraction]
        per_day = (base + per_member * household.members) * usage / 7
        for day_number in range(spec.days):
            day = spec.start + timedelta(days=day_number)
            expected = per_day * _day_factor(day, spec.weekend_factor)
            for _ in range(_poisson(expected, rng)):
                is_press = favourite_bin.type == "press_container"
                attempts.append(
                    Attempt(
                        ts=_random_time(day, rng),
                        device_id=favourite_bin.device_id,
                        household_id=household.household_id,
                        card_id=rng.choice(cards),
                        fraction=fraction,
                        volume_l=favourite_bin.opening_volume_l,
                        weight_g=_bag_weight(rng) if is_press else None,
                    )
                )
    return attempts


def _bins_by_zone_and_fraction(
    devices: tuple[Device, ...],
) -> dict[tuple[str, Fraction], list[Device]]:
    bins: dict[tuple[str, Fraction], list[Device]] = {}
    for device in devices:
        if device.zone is not None:
            bins.setdefault((device.zone, device.fraction), []).append(device)
    return bins


def _active_cards_by_household(town: TownData) -> dict[str, list[str]]:
    cards: dict[str, list[str]] = {}
    for card in town.cards:
        if card.status == "active":
            cards.setdefault(card.household_id, []).append(card.card_id)
    return cards


def _day_factor(day: date, weekend_factor: float) -> float:
    """Busier weekends, quieter weekdays, same weekly total."""
    weekday_factor = (7 - 2 * weekend_factor) / 5
    return weekend_factor if day.weekday() >= 5 else weekday_factor


def _poisson(expected: float, rng: random.Random) -> int:
    """How many drop-offs happen on a day, when on average `expected` happen.

    Knuth's method: multiply random numbers until the product drops below e^-expected.
    Fast for the small averages we have (well under 1 per day).
    """
    limit = math.exp(-expected)
    count = 0
    product = rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def _random_time(day: date, rng: random.Random) -> datetime:
    """A random moment on `day` in Italian time, following HOUR_WEIGHTS, returned in UTC."""
    hour = rng.choices(range(24), weights=HOUR_WEIGHTS)[0]
    local = datetime.combine(day, time(hour, rng.randrange(60), rng.randrange(60)), tzinfo=ITALY)
    return local.astimezone(UTC)


def _bag_weight(rng: random.Random) -> int:
    low, high, most_likely = BAG_WEIGHT_G
    return round(rng.triangular(low, high, most_likely))
