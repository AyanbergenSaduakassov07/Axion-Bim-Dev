import errno
from dataclasses import replace
from subprocess import Popen

import pytest

from axiom.config import Settings
from axiom.jobs import Runner, kinds
from axiom.jobs.runner import ERROR_CODES, JobFailed
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import jobs as job_rows
from axiom.services import jobs
from tests.jobkinds import TEST_KINDS


@pytest.fixture
def env(tmp_path):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", job_timeout_s=60)
    engine = get_engine(settings.db_url)
    migrate(engine)
    return engine, settings


def _run(engine, settings, kind, payload):
    job_id = jobs.enqueue(engine, kind, payload, kinds=TEST_KINDS)
    Runner(engine, settings, TEST_KINDS).run_once()
    return jobs.get_job(engine, job_id)


def test_job_runs_in_child_and_stores_result(env):
    job = _run(*env, "echo", {"x": 7})
    assert job["status"] == "done" and job["result"] == {"echo": 7} and job["progress"] == 1.0


def test_timeout_ends_in_error(env):
    engine, settings = env
    job = _run(engine, replace(settings, job_timeout_s=0.5), "sleep", {"s": 30})
    assert job["status"] == "error" and "time limit" in job["error_message"]


def test_failure_counts_uses_timeout_code_with_legacy_fallback(env):
    engine, _ = env
    prefix = "exceeded the time limit of 5 s"
    with engine.begin() as conn:
        conn.execute(
            job_rows.insert(),
            [
                {
                    "kind": "pipeline",
                    "payload_json": {},
                    "status": "error",
                    "error_code": code,
                    "error_message": message,
                }
                for code, message in [
                    ("timeout", "worker deadline"),
                    ("timeout", "another deadline"),
                    (None, prefix),
                    ("internal_error", prefix),
                ]
            ],
        )
    assert jobs.failure_counts(engine) == {"job_errors": 4, "job_timeouts": 3}


@pytest.mark.parametrize("artifact", ["revision", "conformance"])
def test_job_artifact_disk_full_cleans_partial_file(env, artifact):
    engine, settings = env
    job = _run(engine, settings, "artifact_disk_full", {"artifact": artifact})
    assert job["status"] == "error"
    assert job["error_code"] == "insufficient_disk_space"
    assert list(settings.files_dir.iterdir()) == []


def test_native_crash_ends_in_error_and_runner_survives(env):
    job = _run(*env, "abort", {})
    assert job["status"] == "error" and "crashed" in job["error_message"]
    assert _run(*env, "echo", {"x": 1})["status"] == "done"


def test_exception_message_is_not_leaked(env):
    job = _run(*env, "boom", {})
    assert job["status"] == "error" and "/secret" not in job["error_message"]


def test_unknown_kind_is_rejected_at_enqueue(env):
    with pytest.raises(ValueError, match="unknown job kind"):
        jobs.enqueue(env[0], "rm -rf", {}, kinds=TEST_KINDS)


def test_orphaned_running_jobs_fail_on_start(env):
    engine, settings = env
    job_id = jobs.enqueue(engine, "echo", {"x": 1}, kinds=TEST_KINDS)
    assert jobs.claim_next(engine).id == job_id
    Runner(engine, settings, TEST_KINDS).recover()
    job = jobs.get_job(engine, job_id)
    assert job["status"] == "error" and "restarted" in job["error_message"]


def test_a_file_that_cannot_be_ingested_keeps_its_conformance_evidence_on_the_job(env):
    """P15 Task 4: parse-failure evidence lives on the job, linked to the source SHA, with no revision."""
    from axiom.extract import file_sha256  # noqa: PLC0415
    from axiom.services import projects  # noqa: PLC0415

    engine, settings = env
    settings.files_dir.mkdir(parents=True, exist_ok=True)
    bad = settings.files_dir / "upload.ifc"
    bad.write_text("ISO-10303-21;\nthis is not STEP\n")
    sha = file_sha256(bad)
    bad.rename(settings.files_dir / f"{sha}.ifc")
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    job_id = jobs.enqueue(engine, "pipeline", {"model_id": model_id, "file_sha256": sha})
    Runner(engine, settings).run_once()
    job = jobs.get_job(engine, job_id)
    assert job["status"] == "error" and job["error_message"]
    c = job["result"]["conformance"]
    assert c["source_sha256"] == sha and c["status"] == "error" and c["layers_checked"] == []


