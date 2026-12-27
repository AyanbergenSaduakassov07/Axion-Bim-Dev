import io
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine
from typer.testing import CliRunner

from axiom.backup import backup, restore, rotate_backups
from axiom.cli import app
from axiom.config import Settings
from axiom.extract import file_sha256
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.services import audits, browse, projects, revisions, uploads


@pytest.fixture
def source(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    return Settings(data_dir=data_dir, db_url=f"sqlite:///{data_dir / 'live.db'}")


def _file_hashes(data_dir: Path) -> dict[str, str]:
    return {f"files/{path.name}": file_sha256(path) for path in (data_dir / "files").iterdir()}


def _seed(engine: Engine, settings: Settings, clean: Path) -> tuple[int, int]:
    model_id = projects.ensure_model(engine, "Backup drill", "Structure")
    revision = revisions.ingest(engine, model_id, clean, files_dir=settings.files_dir)
    ids = Path(__file__).parent / "fixtures" / "ids" / "edge.ids"
    with ids.open("rb") as stream:
        ids_hash = uploads.accept_ids(settings, stream, ids.name)
    audit = audits.run_audit(
        engine,
        revision.revision_id,
        ids_path=settings.files_dir / f"{ids_hash}.ids",
        files_dir=settings.files_dir,
    )
    return model_id, audit.audit_run_id


def _records(engine: Engine, model_id: int, audit_id: int) -> tuple[list, list, list]:
    return (
        browse.list_projects(engine),
        browse.list_revisions(engine, model_id),
        browse.findings(engine, audit_id, {}),
    )


def test_backup_wipe_restore(source: Settings, tmp_path: Path, ifc_path) -> None:
    engine = get_engine(source.db_url)
    migrate(engine)
    model_id, audit_id = _seed(engine, source, ifc_path("clean"))
    records = _records(engine, model_id, audit_id)
    assert all(records)
    hashes = _file_hashes(source.data_dir)
    assert len(hashes) == 2

    archive_path = tmp_path / "backup.tar.gz"
    with engine.begin() as writer:
        writer.exec_driver_sql("UPDATE projects SET name = ?", ("Uncommitted",))
        assert (source.data_dir / "live.db-wal").stat().st_size > 0
        backup(source, archive_path)
    engine.dispose()
    shutil.rmtree(source.data_dir)

    with tarfile.open(archive_path, "r:gz") as archive:
        with archive.extractfile("manifest.json") as stream:
            manifest = json.load(stream)
        assert manifest["version"] == 1
        assert manifest["alembic_head"] == ScriptDirectory.from_config(alembic_config()).get_current_head()
        assert set(archive.getnames()) == {"manifest.json", "axiom.db", *hashes}
        assert manifest["sha256"].keys() == {"axiom.db", *hashes}
        assert {name: manifest["sha256"][name] for name in hashes} == hashes

    restore(archive_path, source.data_dir)
    restored = get_engine(f"sqlite:///{source.data_dir / 'axiom.db'}")
    try:
        assert _records(restored, model_id, audit_id) == records
        assert _file_hashes(source.data_dir) == hashes
    finally:
        restored.dispose()


def test_restore_rejects_tampering_before_writing(source: Settings, tmp_path: Path) -> None:
    engine = get_engine(source.db_url)
    migrate(engine)
    engine.dispose()
    source.files_dir.mkdir()
    (source.files_dir / "blob.ifc").write_bytes(b"original")
    archive_path = tmp_path / "backup.tar.gz"
    backup(source, archive_path)
    tampered = tmp_path / "tampered.tar.gz"
    with tarfile.open(archive_path, "r:gz") as original, tarfile.open(tampered, "w:gz") as modified:
        for member in original:
            if member.name == "files/blob.ifc":
                modified.addfile(member, io.BytesIO(b"tampered"))
            else:
                with original.extractfile(member) as stream:
                    modified.addfile(member, stream)

    target = tmp_path / "empty"
    target.mkdir()
    with pytest.raises(ValueError, match="SHA-256.*files/blob.ifc"):
        restore(tampered, target)
    assert list(target.iterdir()) == []


def test_restore_refuses_a_nonempty_target(source: Settings, tmp_path: Path) -> None:
    engine = get_engine(source.db_url)
    migrate(engine)
    engine.dispose()
    archive_path = tmp_path / "backup.tar.gz"
    backup(source, archive_path)
    before = {path.name for path in source.data_dir.iterdir()}

    with pytest.raises(ValueError, match="not empty"):
        restore(archive_path, source.data_dir)
    assert {path.name for path in source.data_dir.iterdir()} == before


def test_backup_rejects_postgres(source: Settings, tmp_path: Path) -> None:
    archive_path = tmp_path / "backup.tar.gz"
    with pytest.raises(ValueError, match="SQLite"):
        backup(replace(source, db_url="postgresql://localhost/axiom"), archive_path)
    assert not archive_path.exists()


def test_backup_and_restore_cli_migrates_older_database(source: Settings, tmp_path: Path) -> None:
    engine = get_engine(source.db_url)
    config = alembic_config(engine)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0016")
    projects.create_project(engine, "Older data")
    engine.dispose()

    runner = CliRunner()
    archive_path = tmp_path / "backup.tar.gz"
    result = runner.invoke(
        app,
        ["backup", str(archive_path)],
        env={"AXIOM_DATA_DIR": str(source.data_dir), "AXIOM_DB_URL": source.db_url},
    )
    assert result.exit_code == 0, result.output
    target = tmp_path / "restored"
    target.mkdir()
    target_inode = target.stat().st_ino
    result = runner.invoke(app, ["restore", str(archive_path), "--data-dir", str(target)])
    assert result.exit_code == 0, result.output
    assert target.stat().st_ino == target_inode
    with closing(sqlite3.connect(target / "axiom.db")) as connection:
        assert connection.execute("SELECT name FROM projects").fetchone() == ("Older data",)
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            ScriptDirectory.from_config(alembic_config()).get_current_head(),
        )


