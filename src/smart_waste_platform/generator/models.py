"""Town entities, as described in documentation/docs/data-model.md.

Ids are named `household_id`, `card_id`, ... here. The storage layer (step 2) maps them to
MongoDB's `_id`, so storage details stay out of the generator.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

Fraction = Literal["secco", "umido", "carta", "plastica", "vetro"]
FRACTIONS: tuple[Fraction, ...] = ("secco", "umido", "carta", "plastica", "vetro")

HouseholdKind = Literal["domestic", "second_home", "non_domestic"]
MeasureMode = Literal["unit", "kg"]
DeviceType = Literal["volume_limiter", "press_container", "underground", "household_bin"]


class _Frozen(BaseModel):
    """Base for all entities: values can't change after creation, unknown fields are errors."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Town(_Frozen):
    town_id: str
    name: str
    province: str
    timezone: str


class Household(_Frozen):
    """Every billed user (utenza): families, second homes and businesses."""

    household_id: str
    town_id: str
    kind: HouseholdKind
    members: int | None = None  # domestic and second homes only
    category: str | None = None  # businesses only
    area_m2: Decimal
    zone: str
    measure_mode: MeasureMode
    start_date: date
    end_date: date | None = None


class Card(_Frozen):
    card_id: str
    household_id: str
    status: Literal["active", "blocked"]
    issued_at: datetime
    blocked_at: datetime | None = None


class Location(_Frozen):
    lat: float
    lon: float


class Device(_Frozen):
    """A bin. Which optional fields are set depends on the bin type."""

    device_id: str
    town_id: str
    type: DeviceType
    fraction: Fraction
    capacity_l: int
    installed_at: datetime
    zone: str | None = None
    location: Location | None = None
    firmware: str | None = None
    opening_volume_l: int | None = None  # volume limiter and underground bins only
    status_interval_min: int | None = None
    household_id: str | None = None  # household bins only
    tag_id: str | None = None  # household bins only


class TownData(_Frozen):
    """Everything the town builder produces."""

    town: Town
    households: tuple[Household, ...]
    cards: tuple[Card, ...]
    devices: tuple[Device, ...]


class Attempt(_Frozen):
    """Someone tries to open a bin. It becomes a DropOff, unless the bin is full."""

    ts: datetime  # UTC
    device_id: str
    household_id: str
    card_id: str
    fraction: Fraction
    volume_l: int | None = None  # volume bins
    weight_g: int | None = None  # press containers


# --- The truth: what really happened. The answer key for the tests, never sent over MQTT. ---


class DropOff(_Frozen):
    """One opening of a street bin, exactly as it happened.

    It knows things the bin doesn't send, like `household_id`.
    """

    device_id: str
    seq: int  # the bin's drop-off counter
    ts: datetime  # real time of the opening, UTC
    household_id: str
    card_id: str
    fraction: Fraction
    volume_l: int | None = None  # volume bins
    weight_g: int | None = None  # press containers


StatusReason = Literal["periodic", "full", "low_battery", "boot"]


class StatusReading(_Frozen):
    """A bin's real state at one moment: what a heartbeat reports."""

    device_id: str
    seq: int  # the bin's status counter, separate from drop-offs
    ts: datetime  # UTC
    fill_pct: int
    battery_v: float
    signal_dbm: int
    reason: StatusReason


class Collection(_Frozen):
    """A bin emptied by the collection truck."""

    device_id: str
    ts: datetime  # UTC
    volume_l: int | None = None  # what was in a volume bin
    weight_g: int | None = None  # what was in a press container


# --- The stream: what the simulator publishes, faults included. ---


class Message(_Frozen):
    publish_at: datetime  # when the simulator publishes it (UTC)
    topic: str
    qos: Literal[0, 1]
    payload: str  # the exact text sent; can be broken on purpose


FaultKind = Literal[
    "duplicate",
    "outage",
    "late",
    "malformed_json",
    "bad_value",
    "unknown_card",
    "blocked_card",
    "clock_drift",
]


class FaultRecord(_Frozen):
    """One injected fault, and what the platform is expected to do about it."""

    fault: FaultKind
    device_id: str
    message: Literal["dropoff", "status"] | None = None
    seq: int | None = None  # the hit message's seq
    start: datetime | None = None  # outages
    end: datetime | None = None  # outages
    offset_s: int | None = None  # clock drift: bin clock minus real time (+ means fast)
    detail: str
    expected: str
