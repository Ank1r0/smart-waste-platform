"""Shared test data: the full Sandrigo-calibrated town over two weeks, built once per test run."""

import random

import pytest

from smart_waste_platform.generator.bins import BinHistory, BinSpec, simulate_bins
from smart_waste_platform.generator.events import EventSpec, generate_attempts
from smart_waste_platform.generator.models import Attempt, TownData
from smart_waste_platform.generator.town import TownSpec, build_town

EVENT_SPEC = EventSpec(days=14)  # two whole weeks, starting on a Monday


@pytest.fixture(scope="session")
def town() -> TownData:
    return build_town(TownSpec(), random.Random(42))


@pytest.fixture(scope="session")
def attempts(town: TownData) -> tuple[Attempt, ...]:
    return generate_attempts(town, EVENT_SPEC, random.Random(42))


@pytest.fixture(scope="session")
def history(town: TownData, attempts: tuple[Attempt, ...]) -> BinHistory:
    return simulate_bins(town, attempts, EVENT_SPEC, BinSpec(), random.Random(42))
