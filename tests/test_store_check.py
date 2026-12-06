"""Store and seed integrity checks against temporary data only."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from typer.testing import CliRunner

from axiom.api import create_app
from axiom.cli import app
from axiom.config import Settings
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import models, projects, revisions
from axiom.services.store_check import check_store
from scripts import real_models_demo as seed


@pytest.fixture
def store(tmp_path: Path) -> tuple[Settings, dict[str, str]]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'axiom.db'}")
    settings.files_dir.mkdir()
    files = {name: sha256(name.encode()).hexdigest() for name in ("good", "missing", "tampered")}
    (settings.files_dir / f"{files['good']}.ifc").write_bytes(b"good")
    (settings.files_dir / f"{files['tampered']}.ifc").write_bytes(b"changed")
    engine = get_engine(settings.db_url)
    migrate(engine)
    _add_revisions(engine, files)
    engine.dispose()
    return settings, files


def _add_revisions(engine: Engine, files: dict[str, str]) -> None:
    with engine.begin() as conn:
        conn.execute(projects.insert().values(id=1, name="Project"))
        conn.execute(models.insert().values(id=1, project_id=1, name="Model"))
        for seq, digest in enumerate(files.values(), start=1):
            conn.execute(
                revisions.insert().values(
                    model_id=1,
                    seq=seq,
                    file_sha256=digest,
                    file_size=4,
                    schema_name="IFC4",
                    length_scale=1,
                    status="ready",
                    metadata_json={},
                )
            )


def test_store_check_on_seeded_revisions(store: tuple[Settings, dict[str, str]]) -> None:
    settings, files = store
    engine = get_engine(settings.db_url)
    cheap = {"checked": 3, "missing": [files["missing"]], "corrupt": []}
    assert check_store(engine, settings.files_dir) == cheap
    assert check_store(engine, settings.files_dir, full=True) == cheap | {"corrupt": [files["tampered"]]}
    engine.dispose()


def test_health_reports_missing_files_without_failing_startup(
    store: tuple[Settings, dict[str, str]], caplog: pytest.LogCaptureFixture
) -> None:
    settings, _ = store
    with TestClient(create_app(settings, run_jobs=False)) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["store_missing"] == 1
    assert any("missing" in record.message for record in caplog.records if record.levelname == "WARNING")


def test_health_requires_a_token_when_auth_is_enabled(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'axiom.db'}", auth=True)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        assert client.get("/api/v1/health").status_code == 401


def test_store_check_cli_exit_codes(store: tuple[Settings, dict[str, str]]) -> None:
    settings, files = store
    env = {"AXIOM_DATA_DIR": str(settings.data_dir), "AXIOM_DB_URL": settings.db_url}
    runner = CliRunner()

    cheap = runner.invoke(app, ["store-check", "--json"], env=env)
    assert cheap.exit_code == 1, cheap.output
    assert json.loads(cheap.stdout) == {"checked": 3, "missing": [files["missing"]], "corrupt": []}

    (settings.files_dir / f"{files['missing']}.ifc").write_bytes(b"missing")
    full = runner.invoke(app, ["store-check", "--full", "--json"], env=env)
    assert full.exit_code == 1, full.output
    assert json.loads(full.stdout) == {"checked": 3, "missing": [], "corrupt": [files["tampered"]]}

    cheap = runner.invoke(app, ["store-check"], env=env)
    assert cheap.exit_code == 0, cheap.output
    assert "3" in cheap.stdout

    (settings.files_dir / f"{files['tampered']}.ifc").write_bytes(b"tampered")
    full = runner.invoke(app, ["store-check", "--full", "--json"], env=env)
    assert full.exit_code == 0, full.output
    assert json.loads(full.stdout) == {"checked": 3, "missing": [], "corrupt": []}


@pytest.mark.parametrize("mode", ["mismatch", "no-manifest", "write-manifest"])
def test_seed_manifest_checks_each_upload_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    manifest_path = tmp_path / "manifest.sha256.json"
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    old_path, new_path = models_dir / "old.ifc", models_dir / "new.ifc"
    old_path.write_bytes(b"changed")
    new_path.write_bytes(b"new")
    if mode == "mismatch":
        manifest_path.write_text(
            json.dumps(
                {
                    "models/old.ifc": sha256(b"original").hexdigest(),
                    "models/new.ifc": sha256(b"new").hexdigest(),
                }
            )
        )
    ids = tmp_path / "test.ids"
    ids.write_text("fixture")
    uploads: list[str] = []

    def fake_call(method: str, path: str, *_args: object, **kwargs: tuple[str, bytes]) -> object:
        if method == "GET" and path in {"/projects", "/projects/1/models"}:
            return [{"name": "Project", "id": 1}] if path == "/projects" else []
        if path == "/projects/1/models":
            return {"id": 1}
        if path == "/models/1/revisions":
            uploads.append(kwargs["files"][0])
            return {"job_id": 1}
        return {}

    out_path = tmp_path / "out.json"
    args = ["real_models_demo.py", str(models_dir), str(out_path)]
    monkeypatch.setattr(sys, "argv", args + (["--write-manifest"] if mode == "write-manifest" else []))
    monkeypatch.setattr(seed, "MANIFEST", manifest_path)
    monkeypatch.setattr(seed, "IDS", ids)
    monkeypatch.setattr(seed, "PROJECTS", {"Project": {"Model": [old_path.name, new_path.name]}})
    monkeypatch.setattr(seed, "LOG", [])
    monkeypatch.setattr(seed, "call", fake_call)
    monkeypatch.setattr(seed, "wait", lambda _: {"result": {"revision_id": 1}})
    monkeypatch.setattr(seed, "probe_revision", lambda *_args: None)

    seed.main()

    failures = [entry for entry in json.loads(out_path.read_text()) if not entry["ok"]]
    if mode == "mismatch":
        assert uploads == [new_path.name]
        assert len(failures) == 1
        assert failures[0]["scope"] == "Project / Model / old.ifc"
        assert "manifest" in failures[0]["error"].lower()
        return
    assert uploads == [old_path.name, new_path.name]
    assert failures == []
    if mode == "write-manifest":
        assert json.loads(manifest_path.read_text()) == {
            "models/old.ifc": sha256(b"changed").hexdigest(),
            "models/new.ifc": sha256(b"new").hexdigest(),
        }
    else:
        assert not manifest_path.exists()
