import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from axiom.config import Settings
from axiom.jobs import Runner
from axiom.repo.db import get_engine, migrate
from axiom.services import jobs
from tests.jobkinds import TEST_KINDS


@pytest.fixture
def env(tmp_path: Path) -> Iterator[tuple[Engine, Settings]]:
    settings = Settings(
        data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'axiom.db'}", job_timeout_s=10, job_mem_mb=512
    )
    engine = get_engine(settings.db_url)
    migrate(engine)
    try:
        yield engine, settings
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("kind", "payload", "message"),
    [
        ("exit_one", {}, "the processing worker crashed (the file may be malformed or too large)"),
        pytest.param(
            "over_memory",
            {},
            "exceeded the memory limit",
            marks=pytest.mark.skipif(sys.platform != "linux", reason="requires Linux RLIMIT_AS enforcement"),
        ),
        pytest.param("over_memory", {"simulate": True}, "exceeded the memory limit", id="memory-error"),
    ],
)
def test_failed_child_leaves_the_queue_usable(
    env: tuple[Engine, Settings], kind: str, payload: dict, message: str
) -> None:
    engine, settings = env
    bad_id = jobs.enqueue(engine, kind, payload, kinds=TEST_KINDS)
    good_id = jobs.enqueue(engine, "echo", {"x": 7}, kinds=TEST_KINDS)
    runner = Runner(engine, settings, TEST_KINDS)

    assert runner.run_once()
    failed = jobs.get_job(engine, bad_id)
    assert failed["status"] == "error"
    assert failed["error_message"] == message
    assert jobs.get_job(engine, good_id)["status"] == "queued"

    assert runner.run_once()
    succeeded = jobs.get_job(engine, good_id)
    assert succeeded["status"] == "done"
    assert succeeded["result"] == {"echo": 7}


def test_recover_marks_only_orphaned_jobs_as_error(env: tuple[Engine, Settings]) -> None:
    engine, settings = env
    orphan_id = jobs.enqueue(engine, "echo", {"x": 1}, kinds=TEST_KINDS)
    queued_id = jobs.enqueue(engine, "echo", {"x": 2}, kinds=TEST_KINDS)
    assert jobs.claim_next(engine).id == orphan_id

    runner = Runner(engine, settings, TEST_KINDS)
    assert runner.recover() == 1
    orphan = jobs.get_job(engine, orphan_id)
    assert orphan["status"] == "error"
    assert orphan["error_message"] == "interrupted: the server restarted while this job was running"
    assert jobs.get_job(engine, queued_id)["status"] == "queued"
    assert runner.recover() == 0
