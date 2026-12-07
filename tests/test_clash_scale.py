"""Smoke test for the federation benchmark's production job and report."""

import subprocess
import sys
from pathlib import Path


def test_clash_scale_runs_a_known_federation_and_replaces_its_row(tmp_path: Path) -> None:
    report = tmp_path / "clash.md"
    report.write_text("| 2 | stale |\n| 5 | previous |\n", encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "benchmarks.clash_scale", "--target-mb", "2", "--out", str(report)],
        check=True,
        timeout=120,  # CI runners are slower than the ~5 s local run
    )

    lines = report.read_text(encoding="utf-8").splitlines()
    header = next(line for line in lines if line.startswith("| Target MiB |"))
    (row,) = [line for line in lines if line.startswith("| 2 |")]
    names, values = ([cell.strip() for cell in line.strip("|").split("|")] for line in (header, row))
    measurements = dict(zip(names, values, strict=True))
    assert float(measurements["Total MiB"]) >= 2
    assert measurements["Model pairs"] == measurements["Hits"] == measurements["Planted"] == "6"
    assert measurements["Peak RSS MiB"] != "—"
    assert measurements["Outcome"] == "PASS"
    assert "| 5 | previous |" in lines
    assert any(line.startswith("Environment (2 MiB)") for line in lines)
    assert any(line.startswith("Reproduce") and "--target-mb 2" in line for line in lines)
