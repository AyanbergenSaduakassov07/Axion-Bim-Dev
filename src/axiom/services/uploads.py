"""Upload intake: validate, hash, content-address, enqueue. No IFC parsing here (D-06, D-18)."""

from __future__ import annotations

import errno
import hashlib
import logging
import re
import threading
import uuid
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO

from ifcopenshell import ifcopenshell_wrapper
from sqlalchemy import Connection, Engine

from axiom.config import Settings
from axiom.ids import load_ids
from axiom.preflight import _free_upload_bytes
from axiom.repo import browse as browse_repo
from axiom.repo import calculations as calculations_repo
from axiom.repo import comparisons as audit_repo
from axiom.repo import jobs as jobs_repo
from axiom.repo import projects as projects_repo
from axiom.repo import revisions
from axiom.repo.db import write_transaction
from axiom.services import browse, gate, jobs

IFC_MAGIC = b"ISO-10303-21;"
FILE_SCHEMA = re.compile(rb"FILE_SCHEMA\s*\(\s*\(\s*'([A-Za-z0-9_]+)'")
HEADER_BYTES = 64 * 1024
CHUNK = 1024 * 1024
MAX_IDS_MB = 10
IFCZIP_MAX_ENTRIES = 16
IFCZIP_MAX_RATIO = 100  # STEP text compresses ~10-30x; far beyond that is a bomb
SHA256 = re.compile(r"^[0-9a-f]{64}$")
DISK_MESSAGE = "There is not enough disk space to store this upload."
log = logging.getLogger(__name__)
_reserve_lock = threading.Lock()
_reserved = [0]  # bytes of free space claimed by in-flight uploads (2x their received size)
_written = [0]  # bytes all in-flight uploads have written (already missing from the measured free space)


class InvalidUpload(ValueError):
    pass


class UploadRevisionNotFound(LookupError):
    pass


class TooLargeError(InvalidUpload):
    pass


class InsufficientDiskError(Exception):
    """The data dir cannot hold the upload with 2x headroom (HTTP 507)."""


class QuotaExceededError(TooLargeError):
    pass


def accept_revision(
    engine: Engine,
    settings: Settings,
    model_id: int,
    src: BinaryIO,
    filename: str,
    *,
    stage: gate.DeliveryStage,
    suitability: str | None = None,
    revision_code: str | None = None,
    ids_hash: str | None = None,
    geometry: bool = False,
    kinds: dict[str, str] = jobs.KINDS,
    user_id: int | None = None,
) -> int:
    """Validate + store an IFC upload and enqueue the pipeline job. Returns the job id."""
    project_id = browse.get_model(engine, model_id)["project_id"]
    if ids_hash is not None and not (
        SHA256.match(ids_hash) and (settings.files_dir / f"{ids_hash}.ids").exists()
    ):
        raise InvalidUpload("unknown ids_hash; upload the IDS file first")
    tmp, sha = _prepare_ifc(src, filename, settings)
    published = False
    try:
        payload = pipeline_payload(model_id, sha, ids_hash, geometry) | {
            "stage": stage,
            "suitability": (suitability or "").strip() or None,
            "revision_code": (revision_code or "").strip() or None,
            "project_id": project_id,
            "bytes": tmp.stat().st_size,
            "orig_name": Path(filename.replace("\\", "/")).name[:200],
        }
        with write_transaction(engine) as conn:
            if browse_repo.get_model(conn, model_id) is None:
                raise UploadRevisionNotFound(f"model {model_id} not found")
            if ids_hash is not None and not (settings.files_dir / f"{ids_hash}.ids").exists():
                raise InvalidUpload("unknown ids_hash; upload the IDS file first")  # deleted meanwhile
            job_id = jobs.enqueue_in_transaction(
                conn,
                "pipeline",
                payload,
                kinds=kinds,
                user_id=user_id,
                max_active=settings.max_user_jobs,
                max_per_hour=settings.max_user_uploads_per_hour,
            )
            _check_quota(conn, settings, project_id)
            dest = settings.files_dir / f"{sha}.ifc"
            published = not dest.exists()
            _commit(tmp, dest)
        return job_id
    except BaseException:
        if published:
            discard_unused_blob(engine, settings, sha)
        raise
    finally:
        tmp.unlink(missing_ok=True)


def discard_unused_blob(engine: Engine, settings: Settings, sha: str) -> None:
    """Delete the stored IFC when no revision and no waiting job refers to it (failed or refused uploads)."""
    with write_transaction(engine) as conn:
        if projects_repo.shas_in_use(conn, {sha}) or any(
            p.get("file_sha256") == sha for p in jobs_repo.active_pipeline_payloads(conn)
        ):
            return
        (settings.files_dir / f"{sha}.ifc").unlink(missing_ok=True)


