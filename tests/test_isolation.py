"""W70: untrusted files are parsed in the job child, secrets stay out of it, and related caps."""

import io
import os
from dataclasses import replace
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from axiom.api import app as api_app
from axiom.config import Settings
from axiom.jobs import isolated, runner
from axiom.report.cobie import export_cobie
from axiom.services import uploads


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


def test_anonymous_401_rows_are_capped_and_summarised() -> None:
    now = [0.0]
    throttle = api_app.AnonymousAuditThrottle(clock=lambda: now[0])
    admitted = [throttle.admit() for _ in range(api_app.ANONYMOUS_AUDIT_LIMIT + 5)]
    assert admitted.count((False, None)) == 5
    now[0] = 61.0
    assert throttle.admit() == (True, "5 anonymous 401 responses not logged")
    assert throttle.admit() == (True, None)


def test_cobie_csv_has_a_utf8_bom(ifc_path) -> None:
    body, _ = export_cobie(ifc_path("rev1"))
    with ZipFile(io.BytesIO(body)) as archive:
        sheets = [n for n in archive.namelist() if n.endswith(".csv")]
        assert all(archive.read(n).startswith(b"\xef\xbb\xbf") for n in sheets)
