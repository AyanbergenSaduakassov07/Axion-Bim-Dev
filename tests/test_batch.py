import csv
import json
import os
import shutil
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from axiom import cli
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
    assert reports[0]["reason"]
    assert reports[1]["gate"]["decision"] == "undecided"
    assert reports[2]["findings"]


def _worker(path: Path, report: Path) -> str:
    if path.stem == "aaa":
        report.write_text("{}")
        path.write_text("sleeping")
        time.sleep(45)
        return "accepted"
    if path.stem == "fail":
        raise ValueError("bad model")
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


def test_stage_at_audit_entry(tmp_path, monkeypatch, ifc_path):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    path = ifc_path("clean")
    seen = []
    original = cli.audits.run_audit

    def observe(engine, revision_id, **kwargs):
        with engine.connect() as conn:
            seen.append(cli.audits.browse_repo.get_revision(conn, revision_id).stage)
        return original(engine, revision_id, **kwargs)

    monkeypatch.setattr(cli.audits, "run_audit", observe)
    result = CliRunner().invoke(app, ["audit", str(path), "--stage", "design"])
    assert result.exit_code == 0, result.output
    cli._batch_file(
        path, tmp_path / "report.json", stage="construction", project="local", ids=None, geometry=False
    )
    assert seen == ["design", "working"]


def test_timeout_continues(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_JOB_TIMEOUT_S", "20")
    for name in ("aaa.ifc", "accepted.ifc"):
        (tmp_path / name).touch()
    out = tmp_path / "out"
    assert run_batch(tmp_path, out, _worker) == 3
    rows = json.loads((out / "summary.json").read_text())
    assert [r["decision"] for r in rows] == ["error", "accepted"]
    assert (tmp_path / "aaa.ifc").read_text() == "sleeping"
    assert "timeout" in json.loads((out / rows[0]["report"]).read_text())["reason"]


def test_rerun_clears_outputs_before_worker(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    for name in ("summary.json", "summary.csv", "report-0002.json", "report-notes.json"):
        (out / name).touch()
    (tmp_path / "accepted.ifc").touch()
    assert run_batch(tmp_path, out, _check_outputs) == 0
    assert (out / "report-notes.json").exists()
    assert json.loads((out / "report-0001.json").read_text())["file"] == "accepted.ifc"


def _check_outputs(path, report):
    for name in ("summary.json", "summary.csv", "report-0002.json"):
        assert not (report.parent.parent / name).exists()
    return _worker(path, report)


def test_invalid_inputs(tmp_path):
    (tmp_path / "broken.ifc").symlink_to(tmp_path / "missing")
    (tmp_path / "directory.IFC").mkdir()
    (tmp_path / "archive.IFCZIP").touch()
    out = tmp_path / "out"
    assert run_batch(tmp_path, out, _worker) == 3
    rows = json.loads((out / "summary.json").read_text())
    assert [r["file"] for r in rows] == ["archive.IFCZIP", "broken.ifc", "directory.IFC"]
    for row in rows:
        assert row["decision"] == "error"
        assert json.loads((out / row["report"]).read_text())["reason"]


def test_csv_surrogate(tmp_path, monkeypatch):
    name = "bad\udcff.ifc"
    original = Path.iterdir
    monkeypatch.setattr(Path, "iterdir", lambda p: iter([p / name]) if p == tmp_path else original(p))
    is_file = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda p: p.name == name or is_file(p))
    out = tmp_path / "out"
    assert run_batch(tmp_path, out, _worker) == 3
    assert r"bad\udcff.ifc" in (out / "summary.csv").read_text()


def test_worker_failure_reason(tmp_path):
    (tmp_path / "fail.ifc").touch()
    out = tmp_path / "out"
    assert run_batch(tmp_path, out, _worker) == 3
    assert "bad model" in json.loads((out / "report-0001.json").read_text())["reason"]
