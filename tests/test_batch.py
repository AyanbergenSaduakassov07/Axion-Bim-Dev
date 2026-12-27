import csv
import json
import os
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from axiom.batch import run_batch
from axiom.cli import app


def test_batch_survives_corruption_and_uses_real_gate(tmp_path, monkeypatch, ifc_path):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    out = tmp_path / "out"
    (tmp_path / "bad.ifc").write_text("broken")
    shutil.copy(ifc_path("clean"), tmp_path / "clean.IFC")
    shutil.copy(ifc_path("duplicate_guid"), tmp_path / "duplicate.ifc")
    (tmp_path / "ignore.txt").touch()
    result = CliRunner().invoke(app, ["batch", str(tmp_path), "--out", str(out), "--stage", "design"])
    assert result.exit_code == 3, result.output
    rows = json.loads((out / "summary.json").read_text())
    with (out / "summary.csv").open(newline="") as stream:
        assert list(csv.DictReader(stream)) == rows
    assert [(r["file"], r["decision"]) for r in rows] == [
        ("bad.ifc", "error"),
        ("clean.IFC", "undecided"),
        ("duplicate.ifc", "rejected"),
    ]
    reports = [json.loads((out / r["report"]).read_text()) for r in rows]
    assert reports[0]["decision"] == "error"
    assert reports[1]["gate"]["decision"] == "undecided"
    assert reports[2]["findings"]


def _worker(path: Path, report: Path) -> str:
    report.write_text("{}")
    if path.name == "a.ifc":
        os._exit(1)
    return path.stem


@pytest.mark.parametrize(
    ("names", "code"),
    [
        ([], 3),
        (["accepted", "accepted_with_comments"], 0),
        (["undecided"], 2),
        (["undecided", "rejected"], 1),
        (["a", "accepted"], 3),
        (["=unknown"], 3),
    ],
)
def test_batch_exit_and_crash_isolation(tmp_path, names, code):
    out = tmp_path / "out"
    for name in names:
        (tmp_path / f"{name}.ifc").touch()
    assert run_batch(tmp_path, out, _worker) == code
    rows = json.loads((out / "summary.json").read_text())
    if "a" in names:
        assert [r["decision"] for r in rows] == ["error", "accepted"]
        assert json.loads((out / rows[0]["report"]).read_text())["decision"] == "error"
    if names == ["=unknown"]:
        assert rows[0]["file"] == "=unknown.ifc"
        with (out / "summary.csv").open(newline="") as stream:
            assert next(csv.DictReader(stream))["file"] == "'=unknown.ifc"
