"""MQTT topics and payloads, exactly as in documentation/docs/message-contract.md."""

import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from smart_waste_platform.generator.models import DropOff, StatusReading

PAYLOAD_VERSION = 1


def topic(town_id: str, device_id: str, kind: Literal["dropoff", "status"]) -> str:
    return f"town/{town_id}/bin/{device_id}/{kind}"


def format_ts(ts: datetime) -> str:
    """UTC, to the second, with a Z: 2026-12-10T07:42:11Z."""
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def dropoff_payload(dropoff: DropOff, firmware: str, clock_offset_s: int = 0) -> dict[str, object]:
    """What the bin sends for one opening. `clock_offset_s` is how wrong the bin's clock is.

    `household_id` is not included: the bin only knows the card.
    """
    payload: dict[str, object] = {
        "v": PAYLOAD_VERSION,
        "device_id": dropoff.device_id,
        "seq": dropoff.seq,
        "card_id": dropoff.card_id,
        "fraction": dropoff.fraction,
    }
    if dropoff.volume_l is not None:
        payload["volume_l"] = dropoff.volume_l
    else:
        payload["weight_g"] = dropoff.weight_g
    payload["ts"] = format_ts(dropoff.ts + timedelta(seconds=clock_offset_s))
    payload["fw"] = firmware
    return payload


def status_payload(
    reading: StatusReading, firmware: str, clock_offset_s: int = 0
) -> dict[str, object]:
    return {
        "v": PAYLOAD_VERSION,
        "device_id": reading.device_id,
        "seq": reading.seq,
        "fill_pct": reading.fill_pct,
        "battery_v": reading.battery_v,
        "signal_dbm": reading.signal_dbm,
        "reason": reading.reason,
        "ts": format_ts(reading.ts + timedelta(seconds=clock_offset_s)),
        "fw": firmware,
    }


def encode(payload: dict[str, object]) -> str:
    """Compact JSON, keys in contract order."""
    return json.dumps(payload, separators=(",", ":"))