def reaudit(
    engine: Engine,
    revision_id: int,
    *,
    kinds: dict[str, str] = jobs.KINDS,
    user_id: int | None = None,
    settings: Settings | None = None,
) -> int:
    """Queue a fresh audit of a stored revision with the IDS and geometry setting of its latest audit; the
    pipeline job runs the project's current packs. Returns the job id."""
    with engine.connect() as conn:
        rev = browse_repo.get_revision(conn, revision_id)
        if rev is None:
            raise UploadRevisionNotFound(f"revision {revision_id} not found")
        last = audit_repo.latest_audit(conn, revision_id)
    repro = last.summary_json.get("reproducibility", {}) if last else {}
    payload = pipeline_payload(
        rev.model_id, rev.file_sha256, last and last.ids_hash, bool(repro.get("geometry"))
    )
    caps = {"max_active": settings.max_user_jobs} if settings else {}
    return jobs.enqueue(engine, "pipeline", payload, kinds=kinds, user_id=user_id, **caps)


@contextmanager
def store_ifc(
    engine: Engine, settings: Settings, project_id: int, src: BinaryIO, filename: str
) -> Iterator[tuple[Connection, str]]:
    """Publish the IFC only after the caller registers its job under the same writer lock."""
    tmp, sha = _prepare_ifc(src, filename, settings)
    published = False
    try:
        with write_transaction(engine) as conn:
            yield conn, sha
            _check_quota(conn, settings, project_id, tmp.stat().st_size)
            dest = settings.files_dir / f"{sha}.ifc"
            published = not dest.exists()
            _commit(tmp, dest)
    except BaseException:
        if published:
            discard_unused_blob(engine, settings, sha)
        raise
    finally:
        tmp.unlink(missing_ok=True)


def _prepare_ifc(src: BinaryIO, filename: str, settings: Settings) -> tuple[Path, str]:
    if filename.lower().endswith(".ifczip"):
        zipped, _ = _receive(src, filename, ".ifczip", settings)
        try:
            tmp, sha = _extract_ifczip(zipped, settings)
        finally:
            zipped.unlink(missing_ok=True)
    else:
        tmp, sha = _receive(src, filename, ".ifc", settings)
    try:
        if not _has_step_header(tmp):
            raise InvalidUpload("not an IFC file: missing the ISO-10303-21 header")
        _check_schema(tmp)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return tmp, sha


def pipeline_payload(model_id: int, sha: str, ids_hash: str | None = None, geometry: bool = False) -> dict:
    return {"model_id": model_id, "file_sha256": sha, "ids_hash": ids_hash, "geometry": geometry}


def accept_ids(settings: Settings, src: BinaryIO, filename: str) -> str:
    """Validate an IDS file against the IDS 1.0 XSD and store it. Returns its sha256 (the ids_hash)."""
    with receive_ids(settings, src, filename) as (tmp, sha):
        publish_ids(settings, tmp, sha)
    return sha


@contextmanager
def receive_ids(settings: Settings, src: BinaryIO, filename: str) -> Iterator[tuple[Path, str]]:
    """A validated temp file and its sha256; publish it under the lock that records the reference."""
    limits = replace(settings, max_upload_mb=min(settings.max_upload_mb, MAX_IDS_MB))
    tmp, sha = _receive(src, filename, ".ids", limits)
    try:
        try:
            load_ids(tmp)
        except (ValueError, SyntaxError) as e:  # SyntaxError covers xml ParseError
            raise InvalidUpload(f"invalid IDS file {filename}: does not match the IDS 1.0 XSD") from e
        yield tmp, sha
    finally:
        tmp.unlink(missing_ok=True)


def publish_ids(settings: Settings, tmp: Path, sha: str) -> None:
    _commit(tmp, settings.files_dir / f"{sha}.ids")


def _receive(src: BinaryIO, filename: str, suffix: str, settings: Settings) -> tuple[Path, str]:
    if not filename.lower().endswith(suffix):
        raise InvalidUpload(f"expected a {suffix} file")
    limit = settings.max_upload_mb * 1024 * 1024
    settings.files_dir.mkdir(parents=True, exist_ok=True)
    tmp = settings.files_dir / f".upload-{uuid.uuid4().hex}.part"
    digest, size = hashlib.sha256(), 0
    held = mine = 0  # this upload's share of _reserved and of _written
    try:
        with tmp.open("wb") as out:
            while chunk := src.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise TooLargeError(f"file exceeds the {settings.max_upload_mb} MB upload limit")
                with _reserve_lock:  # re-measure: finished uploads leave files behind
                    free = _free_upload_bytes(settings.files_dir) + _written[0]  # add back in-flight bytes
                    if free - (_reserved[0] - held) < 2 * size:
                        raise InsufficientDiskError(DISK_MESSAGE)
                    _reserved[0] += 2 * size - held
                    held = 2 * size
                    _written[0] += len(chunk)
                    mine += len(chunk)
                digest.update(chunk)
                out.write(chunk)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        if e.errno != errno.ENOSPC:
            raise
        log.warning("upload rejected: disk full while writing %s", filename)
        raise InsufficientDiskError(DISK_MESSAGE) from e
    except BaseException as e:
        if isinstance(e, InsufficientDiskError):
            log.warning("upload rejected: free disk below 2x upload size (%s)", filename)
        tmp.unlink(missing_ok=True)
        raise
    finally:
        with _reserve_lock:
            _reserved[0] -= held
            _written[0] -= mine
    return tmp, digest.hexdigest()


