"""W70: untrusted files are parsed in the job child, secrets stay out of it, and related caps."""

import asyncio
import io
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import BoundedSemaphore
from types import SimpleNamespace
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient

from axiom.api import app as api_app
from axiom.config import Settings
from axiom.coordination import ModelFacts
from axiom.jobs import isolated, runner
from axiom.repo.db import get_engine
from axiom.report.cobie import export_cobie
from axiom.services import auth, coordination, uploads


def pid_task(path) -> int:
    return os.getpid()


def env_task(name: str) -> str | None:
    return os.environ.get(name)


def lookup_task() -> None:
    raise LookupError("no such element")


def crash_task() -> None:
    os._exit(3)


def test_call_runs_outside_this_process_and_caches_by_arguments() -> None:
    first = isolated.call(f"{__name__}:pid_task", "a")
    assert first != os.getpid()
    assert isolated.call(f"{__name__}:pid_task", "a") == first
    assert isolated.call(f"{__name__}:pid_task", "b") != first


def test_call_keeps_user_errors_and_reports_crashes() -> None:
    with pytest.raises(LookupError, match="no such element"):
        isolated.call(f"{__name__}:lookup_task")
    with pytest.raises(isolated.IsolatedError) as failed:
        isolated.call(f"{__name__}:crash_task")
    assert failed.value.code == "worker_crashed"


@pytest.mark.parametrize(
    "name",
    ["ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AXIOM_TOKEN", "AWS_SECRET_ACCESS_KEY", "AXIOM_ALERT_WEBHOOK"],
)
def test_child_environment_has_no_secrets(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "s3cret")
    assert isolated.call(f"{__name__}:env_task", name) is None


def test_child_environment_keeps_the_postgres_password_only_for_postgres(monkeypatch) -> None:
    monkeypatch.setenv("PGPASSWORD", "pw")
    assert "PGPASSWORD" not in runner._child_env("sqlite://")
    assert runner._child_env("postgresql+psycopg://db/axiom")["PGPASSWORD"] == "pw"


def test_ids_upload_is_capped(tmp_path) -> None:
    settings = Settings(tmp_path, "sqlite://")
    big = io.BytesIO(b" " * (uploads.MAX_IDS_MB * 1024 * 1024 + 1))
    with pytest.raises(uploads.TooLargeError, match="10 MB"):
        uploads.accept_ids(settings, big, "big.ids")


def test_quota_counts_attachments_and_ids_files(tmp_path, monkeypatch) -> None:
    settings = replace(Settings(tmp_path, "sqlite://"), project_quota_mb=1)
    settings.files_dir.mkdir()
    (settings.files_dir / "abc.ids").write_bytes(b"x" * 600_000)
    monkeypatch.setattr(uploads.revisions, "project_bytes", lambda conn, pid: 0)
    monkeypatch.setattr(uploads.jobs_repo, "active_pipeline_payloads", lambda conn: [])
    monkeypatch.setattr(uploads.projects_repo, "ids_hashes", lambda conn, pid: {"abc", "gone"})
    files = [SimpleNamespace(sha256="f1", size_bytes=600_000)] * 2  # one blob, attached twice
    monkeypatch.setattr(uploads.calculations_repo, "list_files", lambda conn, pid: files[:1])
    uploads._check_quota(None, replace(settings, project_quota_mb=2), 1)
    with pytest.raises(uploads.QuotaExceededError):
        uploads._check_quota(None, settings, 1)


def sleep_task(path, seconds: float) -> int:
    with open(path, "a") as log:
        log.write("x")
    time.sleep(seconds)
    return os.getpid()


def _fill_slots(monkeypatch) -> None:
    slots = BoundedSemaphore(1)
    slots.acquire()
    monkeypatch.setattr(isolated, "_slots", slots)


def test_full_slots_answer_503_with_retry_after_and_livez_still_answers(tmp_path, monkeypatch) -> None:
    _fill_slots(monkeypatch)
    monkeypatch.setattr(isolated, "WAIT_S", 2.0)
    app = api_app.create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}"), run_jobs=False)
    app.get("/slow/{n}")(lambda n: isolated.call(f"{__name__}:pid_task", f"slow-{n}"))

    async def drive():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            waiting = [asyncio.create_task(client.get(f"/slow/{n}")) for n in range(60)]
            await asyncio.sleep(0.3)
            started = time.monotonic()
            live = await client.get("/api/v1/livez")
            return live, time.monotonic() - started, await asyncio.gather(*waiting)

    live, seconds, slow = asyncio.run(drive())
    assert live.status_code == 200
    assert seconds < 1.0
    assert {r.status_code for r in slow} == {503}
    assert slow[0].headers["retry-after"] == str(isolated.RETRY_AFTER_S)


