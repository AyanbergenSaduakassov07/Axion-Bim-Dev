"""Pilot ops hardening: orphan blobs, per-user queue caps, sign-in throttle, tokens, certificates, .ifczip."""

import io
import shutil
import tempfile
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from typer.testing import CliRunner

from axiom.api import create_app, routes
from axiom.cli import app as cli
from axiom.config import Settings, load_settings
from axiom.jobs import Runner
from axiom.preflight import check_bind
from axiom.repo import jobs as job_repo
from axiom.repo.auth import export_audit_log
from axiom.repo.db import get_engine, migrate, write_transaction
from axiom.repo.tables import api_tokens, jobs, revisions
from axiom.services import auth as accounts
from axiom.services import uploads
from axiom.services.jobs import KINDS, JobLimitError, claim_next, enqueue
from tests.jobkinds import TEST_KINDS

V1 = "/api/v1"
IDS_BYTES = Path("examples/ids/structural-basic.ids").read_bytes()
HEAD = b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\n"
PASSWORD = "a-password-for-tests"


def _settings(tmp_path, **kw) -> Settings:
    return Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", **kw)


def _blob(tag: int, size: int = 2000) -> bytes:
    return HEAD + b"/* %d */" % tag + b"x" * size


def _blobs(settings) -> list[str]:
    return sorted(p.name for p in settings.files_dir.glob("*.ifc")) if settings.files_dir.exists() else []


def _wait(c: TestClient, job_id: int, headers=None) -> dict:
    end = time.monotonic() + 60
    while time.monotonic() < end:
        job = c.get(f"{V1}/jobs/{job_id}", headers=headers).json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def _model(c: TestClient, headers=None) -> int:
    pid = c.post(f"{V1}/projects", json={"name": "P"}, headers=headers).json()["id"]
    return c.post(f"{V1}/projects/{pid}/models", json={"name": "M"}, headers=headers).json()["id"]


def _up(c: TestClient, mid: int, data: bytes, name: str = "m.ifc", headers=None):
    return c.post(
        f"{V1}/models/{mid}/revisions",
        files={"file": (name, data)},
        data={"stage": "design"},
        headers=headers,
    )


@pytest.fixture
def live(tmp_path):
    s = _settings(tmp_path)
    with TestClient(create_app(s, kinds=KINDS | TEST_KINDS, poll_s=0.05)) as c:
        yield c, s


@pytest.fixture
def idle(tmp_path):
    s = _settings(tmp_path, project_quota_mb=1)
    with TestClient(create_app(s, run_jobs=False)) as c:
        yield c, s


@pytest.fixture
def team(tmp_path):
    s = _settings(tmp_path, auth=True, max_user_jobs=2)
    with TestClient(create_app(s, run_jobs=False)) as c:
        eng = c.app.state.engine
        uid = accounts.create_user(eng, "alice")
        h = {"Authorization": f"Bearer {accounts.issue_token(eng, uid, max_days=90)}"}
        yield c, s, uid, h


# H1 / M8


def test_failed_upload_deletes_its_blob_and_error_names_the_original_file(live):
    c, s = live
    mid = _model(c)
    r = _up(c, mid, _blob(1), name="My Tower.ifc")
    assert r.status_code == 202, r.text
    job = _wait(c, r.json()["job_id"])
    assert job["status"] == "error"
    assert "My Tower.ifc" in job["error_message"]
    assert not any(len(n) > 60 for n in job["error_message"].split()), job["error_message"]
    assert _blobs(s) == []  # no revision, so nothing may keep the blob


def test_queued_uploads_count_toward_the_project_quota(idle):
    c, s = idle
    mid = _model(c)
    codes = [_up(c, mid, _blob(i, 200_000)).status_code for i in range(8)]
    assert codes[:4] == [202] * 4 and 413 in codes, codes  # 1 MB quota / ~200 KB each
    assert len(_blobs(s)) == codes.count(202)  # rejected uploads leave nothing behind


