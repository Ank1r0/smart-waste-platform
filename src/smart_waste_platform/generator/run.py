"""Run the whole generator and write its files.

Output folder layout:
    manifest.json              seed, settings and the number of lines in each file
    town/town.json             the town
    town/households.jsonl      one JSON object per line
    town/cards.jsonl
    town/devices.jsonl
    truth/dropoffs.jsonl       the answer key: what really happened
    truth/refused.jsonl        attempts at full bins
    truth/statuses.jsonl
    truth/collections.jsonl
    stream/messages.jsonl      what the simulator publishes, in publish order
    faults.jsonl               every injected fault and what the platform should do

The same seed always writes byte-identical files.
"""

import json
import random
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import BaseModel

from smart_waste_platform.generator.bins import BinHistory, BinSpec, simulate_bins
from smart_waste_platform.generator.events import EventSpec, generate_attempts
from smart_waste_platform.generator.faults import FaultSpec, build_stream
from smart_waste_platform.generator.models import FaultRecord, Message, TownData
from smart_waste_platform.generator.town import TownSpec, build_town


@dataclass(frozen=True)
class Run:
    seed: int
    event_spec: EventSpec
    fault_spec: FaultSpec
    town: TownData
    history: BinHistory
    messages: tuple[Message, ...]
    faults: tuple[FaultRecord, ...]


def generate(
    seed: int,
    *,
    town_spec: TownSpec | None = None,
    event_spec: EventSpec | None = None,
    bin_spec: BinSpec | None = None,
    fault_spec: FaultSpec | None = None,
) -> Run:
    """Town → attempts → bins → stream, all from one seeded random generator."""
    event_spec = event_spec or EventSpec()
    fault_spec = fault_spec or FaultSpec()
    rng = random.Random(seed)
    town = build_town(town_spec or TownSpec(), rng)
    attempts = generate_attempts(town, event_spec, rng)
    history = simulate_bins(town, attempts, event_spec, bin_spec or BinSpec(), rng)
    messages, faults = build_stream(town, history, event_spec, fault_spec, rng)
    return Run(seed, event_spec, fault_spec, town, history, messages, faults)


def write_run(run: Run, out_dir: Path) -> dict[str, int]:
    """Write every file and return the number of lines in each JSON lines file."""
    tables: dict[str, Iterable[BaseModel]] = {
        "town/households.jsonl": run.town.households,
        "town/cards.jsonl": run.town.cards,
        "town/devices.jsonl": run.town.devices,
        "truth/dropoffs.jsonl": run.history.dropoffs,
        "truth/refused.jsonl": run.history.refused,
        "truth/statuses.jsonl": run.history.statuses,
        "truth/collections.jsonl": run.history.collections,
        "stream/messages.jsonl": run.messages,
        "faults.jsonl": run.faults,
    }
    counts = {name: _write_jsonl(out_dir / name, rows) for name, rows in tables.items()}
    _write_text(out_dir / "town/town.json", run.town.town.model_dump_json(indent=2) + "\n")
    manifest = {
        "seed": run.seed,
        "start": run.event_spec.start.isoformat(),
        "days": run.event_spec.days,
        "fault_rates": asdict(run.fault_spec),
        "counts": counts,
    }
    _write_text(out_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return counts


def _write_jsonl(path: Path, rows: Iterable[BaseModel]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    # newline="\n" keeps the files identical on Windows and Linux.
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(row.model_dump_json())
            file.write("\n")
            count += 1
    return count


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.write(text)
