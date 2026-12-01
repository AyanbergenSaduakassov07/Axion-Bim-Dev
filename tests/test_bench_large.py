import json
import os
import subprocess
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element
import pytest

from scripts.bench_large import build_model

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench_large.py"


def _run_benchmark(tmp_path: Path, timeout: str) -> tuple[subprocess.CompletedProcess[str], dict, str]:
    output = tmp_path / "result.json"
    markdown = tmp_path / "results.md"
    markdown.write_text("# Results\n\n")
    run = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--target-mb",
            "1",
            "--seed",
            "7",
            "--output",
            str(output),
            "--markdown",
            str(markdown),
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
        env={**os.environ, "AXIOM_JOB_TIMEOUT_S": timeout, "AXIOM_JOB_MEM_MB": "8192"},
    )
    return run, json.loads(output.read_text()), markdown.read_text()


def test_small_benchmark_writes_measured_upload_steps(tmp_path: Path) -> None:
    run, result, markdown = _run_benchmark(tmp_path, "120")
    assert run.returncode == 0, run.stderr
    assert result["target_mb"] == 1
    assert result["seed"] == 7
    assert 1_000_000 <= result["actual_bytes"] <= 1_048_576
    assert result["status"] == "completed"
    steps = result["steps"]
    assert set(steps) == {"ingest", "schema", "audit", "quantities"}
    for step in steps.values():
        assert step["status"] == "completed"
        assert step["wall_seconds"] >= 0
        assert step["peak_rss_mb"] > 0
    assert steps["schema"]["assertions_total"] == 0
    assert 0 <= steps["audit"]["mhi_score"] <= 100
    assert steps["quantities"]["row_count"] > 0
    assert markdown.splitlines()[-1].startswith("| 1 |")


def test_worker_timeout_still_writes_partial_results(tmp_path: Path) -> None:
    run, result, markdown = _run_benchmark(tmp_path, "0.001")
    assert run.returncode == 1, run.stderr
    assert result["status"] == "error"
    ingest = result["steps"]["ingest"]
    assert ingest["status"] == "error"
    assert ingest["wall_seconds"] > 0
    assert ingest["peak_rss_mb"] is None
    assert "exceeded the time limit of 0.001 s" in markdown.splitlines()[-1]
    assert result["steps"]["quantities"]["status"] == "skipped"


def test_storeys_have_deterministic_geometry_and_known_quantities(tmp_path: Path) -> None:
    first = tmp_path / "first.ifc"
    repeat = tmp_path / "repeat.ifc"
    different = tmp_path / "different.ifc"
    count = build_model(first, 65_536, seed=7)
    assert build_model(repeat, 65_536, seed=7) == count
    build_model(different, 65_536, seed=8)
    assert first.read_bytes() == repeat.read_bytes() != different.read_bytes()
    model = ifcopenshell.open(first)
    storeys = model.by_type("IfcBuildingStorey")
    assert len(storeys) == count >= 2
    assert [storey.Elevation for storey in storeys[:2]] == [0.0, 3.3]
    for kind, per_storey in {"Wall": 4, "Slab": 1, "Column": 4, "Beam": 4, "Door": 1}.items():
        elements = model.by_type(f"Ifc{kind}")
        assert len(elements) == per_storey * count
        assert all(element.Representation and element.ContainedInStructure for element in elements)
    slab = model.by_type("IfcSlab")[0]
    assert ifcopenshell.util.element.get_pset(slab, "Qto_SlabBaseQuantities", "NetVolume") == pytest.approx(
        24
    )
    roots = model.by_type("IfcRoot")
    assert len({root.GlobalId for root in roots}) == len(roots)