def test_project_delete_removes_jobs_and_ids_files(idle):
    c, s = idle
    pid = c.post(f"{V1}/projects", json={"name": "Gone"}).json()["id"]
    mid = c.post(f"{V1}/projects/{pid}/models", json={"name": "M"}).json()["id"]
    assert _up(c, mid, _blob(1)).status_code == 202
    ids = c.post(f"{V1}/ids", files={"file": ("s.ids", IDS_BYTES)})
    h = ids.json()["ids_hash"]
    assert (
        c.post(
            f"{V1}/projects/{pid}/ids",
            files={"file": ("s.ids", IDS_BYTES)},
        ).status_code
        == 201
    )
    assert c.delete(f"{V1}/projects/{pid}").status_code == 204
    with c.app.state.engine.connect() as conn:
        assert conn.execute(select(jobs)).first() is None
    assert not (s.files_dir / f"{h}.ids").exists() and _blobs(s) == []


# H3


def test_per_user_job_cap_dedupes_identical_uploads_and_cleans_refused_blobs(team):
    c, s, _, h = team
    mid = _model(c, h)
    first = _up(c, mid, _blob(1), headers=h)
    again = _up(c, mid, _blob(1), name="other-name.ifc", headers=h)
    assert first.status_code == again.status_code == 202
    assert first.json()["job_id"] == again.json()["job_id"]  # identical waiting job is reused
    assert _up(c, mid, _blob(2), headers=h).status_code == 202
    refused = _up(c, mid, _blob(3), headers=h)
    assert refused.status_code == 429
    err = refused.json()["error"]
    assert err["code"] == "queue_full" and "очереди" in err["message"] and "кезекте" in err["message"].lower()
    assert len(_blobs(s)) == 2  # the refused upload stored nothing


def test_upload_rate_cap(tmp_path):
    s = _settings(tmp_path, auth=True, max_user_jobs=0, max_user_uploads_per_hour=2)
    with TestClient(create_app(s, run_jobs=False)) as c:
        eng = c.app.state.engine
        tok = accounts.issue_token(eng, accounts.create_user(eng, "bob"), max_days=90)
        h = {"Authorization": f"Bearer {tok}"}
        mid = _model(c, h)
        codes = [_up(c, mid, _blob(i), headers=h) for i in range(3)]
        assert [r.status_code for r in codes] == [202, 202, 429]
        error = codes[2].json()["error"]
        assert error["code"] == "upload_rate_limited"
        assert all(text in error["message"] for text in ("2 per hour", "2 в час", "Сағатына 2"))


# M1


def test_sign_in_throttle_does_not_lock_a_name_from_other_ips_and_normalises_names(tmp_path):
    s = _settings(tmp_path, auth=True)
    with TestClient(create_app(s, run_jobs=False)) as c:
        eng, throttle = c.app.state.engine, c.app.state.sign_in_throttle
        uid = accounts.create_user(eng, "alice")
        accounts.set_password(eng, uid, "alice", PASSWORD)

        def attempt(name, ip, pw="wrong"):
            try:
                accounts.login(eng, throttle, ip, name, pw)
            except accounts.TeamError as e:
                return e.status
            return 200

        for pad in ("alice", " alice", "ALICE ", "alice  ", "Ａlice"):  # padding/case/fullwidth variants
            assert attempt(pad, "1.1.1.1") == 401
        assert attempt("alice", "1.1.1.1") == 429  # one IP is cut off for that name
        assert attempt("alice", "2.2.2.2", PASSWORD) == 200  # a stranger's IP does not lock alice out


# M2


def test_check_bind_refuses_auth_off_on_public_bind(tmp_path):
    assert check_bind(_settings(tmp_path), "0.0.0.0")
    assert not check_bind(_settings(tmp_path), "127.0.0.1")
    assert not check_bind(_settings(tmp_path, auth=True), "0.0.0.0")


