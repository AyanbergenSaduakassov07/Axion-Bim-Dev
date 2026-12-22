"""Online SQLite backups with checksummed, content-addressed project files."""

import hashlib
import io
import json
import shutil
import sqlite3
import tarfile
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy.engine import make_url

from axiom.config import Settings
from axiom.repo.db import get_engine, migrate

_VERSION = 1
_DB_NAME = "axiom.db"
_MANIFEST = "manifest.json"


def backup(settings: Settings, out_path: Path) -> None:
    """Write a gzip-compressed tar archive from the live database and stored files."""
    url = make_url(settings.db_url)
    if url.get_backend_name() != "sqlite" or url.database in (None, "", ":memory:"):
        raise ValueError("backup requires a file-backed SQLite database")
    database = Path(url.database).resolve()
    out_path = Path(out_path)
    protected = {
        database.with_name(f"{database.name}{suffix}") for suffix in ("", "-wal", "-shm", "-journal")
    }
    if out_path.resolve() in protected or out_path.resolve().is_relative_to(settings.files_dir.resolve()):
        raise ValueError("backup output must be outside the database and its files directory")

    if not out_path.parent.is_dir():
        raise ValueError(f"output directory does not exist: {out_path.parent}; create it, writable")
    with TemporaryDirectory(dir=out_path.parent) as tmp:
        stage = Path(tmp)
        snapshot = stage / _DB_NAME
        head = _snapshot(database, snapshot)
        staged_archive = stage / "backup.tar.gz"
        staged_archive.touch(mode=0o600)
        with tarfile.open(staged_archive, "w:gz", dereference=True) as archive:
            hashes = {_DB_NAME: _add_file(archive, snapshot, _DB_NAME)}
            # Blobs are published before rows can reference them. Ignore in-progress uploads and edits.
            for blob in sorted(settings.files_dir.glob("*")):
                if blob.is_file() and not blob.is_symlink() and blob.suffix != ".part":
                    name = f"files/{blob.name}"
                    hashes[name] = _add_file(archive, blob, name)
            data = json.dumps({"version": _VERSION, "alembic_head": head, "sha256": hashes}).encode()
            manifest = tarfile.TarInfo(_MANIFEST)
            manifest.size = len(data)
            archive.addfile(manifest, io.BytesIO(data))
        staged_archive.replace(out_path)


def rotate_backups(directory: Path, keep: int) -> list[Path]:
    """Delete older backup archives in `directory`, keeping the `keep` newest `*.tar.gz` files."""
    if keep < 1:
        raise ValueError("keep must be at least 1")
    archives = sorted(
        (p for p in Path(directory).glob("*.tar.gz") if p.is_file() and not p.is_symlink()),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
        reverse=True,
    )
    removed: list[Path] = []
    for stale in archives[keep:]:
        stale.unlink()
        removed.append(stale)
    return removed


def restore(in_path: Path, data_dir: Path) -> None:
    """Verify the archive before restoring it to an empty or new data directory."""
    data_dir = Path(data_dir)
    if data_dir.is_symlink() or (data_dir.exists() and (not data_dir.is_dir() or any(data_dir.iterdir()))):
        raise ValueError(f"restore target is not empty: {data_dir}")

    try:
        with tarfile.open(in_path, "r:gz") as archive:
            _restore_verified(archive, _verify(archive), data_dir)
    except (tarfile.TarError, EOFError) as error:
        raise ValueError("invalid backup archive") from error


def _restore_verified(archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], data_dir: Path) -> None:
    # A fixed staging directory reserves the target and works when data_dir is a mounted volume.
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    stage = data_dir / ".restore"
    try:
        stage.mkdir(mode=0o700)
    except FileExistsError as error:
        raise ValueError(f"restore target is not empty: {data_dir}") from error
    try:
        if any(path != stage for path in data_dir.iterdir()):
            raise ValueError(f"restore target is not empty: {data_dir}")
        (stage / "files").mkdir()
        for member in members.values():
            with archive.extractfile(member) as stream, (stage / member.name).open("wb") as target:
                shutil.copyfileobj(stream, target)
        engine = get_engine(f"sqlite:///{stage / _DB_NAME}")
        try:
            migrate(engine)
        finally:
            engine.dispose()
        (stage / "files").rename(data_dir / "files")
        try:
            (stage / _DB_NAME).rename(data_dir / _DB_NAME)
        except OSError:
            (data_dir / "files").rename(stage / "files")
            raise
    finally:
        shutil.rmtree(stage)


def _snapshot(database: Path, target: Path) -> str:
    try:
        with (
            closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(target)) as snapshot,
        ):
            source.backup(snapshot)
            row = snapshot.execute("SELECT version_num FROM alembic_version").fetchone()
            if row is None:
                raise ValueError("SQLite database has no Alembic revision")
            return row[0]
    except sqlite3.Error as error:
        raise ValueError(f"could not back up SQLite database: {error}") from error


class _HashingReader(io.BufferedReader):
    def __init__(self, path: Path) -> None:
        super().__init__(path.open("rb", buffering=0))
        self.digest = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        data = super().read(size)
        self.digest.update(data)
        return data


def _add_file(archive: tarfile.TarFile, path: Path, name: str) -> str:
    with _HashingReader(path) as source:
        archive.addfile(archive.gettarinfo(fileobj=source, arcname=name), source)
        return source.digest.hexdigest()


def _verify(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    members = {}
    hashes = {}
    manifest = None
    for member in archive:
        name = member.name
        if name in members or not member.isfile() or not _member_allowed(name):
            raise ValueError(f"invalid archive member: {name!r}")
        members[name] = member
        with archive.extractfile(member) as stream:
            if name == _MANIFEST:
                manifest = json.load(stream)
            else:
                hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()

    if (
        not isinstance(manifest, dict)
        or manifest.get("version") != _VERSION
        or not isinstance(manifest.get("alembic_head"), str)
        or not isinstance(manifest.get("sha256"), dict)
        or _DB_NAME not in hashes
    ):
        raise ValueError("invalid backup manifest")
    expected = manifest["sha256"]
    if expected.keys() != hashes.keys():
        raise ValueError("backup manifest does not match archive members")
    for name, sha256 in hashes.items():
        if sha256 != expected[name]:
            raise ValueError(f"SHA-256 mismatch for {name}")
    del members[_MANIFEST]
    return members


def _member_allowed(name: str) -> bool:
    parent, _, filename = name.rpartition("/")
    return name in {_DB_NAME, _MANIFEST} or (
        parent == "files" and filename not in {"", ".", ".."} and "\\" not in filename
    )
