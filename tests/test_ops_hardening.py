"""Pilot ops hardening: orphan blobs, per-user queue caps, sign-in throttle, tokens, certificates, .ifczip."""

import io
import threading
import time
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from typer.testing import CliRunner

from axiom.api import create_app
from axiom.cli import app as cli
from axiom.config import Settings, load_settings
from axiom.preflight import check_bind
from axiom.repo.tables import api_tokens, jobs
from axiom.services import auth as accounts
from axiom.services import uploads
from axiom.services.jobs import KINDS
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
        h = {"Authorization": f"Bearer {accounts.issue_token(eng, uid)}"}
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
        h = {"Authorization": f"Bearer {accounts.issue_token(eng, accounts.create_user(eng, 'bob'))}"}
        mid = _model(c, h)
        codes = [_up(c, mid, _blob(i), headers=h) for i in range(3)]
        assert [r.status_code for r in codes] == [202, 202, 429]
        assert codes[2].json()["error"]["code"] == "upload_rate_limited"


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
        h = {"Authorization": f"Bearer {accounts.issue_token(eng, accounts.create_user(eng, 'alice'))}"}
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
    real = uploads.jobs.enqueue
    seen = []

    def racing_enqueue(engine, *a, **kw):
        sha = next(iter(p.stem for p in s.files_dir.glob("*.ifc")))
        t = threading.Thread(target=uploads.discard_unused_blob, args=(engine, s, sha))
        t.start()
        t.join(0.3)  # with the lock it waits; without it, it deletes the blob now
        seen.append(t.is_alive())
        out = real(engine, *a, **kw)
        t.join(5)
        return out

    monkeypatch.setattr(uploads.jobs, "enqueue", racing_enqueue)
    assert _up(c, mid, _blob(9)).status_code == 202
    assert len(_blobs(s)) == 1 and seen == [True]


@pytest.mark.parametrize("raw", ["0", "-5"])
def test_non_positive_token_max_days_falls_back_to_90_with_a_warning(monkeypatch, caplog, raw):
    monkeypatch.setenv("AXIOM_TOKEN_MAX_DAYS", raw)
    assert load_settings().token_max_days == 90
    assert "AXIOM_TOKEN_MAX_DAYS" in caplog.text
    monkeypatch.setenv("AXIOM_TOKEN_MAX_DAYS", "30")
    assert load_settings().token_max_days == 30
