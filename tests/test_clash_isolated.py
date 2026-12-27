"""G-32: clash pairs in isolated worker processes give the same stored run as the in-process path."""

import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import select

from axiom import clash as geometry
from axiom.config import Settings
from axiom.jobs.runner import _execute
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import clash_results
from axiom.services import clash, clash_worker, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model, _rectangle, add_curve_body
from tests.test_clash_service import setup  # noqa: F401 - shared two-model fixture

_RESULT_FIELDS = [c.name for c in clash_results.c if c.name not in {"id", "run_id"}]


def _snapshot(engine, run_id: int) -> tuple:
    run = clash.get_run(engine, run_id)
    with engine.connect() as conn:
        rows = conn.execute(select(clash_results).where(clash_results.c.run_id == run_id)).mappings().all()
    stored = sorted(tuple(str(row[f]) for f in _RESULT_FIELDS) for row in rows)
    return run["status"], run["reason"], run["ignored_count"], run["skipped"], stored


@pytest.mark.parametrize("options", [{}, {"mode": "clearance", "clearance_m": 0.5}])
def test_isolated_workers_match_the_in_process_run(setup, monkeypatch, options) -> None:  # noqa: F811
    engine, files, project_id, *_ = setup
    shared = _snapshot(engine, clash.run(engine, project_id, files, **options))
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", "0")
    isolated = _snapshot(engine, clash.run(engine, project_id, files, **options))
    monkeypatch.setenv("AXIOM_CLASH_WORKERS", "2")
    parallel = _snapshot(engine, clash.run(engine, project_id, files, **options))
    assert shared[0] == "done" and shared[4]
    assert isolated == shared == parallel


def _project_with(tmp_path: Path, *bodies: bool) -> tuple:
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files, models = tmp_path / "files", []
    for i, body in enumerate(bodies):
        model_id = projects.ensure_model(engine, "Tower", f"M{i}")
        model, context = _model()
        if body:
            _extrude(
                model, context, "IfcColumn", f"C{i}", _rectangle(model, 0.2, 0.2), origin=(0, 0, 0), depth=1
            )
        path = tmp_path / f"m{i}.ifc"
        model.write(str(path))
        revisions.ingest(engine, model_id, path, files_dir=files)
        models.append(model_id)
    return engine, files, clash.project_of_model(engine, models[0]), models


@pytest.mark.parametrize(("limit_mb", "expected_tessellations"), [(700, 3), (0, 5)])
def test_isolated_batch_reuses_meshes_and_replays_skips(
    tmp_path: Path, monkeypatch, limit_mb: int, expected_tessellations: int
) -> None:
    paths = {}
    for model_id in (1, 2, 3):
        model, context = _model()
        _extrude(
            model,
            context,
            "IfcColumn",
            f"C{model_id}",
            _rectangle(model, 0.2, 0.2),
            origin=(0, 0, 0),
            depth=1,
        )
        if model_id == 1:
            add_curve_body(model)
        paths[model_id] = tmp_path / f"{model_id}.ifc"
        model.write(str(paths[model_id]))
    jobs = [clash.PairJob(a, b, "hard", 0.01, False, (), ((), ()), None) for a, b in [(1, 2), (1, 3), (2, 3)]]
    revisions_by_model = {model_id: model_id for model_id in paths}
    with geometry.mesh_cache():
        expected = clash._shared_pairs(jobs, paths, revisions_by_model, None)
    assert isinstance(expected[0], tuple) and expected[0][0] and expected[0][2]

    tessellations = 0
    original = geometry._tessellate

    def count_tessellation(model, on_skip):
        nonlocal tessellations
        tessellations += 1
        yield from original(model, on_skip)

    monkeypatch.setattr(geometry, "_tessellate", count_tessellation)
    monkeypatch.setattr(clash, "ISOLATE_ABOVE_MB", limit_mb)
    files = {model_id: str(path) for model_id, path in paths.items()}
    for anchors, groups in clash._worker_batches(jobs, paths):
        grouped_jobs = [(partner, [job for _, job in group]) for partner, group in groups.items()]
        actual = list(clash_worker.handle(anchors, grouped_jobs, files, revisions_by_model))
        assert [outcome for outcome, _ in actual] == [
            expected[index] for group in groups.values() for index, _ in group
        ]
    assert tessellations == expected_tessellations


def test_isolated_run_without_bodies_is_not_evaluated(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", "0")
    engine, files, project_id, _ = _project_with(tmp_path, False, False)
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert (run["status"], run["reason"]) == ("not_evaluated", clash.NO_ELEMENT_PAIRS)


def test_isolated_openings_without_fillings_is_not_evaluated(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", "0")
    engine, files, project_id, (model_id,) = _project_with(tmp_path, True)
    run_id = clash.run(engine, project_id, files, mode="openings", model_pairs=[(model_id, model_id)])
    run = clash.get_run(engine, run_id)
    assert run["status"] == "not_evaluated" and "door or window" in run["reason"]


def test_isolated_worker_failure_is_a_run_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AXIOM_CLASH_ISOLATE_MB", "0")
    engine, files, project_id, _ = _project_with(tmp_path, True, True)
    for stored in files.glob("*.ifc"):
        stored.write_text("not an IFC file")
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert run["status"] == "error"


def _sleepy_job(payload: dict, settings: Settings) -> dict:
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    Path(payload["pid_file"]).write_text(str(worker.pid))
    time.sleep(60)
    return {}


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="process groups are POSIX")
def test_job_timeout_also_kills_worker_processes(tmp_path) -> None:
    pid_file = tmp_path / "worker.pid"
    settings = replace(Settings(tmp_path, f"sqlite:///{tmp_path / 'jobs.db'}"), job_timeout_s=30.0)
    _, error = _execute("tests.test_clash_isolated:_sleepy_job", {"pid_file": str(pid_file)}, settings)
    assert error and "time limit" in error
    pid = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail(f"worker {pid} outlived its job")