def _code(env, kind, payload=None, **overrides):
    engine, settings = env
    job = _run(engine, replace(settings, **overrides), kind, payload or {})
    assert job["status"] == "error"
    assert job["error_code"] in ERROR_CODES
    assert not any(x in f"{job['error_code']} {job['error_message']}" for x in ("/secret", "Traceback"))
    return job["error_code"]


@pytest.mark.parametrize(
    ("kind", "payload", "overrides", "code"),
    [
        ("sleep", {"s": 30}, {"job_timeout_s": 0.5}, "timeout"),
        ("abort", {}, {}, "worker_crashed"),
        ("over_memory", {"simulate": True}, {}, "out_of_memory"),
        ("half_then_fail", {}, {}, "invalid_input"),
        ("disk_full", {}, {}, "insufficient_disk_space"),
        ("boom", {}, {}, "internal_error"),
    ],
)
def test_failure_class_gets_a_stable_error_code(env, kind, payload, overrides, code):
    assert _code(env, kind, payload, **overrides) == code


def test_success_and_orphans_codes(env):
    engine, settings = env
    assert _run(engine, settings, "echo", {"x": 1})["error_code"] is None
    job_id = jobs.enqueue(engine, "echo", {"x": 1}, kinds=TEST_KINDS)
    jobs.claim_next(engine)
    Runner(engine, settings, TEST_KINDS).recover()
    assert jobs.get_job(engine, job_id)["error_code"] == "interrupted"


@pytest.mark.parametrize(
    ("exc", "conformance_status", "code"),
    [
        (ValueError("bad"), "unsupported", "unsupported_schema"),
        (ValueError("bad"), "error", "unreadable_ifc"),
        (RuntimeError("x"), "error", "unreadable_ifc"),
        (RuntimeError("x"), "completed", "internal_error"),
        (OSError(errno.ENOSPC, "full"), "completed", "insufficient_disk_space"),
    ],
)
def test_ingest_failure_is_classified(monkeypatch, tmp_path, exc, conformance_status, code):
    def fail(*_a, **_k):
        raise exc

    monkeypatch.setattr(kinds.revisions, "ingest", fail)
    monkeypatch.setattr(kinds, "validate_file", lambda *_a, **_k: object())
    monkeypatch.setattr(kinds, "conformance_record", lambda _r: {"status": conformance_status})
    with pytest.raises(JobFailed) as e:
        kinds._ingest(None, 1, tmp_path / "x.ifc", tmp_path)
    assert e.value.code == code


def test_claims_rotate_between_users(env):
    engine, _ = env
    first = jobs.enqueue(engine, "pipeline", {"n": 1}, user_id=10)
    second = jobs.enqueue(engine, "pipeline", {"n": 2}, user_id=10)
    third = jobs.enqueue(engine, "pipeline", {"n": 3}, user_id=20)
    assert [jobs.claim_next(engine).id for _ in range(3)] == [first, third, second]


def test_result_is_discarded_if_child_crashes_on_exit(env, monkeypatch):
    communicate = Popen.communicate

    def crash_after_result(proc, *args, **kwargs):
        output = communicate(proc, *args, **kwargs)
        assert proc.returncode == 0
        proc.returncode = -11
        return output

    monkeypatch.setattr(Popen, "communicate", crash_after_result)
    job = _run(*env, "echo", {"x": 7})
    assert job["status"] == "error" and job["error_code"] == "worker_crashed"
    assert job["result"] is None


@pytest.mark.parametrize("operation", ["tempfile.TemporaryDirectory", "Path.read_bytes"])
def test_runner_disk_full_finishes_claimed_job(env, monkeypatch, operation):
    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(f"axiom.jobs.runner.{operation}", full)
    job = _run(*env, "echo", {"x": 7})
    assert job["status"] == "error" and job["error_code"] == "insufficient_disk_space"
