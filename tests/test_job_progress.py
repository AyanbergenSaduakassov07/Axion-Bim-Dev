"""G-32: a job child reports progress to the jobs table; clash reports one step per model pair."""

from __future__ import annotations

from pathlib import Path

import pytest

from axiom.config import Settings
from axiom.jobs import Runner, progress
from axiom.repo.db import get_engine, migrate
from axiom.services import clash, jobs
from tests.jobkinds import TEST_KINDS
from tests.test_clash_matrix import _project_models


@pytest.fixture
def env(tmp_path: Path) -> tuple:
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'p.db'}", job_timeout_s=10)
    engine = get_engine(settings.db_url)
    migrate(engine)
    return engine, settings


def test_progress_reported_by_the_child_is_stored_on_the_job(env: tuple) -> None:
    engine, settings = env
    job_id = jobs.enqueue(engine, "half_then_fail", {}, kinds=TEST_KINDS)
    Runner(engine, settings, TEST_KINDS).run_once()
    job = jobs.get_job(engine, job_id)
    assert job["status"] == "error" and job["progress"] == pytest.approx(0.5)


def test_running_progress_stays_below_one_and_finished_jobs_are_frozen(env: tuple) -> None:
    engine, _ = env
    job_id = jobs.enqueue(engine, "echo", {"x": 1}, kinds=TEST_KINDS)
    jobs.claim_next(engine)
    jobs.set_progress(engine, job_id, 2.0)
    assert jobs.get_job(engine, job_id)["progress"] == pytest.approx(0.99)
    jobs.finish(engine, job_id, result={})
    jobs.set_progress(engine, job_id, 0.1)
    assert jobs.get_job(engine, job_id)["progress"] == 1.0


def test_report_is_a_no_op_outside_a_job_child() -> None:
    progress.install(None)
    progress.report(1, 2)  # must not raise


def test_clash_reports_each_model_pair(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'c.db'}")
    engine = get_engine(settings.db_url)
    migrate(engine)
    project, a, b, c = _project_models(engine, settings, second_top=0.02, third_top=0.02)
    seen: list[tuple[int, int]] = []
    clash.run(
        engine,
        project,
        settings.files_dir,
        0.01,
        model_pairs=[(a, b), (a, c)],
        on_progress=lambda done, total: seen.append((done, total)),
    )
    assert seen == [(0, 2), (1, 2)]