def test_identical_concurrent_calls_share_one_child(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(isolated, "WAIT_S", 120.0)  # a loaded test machine spawns slowly
    marker = tmp_path / "runs"
    with ThreadPoolExecutor(4) as pool:
        results = set(pool.map(lambda _: isolated.call(f"{__name__}:sleep_task", marker, 0.5), range(4)))
    assert len(results) == 1
    assert marker.read_text() == "x"


def test_timeouts_use_the_app_setting_and_are_remembered(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(isolated, "_SETTINGS", isolated._SETTINGS)
    isolated.configure(Settings(tmp_path, "postgresql://db/x", job_timeout_s=0.5, job_mem_mb=123))
    assert (isolated._SETTINGS.job_mem_mb, isolated._SETTINGS.db_url) == (123, "sqlite://")
    runs, run = [], runner._run
    monkeypatch.setattr(runner, "_run", lambda *args: runs.append(1) or run(*args))
    for _ in range(2):
        with pytest.raises(isolated.IsolatedError) as failed:
            isolated.call(f"{__name__}:sleep_task", tmp_path / "runs", 60)
        assert failed.value.code == "timeout"
    assert len(runs) == 1


@pytest.mark.parametrize(
    ("code", "status"),
    [("timeout", 504), ("insufficient_disk_space", 507), ("busy", 503), ("worker_crashed", 422)],
)
def test_isolated_errors_map_to_http_status(tmp_path, code: str, status: int) -> None:
    app = api_app.create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}"), run_jobs=False)

    def fail() -> None:
        raise isolated.IsolatedError("no", code)

    app.get("/fail")(fail)
    assert TestClient(app).get("/fail").status_code == status


def test_child_environment_is_an_allowlist(monkeypatch) -> None:
    for name in ("PGSSLKEY", "DATABASE_URL", "AXIOM_CLASH_ISOLATE_MB", "AXIOM_TOKEN"):
        monkeypatch.setenv(name, "v")
    env = runner._child_env("postgresql+psycopg://db/axiom")
    assert {"PGSSLKEY", "AXIOM_CLASH_ISOLATE_MB", "PATH", "HOME"} <= env.keys()
    assert not {"DATABASE_URL", "AXIOM_TOKEN"} & env.keys()


def test_coordination_reads_legacy_grids_without_a_db_connection(tmp_path, monkeypatch) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'a.db'}")
    facts = ModelFacts("m", None, None, ())
    models = [SimpleNamespace(name=n, section=None) for n in ("a", "b")]
    project = SimpleNamespace(required_sections=None)
    monkeypatch.setattr(coordination.repo, "get_project", lambda conn, pid: project)
    monkeypatch.setattr(coordination.repo, "list_models", lambda conn, pid: models)
    row = {"name": "m", "decision": None}
    monkeypatch.setattr(coordination, "_latest", lambda conn, m, stage: (row, facts, "sha"))
    monkeypatch.setattr(coordination, "model_sections", lambda *a: None)
    seen, calls = [], []
    monkeypatch.setattr(coordination, "check", lambda facts, **kw: seen.extend(facts) or [])
    (tmp_path / "sha.ifc").write_text("")

    def busy(*args):
        calls.append(engine.pool.checkedout())
        raise isolated.IsolatedError("busy", "busy")

    monkeypatch.setattr(isolated, "call", busy)
    coordination.project_coordination(engine, 1, files_dir=tmp_path)
    assert calls == [0]  # no connection held, and no second wait after "busy"
    assert [f.has_grid_axes for f in seen] == [None, None]


def test_anonymous_rows_are_capped_per_ip_with_a_global_ceiling(caplog) -> None:
    now = [0.0]
    throttle = api_app.AnonymousAuditThrottle(clock=lambda: now[0])
    admitted = [throttle.admit("a") for _ in range(api_app.ANONYMOUS_AUDIT_LIMIT + 5)]
    assert admitted.count((False, None)) == 5
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1
    assert throttle.admit("b")[0]
    for n in range(api_app.ANONYMOUS_AUDIT_CEILING):
        throttle.admit(str(n))
    assert throttle.admit("fresh") == (False, None)
    now[0] = 61.0
    assert throttle.admit("a")[1].endswith("anonymous responses not logged")
    assert throttle.admit("a") == (True, None)


def test_anonymous_404_405_and_422_rows_are_throttled(tmp_path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'a.db'}", auth=True)
    with TestClient(api_app.create_app(settings, run_jobs=False)) as client:
        for _ in range(api_app.ANONYMOUS_AUDIT_LIMIT + 10):
            client.post("/api/v1/nope")
            client.delete("/api/v1/livez")
            client.post("/api/v1/auth/login", json={})
        rows = auth.list_audit_log(client.app.state.engine, limit=1000)
    assert len(rows) == api_app.ANONYMOUS_AUDIT_LIMIT


def test_cobie_csv_has_a_utf8_bom(ifc_path) -> None:
    body, _ = export_cobie(ifc_path("rev1"))
    with ZipFile(io.BytesIO(body)) as archive:
        sheets = [n for n in archive.namelist() if n.endswith(".csv")]
        assert all(archive.read(n).startswith(b"\xef\xbb\xbf") for n in sheets)


def test_interactive_reads_never_wait_the_background_job_timeout(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(isolated, "_SETTINGS", isolated._SETTINGS)
    for configured, expected in ((900.0, 120.0), (0.5, 0.5)):
        isolated.configure(Settings(tmp_path, "sqlite://", job_timeout_s=configured))
        assert isolated._SETTINGS.job_timeout_s == expected