def test_rotation_and_drill(source: Settings, tmp_path: Path) -> None:
    engine = get_engine(source.db_url)
    migrate(engine)
    projects.create_project(engine, "Drill project")
    engine.dispose()

    backups = tmp_path / "backups"
    backups.mkdir()
    created = []
    for idx in range(4):
        path = backups / f"axiom-{idx}.tar.gz"
        backup(source, path)
        os.utime(path, (1_700_000_000 + idx, 1_700_000_000 + idx))
        created.append(path)

    with pytest.raises(ValueError, match="at least 1"):
        rotate_backups(backups, 0)

    removed = rotate_backups(backups, 2)
    assert removed == [created[1], created[0]]
    assert sorted(p.name for p in backups.glob("*.tar.gz")) == ["axiom-2.tar.gz", "axiom-3.tar.gz"]

    runner = CliRunner()
    next_archive = backups / "axiom-4.tar.gz"
    result = runner.invoke(
        app,
        ["backup", str(next_archive), "--keep", "2"],
        env={"AXIOM_DATA_DIR": str(source.data_dir), "AXIOM_DB_URL": source.db_url},
    )
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in backups.glob("*.tar.gz")) == ["axiom-3.tar.gz", "axiom-4.tar.gz"]

    script = Path(__file__).resolve().parents[1] / "scripts" / "restore_drill.sh"
    drill = subprocess.run(
        ["bash", str(script), str(next_archive)], check=False, capture_output=True, text=True
    )
    assert drill.returncode == 0, drill.stderr + drill.stdout
    assert "restore drill ok:" in drill.stdout
    assert "projects=1" in drill.stdout


def test_backup_names_missing_output_directory(source: Settings, tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        ["backup", str(tmp_path / "missing" / "b.tar.gz")],
        env={"AXIOM_DATA_DIR": str(source.data_dir), "AXIOM_DB_URL": source.db_url},
    )
    assert result.exit_code == 2
    assert "directory does not exist" in result.output.replace("\n", " ").replace("│", "")


@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_drill_rejects_damaged_ifc(source: Settings, tmp_path: Path, ifc_path, damage: str) -> None:
    engine = get_engine(source.db_url)
    migrate(engine)
    _seed(engine, source, ifc_path("clean"))
    engine.dispose()
    blob = next(source.files_dir.glob("*.ifc"))
    if damage == "missing":
        blob.unlink()
    else:
        blob.write_bytes(b"changed")
    archive = tmp_path / "bad.tar.gz"
    backup(source, archive)
    script = Path(__file__).resolve().parents[1] / "scripts" / "restore_drill.sh"
    drill = subprocess.run(
        ["bash", str(script), str(archive)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "AXIOM_DB_URL": source.db_url, "AXIOM_DATA_DIR": str(source.data_dir)},
    )
    assert drill.returncode != 0
    assert f"{damage}: {blob.name}" in drill.stdout
    assert "restore drill ok:" not in drill.stdout
