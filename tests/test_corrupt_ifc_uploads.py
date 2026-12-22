"""An unsupervised pilot must survive bad uploads: no 500, a terminal job, a clean error, DB intact."""

import io
import re
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs.runner import ERROR_CODES
from axiom.services.jobs import KINDS
from tests.jobkinds import TEST_KINDS

V1 = "/api/v1"
LEAK = re.compile(r"Traceback|\.py\"|/Users/|/private/|/tmp/|/var/")
SLOW_S = 30


def _drop_endsec_end(raw: bytes) -> bytes:
    return b"\n".join(ln for ln in raw.split(b"\n") if not ln.startswith((b"ENDSEC", b"END-ISO")))


def _dup_ids(raw: bytes) -> bytes:
    lines = raw.split(b"\n")
    first = next(i for i, ln in enumerate(lines) if ln.startswith(b"#"))
    return b"\n".join(lines[: first + 1] + [lines[first]] * 3 + lines[first + 1 :])


def _dangling(raw: bytes) -> bytes:
    return re.sub(rb"#(\d+)", lambda m: b"#" + str(int(m.group(1)) + 900000).encode(), raw, count=40)


def _zip(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("model.ifc", raw)
    return buf.getvalue()


def _schema(name: str):
    return lambda raw: re.sub(rb"FILE_SCHEMA\(\('[^']*'\)\)", f"FILE_SCHEMA(('{name}'))".encode(), raw)


def _huge_header(raw: bytes) -> bytes:
    return raw.replace(b"FILE_DESCRIPTION", b"FILE_NAME('" + b"A" * 300_000 + b"');\nFILE_DESCRIPTION", 1)


CASES = {
    "empty": lambda raw: b"",
    "nul_garbage": lambda raw: b"\x00" * 4096,
    "truncated_10": lambda raw: raw[: len(raw) // 10],
    "truncated_50": lambda raw: raw[: len(raw) // 2],
    "truncated_90": lambda raw: raw[: len(raw) * 9 // 10],
    "missing_endsec_end": _drop_endsec_end,
    "duplicate_ids": _dup_ids,
    "dangling_refs": _dangling,
    "schema_ifc4x2": _schema("IFC4X2"),
    "schema_ifc4x1": _schema("IFC4X1"),
    "schema_unknown": _schema("IFC99"),
    "crlf": lambda raw: raw.replace(b"\n", b"\r\n"),
    "utf16": lambda raw: raw.decode("latin-1").encode("utf-16"),
    "zip_as_ifc": _zip,
    "oversize_header_line": _huge_header,
}
SKIP: dict[str, str] = {}  # case -> reason, for anything needing more than SLOW_S


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", max_upload_mb=5, job_timeout_s=60
    )
    with TestClient(create_app(settings, kinds=KINDS | TEST_KINDS, poll_s=0.05)) as c:
        yield c


def _wait(c: TestClient, job_id: int) -> dict:
    deadline = time.monotonic() + SLOW_S
    while time.monotonic() < deadline:
        job = c.get(f"{V1}/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} still {job['status']} after {SLOW_S}s (hang)")


def _post(c: TestClient, model_id: int, data: bytes, name: str = "bad.ifc"):
    return c.post(
        f"{V1}/models/{model_id}/revisions", files={"file": (name, data)}, data={"stage": "unknown"}
    )


def _assert_clean_outcome(c: TestClient, r) -> None:
    assert r.status_code < 500, r.text
    if r.status_code == 202:
        job = _wait(c, r.json()["job_id"])
        if job["status"] == "error":
            msg = job["error_message"]
            assert msg and not LEAK.search(msg), msg
            assert job["error_code"] in ERROR_CODES, job
    else:
        err = r.json()["error"]
        assert re.fullmatch(r"[a-z_]+", err["code"]) and err["message"], err
        assert not LEAK.search(err["message"]), err


@pytest.mark.parametrize("case", CASES)
def test_corrupt_upload_is_contained(client, ifc_path, case):
    if case in SKIP:
        pytest.skip(SKIP[case])
    valid = Path(ifc_path("clean")).read_bytes()
    project = client.post(f"{V1}/projects", json={"name": "P"}).json()
    model_id = client.post(f"{V1}/projects/{project['id']}/models", json={"name": "M"}).json()["id"]

    _assert_clean_outcome(client, _post(client, model_id, CASES[case](valid)))

    with client.app.state.engine.connect() as conn:
        assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
        assert not conn.execute(text("SELECT 1 FROM jobs WHERE status IN ('queued','running')")).first()

    r = _post(client, model_id, valid, "good.ifc")
    assert r.status_code == 202, r.text
    assert _wait(client, r.json()["job_id"])["status"] == "done"


@pytest.mark.parametrize("schema", ["IFC4X3", "IFC4X1", "IFC99"])
def test_unsupported_schema_is_refused_before_any_job_exists(client, ifc_path, schema):
    """Audit, comparison and clash jobs only see ingested revisions, so the upload gate covers them all."""
    valid = Path(ifc_path("clean")).read_bytes()
    project = client.post(f"{V1}/projects", json={"name": "P"}).json()
    model_id = client.post(f"{V1}/projects/{project['id']}/models", json={"name": "M"}).json()["id"]
    r = _post(client, model_id, _schema(schema)(valid))
    assert r.status_code == 400 and f"unsupported IFC schema {schema}" in r.json()["error"]["message"]
    with client.app.state.engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM jobs")).scalar() == 0


def test_pipeline_job_classifies_an_unsupported_schema_that_bypasses_the_gate(tmp_path, ifc_path):
    """The queued pipeline job (ingest, then audit and comparison) fails with unsupported_schema."""
    from axiom.config import Settings  # noqa: PLC0415
    from axiom.jobs import kinds  # noqa: PLC0415
    from axiom.jobs.runner import JobFailed  # noqa: PLC0415

    raw = _schema("IFC99")(Path(ifc_path("clean")).read_bytes())
    sha = "0" * 64
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}")
    settings.files_dir.mkdir(parents=True, exist_ok=True)
    (settings.files_dir / f"{sha}.ifc").write_bytes(raw)
    with pytest.raises(JobFailed) as e:
        kinds.pipeline({"model_id": 1, "file_sha256": sha}, settings)
    assert e.value.code == "unsupported_schema", e.value.evidence