def test_serve_refuses_auth_off_public_bind(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AXIOM_AUTH", raising=False)
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: pytest.fail("server must not start"))
    result = CliRunner().invoke(cli, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code == 1 and "Authentication is off" in result.output


# M5


def test_personal_tokens_default_to_an_expiry_and_die_with_the_password(team):
    c, s, uid, _ = team
    eng = c.app.state.engine
    accounts.set_password(eng, uid, "alice", PASSWORD)
    session = c.post(f"{V1}/auth/login", json={"name": "alice", "password": PASSWORD}).json()["token"]
    sh = {"Authorization": f"Bearer {session}"}
    made = c.post(f"{V1}/me/tokens", json={"label": "ci"}, headers=sh).json()
    exp = datetime.fromisoformat(made["expires_at"]).replace(tzinfo=UTC)
    assert timedelta(days=89) < exp - datetime.now(UTC) <= timedelta(days=90, minutes=1)
    assert c.post(f"{V1}/me/tokens", json={"label": "x", "days": 365}, headers=sh).status_code == 422
    api = {"Authorization": f"Bearer {made['token']}"}
    assert c.get(f"{V1}/me", headers=api).status_code == 200
    accounts.set_password(eng, uid, "alice", PASSWORD + "-new")
    assert c.get(f"{V1}/me", headers=api).status_code == 401
    with eng.connect() as conn:
        assert conn.execute(select(api_tokens.c.revoked_at).where(api_tokens.c.kind == "api")).scalars().all()


# M6


def test_certificate_issuer_is_the_signed_in_user_and_undecided_is_refused(tmp_path, ifc_path):
    s = _settings(tmp_path, auth=True)
    with TestClient(create_app(s, kinds=KINDS | TEST_KINDS, poll_s=0.05)) as c:
        eng = c.app.state.engine
        tok = accounts.issue_token(eng, accounts.create_user(eng, "alice"), max_days=90)
        h = {"Authorization": f"Bearer {tok}"}
        mid = _model(c, h)
        pid = c.get(f"{V1}/models/{mid}", headers=h).json()["project_id"]
        with ifc_path("rev1").open("rb") as fh:
            r = c.post(
                f"{V1}/models/{mid}/revisions",
                files={"file": ("a.ifc", fh)},
                data={"stage": "design"},
                headers=h,
            )
        aid = _wait(c, r.json()["job_id"], h)["result"]["audit_run_id"]
        url = f"{V1}/audits/{aid}/certificates"
        policy = {"min_score": 99, "block_severity": "critical", "require_ids": True}
        c.put(f"{V1}/projects/{pid}/gate-policy", json=policy, headers=h)
        undecided = c.post(url, json={"issued_by": "x"}, headers=h)
        assert undecided.status_code == 409 and undecided.json()["error"]["code"] == "gate_undecided"
        policy = {"min_score": 50, "block_severity": "critical", "require_ids": False}
        c.put(f"{V1}/projects/{pid}/gate-policy", json=policy, headers=h)
        ok = c.post(url, json={"issued_by": "<b>Minister</b>"}, headers=h)
        assert ok.status_code == 201, ok.text
        assert ok.json()["payload"]["issued_by"] == "alice"


# M7


def _zip(members: dict[str, bytes], level=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", level) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_ifczip_upload_is_unpacked(live, ifc_path):
    c, s = live
    mid = _model(c)
    raw = ifc_path("rev1").read_bytes()
    r = _up(c, mid, _zip({"model.ifc": raw}), name="model.ifczip")
    assert r.status_code == 202, r.text
    assert _wait(c, r.json()["job_id"])["status"] == "done"


@pytest.mark.parametrize(
    "members",
    [
        {"a.txt": b"hi"},  # no ifc
        {"a.ifc": HEAD, "b.ifc": HEAD},  # two ifc
        {"../evil.ifc": HEAD},  # traversal
        {"a.ifc": HEAD + b"\0" * 20_000_000},  # ratio bomb
    ],
)
def test_ifczip_rejects_bad_archives(live, members):
    c, s = live
    r = _up(c, _model(c), _zip(members), name="x.ifczip")
    assert r.status_code in (400, 413), r.text
    assert _blobs(s) == [] and not list(s.files_dir.glob(".upload-*"))


# review fixes


def test_project_delete_keeps_blob_and_ids_named_by_another_projects_queued_job(idle):
    c, s = idle
    data = _blob(7)
    mids = []
    for name in ("A", "B"):
        pid = c.post(f"{V1}/projects", json={"name": name}).json()["id"]
        mids.append((pid, c.post(f"{V1}/projects/{pid}/models", json={"name": "M"}).json()["id"]))
    h = c.post(f"{V1}/ids", files={"file": ("s.ids", IDS_BYTES)}).json()["ids_hash"]
    assert _up(c, mids[0][1], data).status_code == 202
    r = c.post(
        f"{V1}/models/{mids[1][1]}/revisions",
        files={"file": ("m.ifc", data)},
        data={"stage": "design", "ids_hash": h},
    )
    assert r.status_code == 202, r.text
    assert c.delete(f"{V1}/projects/{mids[0][0]}").status_code == 204
    assert len(_blobs(s)) == 1  # B's queued job still needs it
    assert (s.files_dir / f"{h}.ids").exists()


def test_discard_between_store_and_enqueue_cannot_delete_the_new_blob(idle, monkeypatch):
    c, s = idle
    mid = _model(c)
    real = uploads._commit
    other_engine = get_engine(s.db_url)
    seen = []
    threads = []

    def racing_commit(tmp, dest):
        real(tmp, dest)
        with other_engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA busy_timeout=0")
            try:
                with pytest.raises(OperationalError, match="locked"):
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
            finally:
                conn.exec_driver_sql("PRAGMA busy_timeout=5000")
        t = threading.Thread(target=uploads.discard_unused_blob, args=(other_engine, s, dest.stem))
        threads.append(t)
        t.start()
        t.join(0.3)
        seen.append(t.is_alive())

    monkeypatch.setattr(uploads, "_commit", racing_commit)
    assert _up(c, mid, _blob(9)).status_code == 202
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert len(_blobs(s)) == 1 and seen == [True]


@pytest.mark.parametrize("raw", ["0", "-5"])
def test_non_positive_token_max_days_falls_back_to_90_with_a_warning(monkeypatch, caplog, raw):
    monkeypatch.setenv("AXIOM_TOKEN_MAX_DAYS", raw)
    assert load_settings().token_max_days == 90
    assert "AXIOM_TOKEN_MAX_DAYS" in caplog.text
    monkeypatch.setenv("AXIOM_TOKEN_MAX_DAYS", "30")
    assert load_settings().token_max_days == 30


def test_cancel_queued_upload_releases_blob(idle):
    c, s = idle
    job_id = _up(c, _model(c), _blob(42)).json()["job_id"]
    assert c.post(f"{V1}/jobs/{job_id}/cancel").status_code == 200
    assert c.get(f"{V1}/jobs/{job_id}").json()["status"] == "cancelled"
    assert c.post(f"{V1}/jobs/{job_id}/cancel").status_code == 200
    assert _blobs(s) == []


def test_cancel_running_job_conflicts(idle):

    c, _ = idle
    job_id = _up(c, _model(c), _blob(42)).json()["job_id"]
    assert claim_next(c.app.state.engine).id == job_id
    assert c.post(f"{V1}/jobs/{job_id}/cancel").status_code == 409


def test_restart_cleans_interrupted_upload(idle):

    c, s = idle
    job_id = _up(c, _model(c), _blob(42)).json()["job_id"]
    engine = c.app.state.engine
    assert claim_next(engine).id == job_id
    assert Runner(engine, s).recover() == 1
    assert c.get(f"{V1}/jobs/{job_id}").json()["error_code"] == "interrupted"
    assert _blobs(s) == []


def test_startup_backfills_legacy_token_expiry(tmp_path):
    s = _settings(tmp_path, auth=True, token_max_days=10)
    engine = get_engine(s.db_url)
    migrate(engine)
    uid = accounts.create_user(engine, "legacy")
    token = accounts.issue_token(engine, uid, max_days=90)
    old = datetime.now(UTC) - timedelta(days=200)
    with engine.begin() as conn:
        conn.execute(api_tokens.update().values(expires_at=None, created_at=old))
    with TestClient(create_app(s, run_jobs=False)), engine.connect() as conn:
        expires = conn.execute(select(api_tokens.c.expires_at)).scalar_one().replace(tzinfo=UTC)
    # grace window from startup, never in the past
    assert abs(expires - (datetime.now(UTC) + timedelta(days=10))) < timedelta(minutes=5)
    assert accounts.user_for_token(engine, token, 10) is not None
    with engine.begin() as conn:
        conn.execute(api_tokens.update().values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    assert accounts.user_for_token(engine, token, 10) is None


def test_backfill_leaves_session_rows_alone(tmp_path):
    s = _settings(tmp_path, auth=True)
    engine = get_engine(s.db_url)
    migrate(engine)
    uid = accounts.create_user(engine, "sess")
    with engine.begin() as conn:
        conn.execute(
            api_tokens.insert().values(user_id=uid, token_sha256="x" * 64, kind="session", expires_at=None)
        )
    with TestClient(create_app(s, run_jobs=False)), engine.connect() as conn:
        assert conn.execute(select(api_tokens.c.expires_at)).scalar_one() is None


def test_cli_issued_token_uses_the_configured_max_days(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AXIOM_TOKEN_MAX_DAYS", "10")
    engine = get_engine(load_settings().db_url)
    migrate(engine)
    accounts.create_user(engine, "cli")
    assert CliRunner().invoke(cli, ["user", "token", "cli"]).exit_code == 0
    with engine.connect() as conn:
        created, expires = conn.execute(select(api_tokens.c.created_at, api_tokens.c.expires_at)).one()
    assert expires - created == timedelta(days=10)


def test_list_tokens_can_request_a_page(team):
    c, _, uid, headers = team
    accounts.issue_token(c.app.state.engine, uid, "two", max_days=90)
    accounts.issue_token(c.app.state.engine, uid, "three", max_days=90)
    response = c.get(f"{V1}/me/tokens?limit=1&offset=1", headers=headers)
    assert [item["label"] for item in response.json()] == ["two"]


def test_startup_checks_spool_disk_space(tmp_path, monkeypatch):

    disk_usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: disk_usage._replace(free=1))
    with (
        pytest.raises(RuntimeError, match="disk space"),
        TestClient(create_app(_settings(tmp_path), run_jobs=False)),
    ):
        pass


def test_download_is_audited_with_chain(live, ifc_path):

    c, _ = live
    model = _model(c)
    project_id = c.get(f"{V1}/models/{model}").json()["project_id"]
    job_id = _up(c, model, ifc_path("rev1").read_bytes()).json()["job_id"]
    revision = _wait(c, job_id)["result"]["revision_id"]
    path = f"{V1}/revisions/{revision}/file"
    assert c.get(path).status_code == 200
    with c.app.state.engine.connect() as conn:
        entries = export_audit_log(conn)
    last = entries[-1]
    assert last["method"] == "GET" and last["path"] == path
    assert last["project_id"] == project_id and last["action"] == "download"
    assert len(last["entry_hash"]) == 64 and last["previous_hash"] == entries[-2]["entry_hash"]


def test_job_get_has_status_and_error_enums(idle):
    c, _ = idle
    spec = c.get("/openapi.json").json()
    response = spec["paths"][f"{V1}/jobs/{{job_id}}"]["get"]["responses"]["200"]
    schema_name = response["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    properties = spec["components"]["schemas"][schema_name]["properties"]
    assert "cancelled" in properties["status"]["enum"]
    assert "interrupted" in properties["error_code"]["anyOf"][0]["enum"]


def test_multipart_rollover_uses_data_directory(idle, monkeypatch):

    c, s = idle
    original = tempfile.TemporaryFile
    directories = []

    def temporary_file(*args, **kwargs):
        directories.append(kwargs.get("dir"))
        return original(*args, **kwargs)

    monkeypatch.setattr(tempfile, "TemporaryFile", temporary_file)
    assert _up(c, _model(c), _blob(1, 2 * 1024 * 1024)).status_code == 413
    assert directories == [s.data_dir / "upload-spool"]


def test_signed_in_editor_cannot_cancel_another_users_job(team):
    c, _, _, headers = team
    model = _model(c, headers)
    engine = c.app.state.engine
    job_id = _up(c, model, _blob(52), headers=headers).json()["job_id"]
    project_id = c.get(f"{V1}/models/{model}", headers=headers).json()["project_id"]
    editor_id = accounts.create_user(engine, "other-editor")
    accounts.set_member(engine, project_id, editor_id, "editor")
    editor = {"Authorization": f"Bearer {accounts.issue_token(engine, editor_id, max_days=90)}"}
    assert c.post(f"{V1}/jobs/{job_id}/cancel", headers=editor).status_code == 404
    assert c.get(f"{V1}/jobs/{job_id}", headers=headers).json()["status"] == "queued"


def test_concurrent_job_admission_respects_cap(team, monkeypatch):
    c, settings, user_id, _ = team
    engine = c.app.state.engine
    other = get_engine(settings.db_url)
    first_insert = threading.Event()
    second_insert = threading.Event()
    real_insert = job_repo.insert_job

    def delayed_insert(conn, kind, payload, user_id):
        if payload["request"] == 1:
            first_insert.set()
            second_insert.wait(0.5)
        else:
            second_insert.set()
        return real_insert(conn, kind, payload, user_id)

    monkeypatch.setattr(job_repo, "insert_job", delayed_insert)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(enqueue, engine, "clash", {"request": 1}, user_id=user_id, max_active=1)
        assert first_insert.wait(5)
        second = pool.submit(enqueue, other, "clash", {"request": 2}, user_id=user_id, max_active=1)
        assert first.result(timeout=5)
        with pytest.raises(JobLimitError, match="queue_full"):
            second.result(timeout=5)


def test_running_pipeline_revision_uses_one_quota_reservation(idle):
    c, _ = idle
    model = _model(c)
    data = _blob(1, 430_000)
    assert _up(c, model, data).status_code == 202
    engine = c.app.state.engine
    assert claim_next(engine) is not None
    with engine.begin() as conn:
        conn.execute(
            revisions.insert().values(
                model_id=model,
                seq=1,
                file_sha256=sha256(data).hexdigest(),
                file_size=len(data),
                schema_name="IFC4",
                length_scale=1,
                status="ingested",
                metadata_json={},
            )
        )
    assert _up(c, model, _blob(2, 330_000)).status_code == 202
    assert _up(c, model, _blob(3, 330_000)).status_code == 413


def test_projects_accept_limit_and_offset(idle):
    c, _ = idle
    for name in ("A", "B", "C"):
        assert c.post(f"{V1}/projects", json={"name": name}).status_code == 201
    response = c.get(f"{V1}/projects?limit=1&offset=1")
    assert [row["name"] for row in response.json()] == ["B"]
    assert c.get(f"{V1}/projects?limit=0").status_code == 422


def test_dashboard_defaults_to_utc(monkeypatch):
    zones = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            zones.append(tz)
            return cls(2026, 12, 24, tzinfo=UTC)

    monkeypatch.setattr(routes, "datetime", Clock)
    monkeypatch.setattr(routes.dashboard, "project_dashboard", lambda db, pid, day: {"day": day})
    assert routes.project_dashboard(None, 1)["day"].isoformat() == "2026-12-24"
    assert zones == [UTC]


@pytest.mark.parametrize("error", [KeyError("private detail"), IndexError("private detail")])
def test_programming_lookup_failures_are_internal_errors(tmp_path, error):
    app = create_app(_settings(tmp_path), run_jobs=False)

    @app.get("/broken")
    def broken():
        raise error

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/broken")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "private detail" not in response.text


def test_token_max_days_is_required(tmp_path):
    engine = get_engine(_settings(tmp_path).db_url)
    migrate(engine)
    uid = accounts.create_user(engine, "req")
    with pytest.raises(TypeError):
        accounts.issue_token(engine, uid)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        accounts.user_for_token(engine, "x")  # type: ignore[call-arg]


def test_concurrent_uploads_reserve_quota_or_roll_back(idle):
    c, settings = idle
    model = _model(c)
    start = threading.Barrier(2)

    def upload(tag):
        data = _blob(tag, 600_000)
        start.wait(timeout=5)
        return _up(c, model, data)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(upload, [1, 2]))
    assert sorted(r.status_code for r in responses) == [202, 413]
    accepted = next(r.json()["job_id"] for r in responses if r.status_code == 202)
    with c.app.state.engine.connect() as conn:
        assert list(conn.scalars(select(jobs.c.id))) == [accepted]
    assert len(_blobs(settings)) == 1


def test_postgres_admission_locks_before_taking_quota_snapshot():
    engine = MagicMock()
    engine.dialect.name = "postgresql"
    with write_transaction(engine) as conn:
        assert conn.exec_driver_sql.call_args_list == [
            call("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"),
            call("LOCK TABLE jobs IN SHARE ROW EXCLUSIVE MODE"),
        ]
