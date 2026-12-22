"""Upload disk guard: a full disk fails cleanly (507) with no partial file and no DB change."""

import errno
import shutil
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import uploads

V1 = "/api/v1"
IDS = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"


@pytest.fixture
def env(tmp_path):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}")
    with TestClient(create_app(settings, run_jobs=False)) as c:
        pid = c.post(f"{V1}/projects", json={"name": "P"}).json()["id"]
        mid = c.post(f"{V1}/projects/{pid}/models", json={"name": "M"}).json()["id"]
        yield c, mid, settings


def _rows(settings) -> dict[str, int]:
    eng = create_engine(settings.db_url)
    with eng.connect() as conn:
        # audit_log records every write attempt (request middleware), including rejected ones.
        names = [
            r[0]
            for r in conn.execute(text("select name from sqlite_master where type='table'"))
            if r[0] != "audit_log"
        ]
        return {n: conn.execute(text(f'select count(*) from "{n}"')).scalar() for n in names}


def _files(settings) -> list[str]:
    return sorted(p.name for p in settings.files_dir.glob("*")) if settings.files_dir.exists() else []


def test_full_disk_rejects_revision_upload(env, monkeypatch):
    c, mid, settings = env
    before_rows, before_files = _rows(settings), _files(settings)
    monkeypatch.setattr(uploads, "_free_upload_bytes", lambda _d: 1024)
    r = c.post(
        f"{V1}/models/{mid}/revisions",
        files={"file": ("a.ifc", b"ISO-10303-21;" + b"x" * 4096, "application/octet-stream")},
        data={"stage": "design"},
    )
    assert r.status_code == 507, r.text
    assert r.json()["error"] == {
        "code": "insufficient_disk_space",
        "message": "There is not enough disk space to store this upload.",
    }
    assert _files(settings) == before_files
    assert _rows(settings) == before_rows


def test_full_disk_rejects_ids_upload_via_disk_usage(env, monkeypatch):
    c, _, settings = env
    before = _files(settings)
    monkeypatch.setattr("axiom.preflight.shutil.disk_usage", lambda _p: shutil._ntuple_diskusage(100, 100, 0))
    r = c.post(f"{V1}/ids", files={"file": ("s.ids", IDS.read_bytes(), "application/xml")})
    assert r.status_code == 507
    assert r.json()["error"]["code"] == "insufficient_disk_space"
    assert _files(settings) == before


def test_enospc_during_read_or_write_is_insufficient_disk(env):
    _, _, settings = env

    class Boom(BytesIO):
        def read(self, *_):
            raise OSError(errno.ENOSPC, "No space left on device")

    with pytest.raises(uploads.InsufficientDiskError):
        uploads.accept_ids(settings, Boom(), "s.ids")
    assert _files(settings) == []


def test_normal_ids_upload_still_works(env):
    c, _, settings = env
    r = c.post(f"{V1}/ids", files={"file": ("s.ids", IDS.read_bytes(), "application/xml")})
    assert r.status_code == 201, r.text
    assert _files(settings) == [f"{r.json()['ids_hash']}.ids"]


def test_guard_uses_free_space_from_before_the_upload(env, monkeypatch):
    """Free space shrinks as the upload is written; only the pre-upload figure counts."""
    _, _, settings = env
    mib = 1024 * 1024
    free = [7 * mib]

    def shrinking(_d):
        value, free[0] = free[0], free[0] - mib
        return value

    monkeypatch.setattr(uploads, "_free_upload_bytes", shrinking)
    path, _ = uploads._receive(BytesIO(b"x" * 3 * mib), "a.ifc", ".ifc", settings)
    assert path.stat().st_size == 3 * mib


def test_concurrent_uploads_share_free_space(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}")
    monkeypatch.setattr(uploads, "_free_upload_bytes", lambda _d: 2500)  # fits one 2x1000, not two
    data = b"ISO-10303-21;" + b"x" * 987
    second = {}

    class Gate(BytesIO):  # the second upload runs entirely while the first is mid-flight
        def read(self, n=-1):
            second["reads"] = second.get("reads", 0) + 1
            if second["reads"] == 2:  # first chunk already reserved
                with pytest.raises(uploads.InsufficientDiskError):
                    uploads._receive(BytesIO(data), "b.ifc", ".ifc", settings)
            return super().read(n)

    tmp, _ = uploads._receive(Gate(data), "a.ifc", ".ifc", settings)
    assert tmp.exists()
    assert uploads._reserved[0] == 0