def _extract_ifczip(archive: Path, settings: Settings) -> tuple[Path, str]:
    """Stream the one .ifc out of an .ifczip. The member name is never used as a path; entry count, ratio and
    uncompressed size are capped, and the size is enforced while reading, not from the zip's own header."""
    limit = settings.max_upload_mb * 1024 * 1024
    too_big = f"the .ifczip expands beyond the {settings.max_upload_mb} MB limit"
    try:
        with zipfile.ZipFile(archive) as zf:
            members = zf.infolist()
            if len(members) > IFCZIP_MAX_ENTRIES:
                raise InvalidUpload(f"the .ifczip has more than {IFCZIP_MAX_ENTRIES} entries")
            ifcs = [m for m in members if m.filename.lower().endswith(".ifc") and not m.is_dir()]
            if len(ifcs) != 1:
                raise InvalidUpload("the .ifczip must contain exactly one .ifc file")
            (member,) = ifcs
            parts = member.filename.replace("\\", "/").split("/")
            if member.filename.startswith(("/", "\\")) or ".." in parts:
                raise InvalidUpload("the .ifczip contains an unsafe file path")
            if member.flag_bits & 0x1:
                raise InvalidUpload("encrypted .ifczip files are not supported")
            if member.file_size > limit or member.file_size > IFCZIP_MAX_RATIO * max(member.compress_size, 1):
                raise TooLargeError(f"the .ifczip expands beyond the {settings.max_upload_mb} MB limit")
            tmp = settings.files_dir / f".upload-{uuid.uuid4().hex}.part"
            digest, size = hashlib.sha256(), 0
            try:
                with zf.open(member) as inner, tmp.open("wb") as out:
                    while chunk := inner.read(CHUNK):
                        size += len(chunk)
                        if size > limit:
                            raise TooLargeError(too_big)
                        digest.update(chunk)
                        out.write(chunk)
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError) as e:
        raise InvalidUpload("not a readable .ifczip archive; export a plain .ifc instead") from e
    return tmp, digest.hexdigest()


def _check_quota(conn: Connection, settings: Settings, project_id: int, size: int = 0) -> None:
    if settings.project_quota_mb <= 0:
        return
    stored = revisions.project_bytes(conn, project_id)
    pending = {
        (p["model_id"], p["file_sha256"]): p["bytes"]
        for p in jobs_repo.active_pipeline_payloads(conn)
        if p.get("project_id") == project_id and p.get("bytes")
    }
    stored += sum(
        count
        for (model_id, sha), count in pending.items()
        if revisions.find_by_hash(conn, model_id, sha) is None
    )
    stored += _extra_bytes(conn, settings, project_id)
    if stored + size > settings.project_quota_mb * 1024 * 1024:
        raise QuotaExceededError(f"upload would exceed the project's {settings.project_quota_mb} MB quota")


def _extra_bytes(conn: Connection, settings: Settings, project_id: int) -> int:
    """The project's other stored blobs: calculation attachments and IDS files, each counted once."""
    attached = {f.sha256: f.size_bytes for f in calculations_repo.list_files(conn, project_id)}
    ids_files = (settings.files_dir / f"{h}.ids" for h in projects_repo.ids_hashes(conn, project_id))
    return sum(attached.values()) + sum(p.stat().st_size for p in ids_files if p.is_file())


def _has_step_header(path: Path) -> bool:
    with path.open("rb") as fh:
        head = fh.read(64).lstrip(b"\xef\xbb\xbf \t\r\n")
    return head.startswith(IFC_MAGIC)


def _check_schema(path: Path) -> None:
    """Reject a schema IfcOpenShell cannot open (e.g. the IFC4X2 draft) before a job fails on it."""
    with path.open("rb") as fh:
        found = FILE_SCHEMA.search(fh.read(HEADER_BYTES))
    if not found:
        return  # no readable FILE_SCHEMA: the pipeline reports the header problem
    name = found.group(1).decode("ascii", "replace").upper()
    try:
        ifcopenshell_wrapper.schema_by_name(name)
    except RuntimeError:
        raise InvalidUpload(f"unsupported IFC schema {name}: export as IFC2X3, IFC4 or IFC4X3_ADD2") from None


def _commit(tmp: Path, dest: Path) -> None:
    if not dest.exists():
        tmp.replace(dest)  # atomic rename within files_dir
