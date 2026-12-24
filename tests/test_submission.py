import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from typer.testing import CliRunner

from axiom.cli import app
from axiom.repo.tables import audit_runs
from axiom.standards import list_packs
from tests.test_api import IDS, V1, _model, _upload, client  # noqa: F401 - client is a fixture
from tests.test_standards_api import KZ, _project_id


@pytest.fixture
def audited(client: TestClient, ifc_path) -> tuple[str, Path]:  # noqa: F811
    model_id = _model(client)
    assert client.put(f"{V1}/projects/{_project_id(client, model_id)}/standards", json=KZ).is_success
    ids = client.post(f"{V1}/ids", files={"file": (IDS.name, IDS.read_bytes())})
    assert ids.status_code == 201, ids.text
    model = ifc_path("rev1")
    job = _upload(client, model_id, model, ids.json()["ids_hash"], stage="design")
    assert job["status"] == "done", job
    return f"{V1}/audits/{job['result']['audit_run_id']}", model


def test_submission_manifest_matches_deterministic_archive(client: TestClient, audited) -> None:  # noqa: F811
    audit_url, model = audited
    url = f"{audit_url}/submission"
    response = client.get(url)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    audit_id = int(audit_url.rsplit("/", 1)[1])
    filename = f"axiom-audit-{audit_id}-submission.zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{filename}"'
    assert client.get(url).content == response.content
    with ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == "axiom-submission/0-draft"
        assert manifest["official_format"] is None
        paths = [entry["path"] for entry in manifest["entries"]]
        assert archive.namelist() == [*sorted(paths), "manifest.json"]
        assert len(paths) == len(set(paths))
        assert len({entry.date_time for entry in archive.infolist()}) == 1
        for entry in manifest["entries"]:
            data = archive.read(entry["path"])
            assert entry["sha256"] == hashlib.sha256(data).hexdigest()
            assert entry["size"] == len(data)
            assert entry["media_type"] and entry["role"]
        assert archive.read("model/revision.ifc") == model.read_bytes()
        assert b"<html" in archive.read("report/audit.html")
        assert json.loads(archive.read("report/audit.json"))["audit"]["id"] == audit_id
        ids = IDS.read_bytes()
        assert archive.read(f"requirements/{hashlib.sha256(ids).hexdigest()}.ids") == ids
        with ZipFile(io.BytesIO(archive.read("issues/audit.bcf"))) as bcf:
            assert b'VersionId="3.0"' in bcf.read("bcf.version")
            assert any(name.endswith(".bcfv") for name in bcf.namelist())
        assert not any(path.startswith("certificate/") for path in paths)


def test_submission_uses_recorded_packs_and_latest_certificate(
    client: TestClient,  # noqa: F811
    audited,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_url, _ = audited
    packs = [pack for pack in list_packs() if pack.jurisdiction == "KZ"]
    monkeypatch.setattr("axiom.services.submissions.list_packs", lambda: [])
    for name in ("First reviewer", "Latest reviewer"):
        certificate = client.post(f"{audit_url}/certificates", json={"issued_by": name})
        assert certificate.status_code == 201, certificate.text
    response = client.get(f"{audit_url}/submission")
    assert response.status_code == 200, response.text
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert [name for name in archive.namelist() if name.startswith("certificate/")] == [
            "certificate/certificate.json"
        ]
        assert json.loads(archive.read("certificate/certificate.json")) == certificate.json()
        for pack in packs:
            for name, data in pack.read_files():
                assert archive.read(f"requirements/{pack.ref}/{name}") == data


def test_historical_submission_requires_matching_pack(
    client: TestClient,  # noqa: F811
    audited,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_url, _ = audited
    url = f"{audit_url}/submission"
    recorded = client.get(url)
    assert recorded.is_success
    with client.app.state.engine.begin() as conn:
        row = audit_runs.c.id == int(audit_url.rsplit("/", 1)[1])
        summary = conn.scalar(select(audit_runs.c.summary_json).where(row))
        summary.pop("pack_files")
        conn.execute(audit_runs.update().where(row).values(summary_json=summary))
    assert client.get(url).content == recorded.content

    packs = list_packs()
    monkeypatch.setattr("axiom.services.submissions.list_packs", lambda: packs[1:])
    response = client.get(url)
    assert response.status_code == 409
    assert "kz-itz-template-buildings@0.2" in response.text


def test_submission_not_found(client: TestClient) -> None:  # noqa: F811
    response = client.get(f"{V1}/audits/999/submission")
    assert response.status_code == 404


def test_submission_rejects_missing_ifc(client: TestClient, audited) -> None:  # noqa: F811
    audit_url, model = audited
    files = client.app.state.settings.files_dir
    (files / f"{hashlib.sha256(model.read_bytes()).hexdigest()}.ifc").unlink()
    response = client.get(f"{audit_url}/submission")
    assert response.status_code == 409
    assert "IFC" in response.text and "storage" in response.text


def test_cli_exports_the_same_submission(
    client: TestClient,  # noqa: F811
    audited,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_url, _ = audited
    settings = client.app.state.settings
    monkeypatch.setenv("AXIOM_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("AXIOM_DB_URL", settings.db_url)
    output = tmp_path / "submission.zip"
    run = CliRunner().invoke(app, ["submission", audit_url.rsplit("/", 1)[1], "--out", str(output)])
    assert run.exit_code == 0, run.output
    assert output.read_bytes() == client.get(f"{audit_url}/submission").content


def _note(body: bytes) -> str:
    with ZipFile(io.BytesIO(body)) as archive:
        return json.loads(archive.read("manifest.json"))["format_note"]


def test_api_and_cli_default_to_russian_submission(
    client: TestClient,  # noqa: F811
    audited,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_url, _ = audited
    spec = client.get("/openapi.json").json()["paths"]["/api/v1/audits/{audit_id}/submission"]["get"]
    assert next(p for p in spec["parameters"] if p["name"] == "lang")["schema"]["default"] == "ru"
    assert "не опубликовал" in _note(client.get(f"{audit_url}/submission").content)
    assert "has not published" in _note(client.get(f"{audit_url}/submission", params={"lang": "en"}).content)
    settings = client.app.state.settings
    monkeypatch.setenv("AXIOM_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("AXIOM_DB_URL", settings.db_url)
    output = tmp_path / "ru.zip"
    run = CliRunner().invoke(app, ["submission", audit_url.rsplit("/", 1)[1], "--out", str(output)])
    assert run.exit_code == 0, run.output
    assert "не опубликовал" in _note(output.read_bytes())
