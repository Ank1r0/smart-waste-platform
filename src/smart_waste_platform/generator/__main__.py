"""Generate a town, its waste data and its MQTT stream, and write everything to files.

Run:
    uv run python -m smart_waste_platform.generator --seed 42 --days 30
    uv run python -m smart_waste_platform.generator --seed 42 --days 3 --no-faults
"""

import argparse
from collections import Counter
from pathlib import Path

from smart_waste_platform.generator.events import EventSpec
from smart_waste_platform.generator.faults import FaultSpec
from smart_waste_platform.generator.run import generate, write_run


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic smart-bin data.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--out", type=Path, help="default: data/generated/seed-<seed>")
    parser.add_argument("--no-faults", action="store_true", help="a clean stream, for step 2")
    args = parser.parse_args()
    seed: int = args.seed
    days: int = args.days
    out: Path = args.out or Path("data/generated") / f"seed-{seed}"

    run = generate(
        seed,
        event_spec=EventSpec(days=days),
        fault_spec=FaultSpec.none() if args.no_faults else FaultSpec(),
    )
    counts = write_run(run, out)

    town, history = run.town, run.history
    print(f"Town {town.town.town_id}, seed {seed}, {days} days from {run.event_spec.start}")
    print(f"  users: {dict(Counter(h.kind for h in town.households))}")
    print(f"  cards: {len(town.cards)}, bins: {len(town.devices)}")
    print("Truth")
    print(f"  drop-offs: {len(history.dropoffs)}, refused (bin full): {len(history.refused)}")
    print(f"  statuses: {len(history.statuses)}, collections: {len(history.collections)}")
    print("Stream")
    print(f"  messages: {len(run.messages)}")
    print(f"  faults: {dict(Counter(f.fault for f in run.faults))}")
    print(f"Written to {out} ({sum(counts.values())} lines)")


if __name__ == "__main__":
    main()
