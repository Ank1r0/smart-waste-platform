"""Writing the files. Uses a tiny town so it runs fast."""

import json
from pathlib import Path

from smart_waste_platform.generator.events import EventSpec
from smart_waste_platform.generator.faults import FaultSpec
from smart_waste_platform.generator.models import DropOff
from smart_waste_platform.generator.run import Run, generate, write_run
from smart_waste_platform.generator.town import TownSpec


def _tiny_run(seed: int, fault_spec: FaultSpec | None = None) -> Run:
    return generate(
        seed,
        town_spec=TownSpec(
            domestic_by_size={1: 20, 3: 20},
            second_homes=2,
            business_categories=(),
            bins_per_fraction_per_zone=1,
        ),
        event_spec=EventSpec(days=3),
        fault_spec=fault_spec,
    )


def _files(folder: Path) -> list[Path]:
    return sorted(p.relative_to(folder) for p in folder.rglob("*") if p.is_file())


def test_same_seed_writes_byte_identical_files(tmp_path: Path) -> None:
    write_run(_tiny_run(5), tmp_path / "a")
    write_run(_tiny_run(5), tmp_path / "b")
    files = _files(tmp_path / "a")
    assert files == _files(tmp_path / "b")
    for name in files:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_manifest_counts_match_the_files(tmp_path: Path) -> None:
    counts = write_run(_tiny_run(5), tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 5
    assert manifest["counts"] == counts
    for name, lines in counts.items():
        assert len((tmp_path / name).read_text(encoding="utf-8").splitlines()) == lines


def test_files_read_back_into_the_same_objects(tmp_path: Path) -> None:
    run = _tiny_run(5)
    write_run(run, tmp_path)
    lines = (tmp_path / "truth/dropoffs.jsonl").read_text(encoding="utf-8").splitlines()
    assert tuple(DropOff.model_validate_json(line) for line in lines) == run.history.dropoffs


def test_no_faults_gives_an_empty_fault_log(tmp_path: Path) -> None:
    counts = write_run(_tiny_run(5, FaultSpec.none()), tmp_path)
    assert counts["faults.jsonl"] == 0
