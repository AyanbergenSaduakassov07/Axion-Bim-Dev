"""Controlled IFC edits (P17 §3): propose -> approve (bound to the preview digest) -> apply -> undo.

The stored source file is only ever read. Every applied action writes a new header-stamped file and
ingests it as a new revision, so the (model_id, file_sha256) dedup cannot return an older revision.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import ifcopenshell
from pydantic import TypeAdapter
from sqlalchemy import Engine, Row
from sqlalchemy.exc import IntegrityError

from axiom.config import Settings
from axiom.edit import writer
from axiom.edit.operations import Operation
from axiom.extract import file_sha256
from axiom.jobs import isolated
from axiom.repo import comparisons as cmp_repo
from axiom.repo import edits as repo
from axiom.repo import projects as projects_repo
from axiom.repo.db import get_engine, write_transaction
from axiom.repo.revisions import HeadMoved
from axiom.repo.scope import _project_of
from axiom.services import audits, comparisons, revisions, uploads

log = logging.getLogger(__name__)

_OP = TypeAdapter(Operation)
PROPOSED, APPROVED, APPLIED, REJECTED, STALE, FAILED = (
    "proposed",
    "approved",
    "applied",
    "rejected",
    "stale",
    "failed",
)


class EditConflict(Exception):
    """409: the action cannot move in its current state (stale base, digest mismatch, wrong state)."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Action:
    id: int
    model_id: int
    state: str
    base_revision_id: int
    base_file_sha256: str
    op: dict
    preview: dict
    preview_digest: str
    proposed_by: str
    approved_by: str | None
    undo_of: int | None
    result_revision_id: int | None
    audit_run_id: int | None
    comparison_id: int | None
    error_code: str | None
    error_detail: str | None
    created_at: datetime
    approved_at: datetime | None
    applied_at: datetime | None

    @classmethod
    def from_row(cls, r: Row) -> Action:
        preview = {key: value for key, value in r.preview_json.items() if key != "approved_by"}
        return cls(
            r.id, r.model_id, r.state, r.base_revision_id, r.base_file_sha256, r.op_json, preview,
            r.preview_digest, r.proposed_by, r.preview_json.get("approved_by"), r.undo_of,
            r.result_revision_id, r.audit_run_id, r.comparison_id,
            r.error_code, r.error_detail, r.created_at, r.approved_at, r.applied_at,
        )  # fmt: skip


def digest(base_sha: str, op: dict, preview: dict, undo_of: int | None) -> str:
    payload = {"base": base_sha, "op": op, "preview": preview, "undo_of": undo_of}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def propose(engine: Engine, files_dir: Path, model_id: int, op: Operation, *, proposed_by: str) -> Action:
    """Preview against the model head. Writer errors (PreconditionError, UnsupportedEdit) propagate; nothing
    is stored for a rejected proposal."""
    with engine.connect() as conn:
        head = repo.head_revision(conn, model_id)
    if head is None:
        raise repo.UnknownEdit(model_id)
    op_json = op.model_dump(mode="json")
    preview = isolated.call("axiom.services.edits:_preview_task", files_dir, head.file_sha256, op_json)
    return _insert(engine, model_id, head, op_json, preview, proposed_by=proposed_by, undo_of=None)


def _preview_task(files_dir: Path, sha: str, op_json: dict) -> dict:
    op = _OP.validate_python(op_json)
    return asdict(writer.preview(_read(files_dir, sha), op))


def _apply_task(payload: dict, settings: Settings) -> dict:
    engine = get_engine(settings.db_url)
    try:
        try:
            action = apply(engine, settings.files_dir, payload["action_id"], settings=settings)
            return {"status": "ok", "action": action}
        except EditConflict as exc:
            return {"status": "conflict", "code": exc.code, "detail": exc.detail}
        except (writer.PreconditionError, writer.UnsupportedEdit, uploads.QuotaExceededError) as exc:
            return {"status": "error", "error": exc}
    finally:
        engine.dispose()


def apply_isolated(engine: Engine, settings: Settings, action_id: int) -> Action:
    """Apply in a child process so IFC parsing, writing and auditing never run in the API process."""
    action = _load(engine, action_id)
    _require_state(action, APPROVED)
    _require_fresh(engine, action)
    result, error, code = isolated.run(f"{__name__}:_apply_task", {"action_id": action_id}, settings)
    if error is not None:
        log.error("edit %s failed in child [%s]: %s", action_id, code, error)
        try:
            return _set(
                engine, action_id, (APPROVED,), state=FAILED, error_code="apply_failed", error_detail=error
            )
        except EditConflict:
            current = _load(engine, action_id)
            if current.state in (APPLIED, FAILED):
                return current
            if current.state == STALE:
                raise EditConflict("stale", "the model has a newer revision than this proposal") from None
            raise
    if result["status"] == "conflict":
        raise EditConflict(result["code"], result["detail"])
    if result["status"] == "error":
        raise result["error"]
    return result["action"]


def undo(engine: Engine, action_id: int, *, proposed_by: str) -> Action:
    """Propose restoring the undone action's base content; only while its result is still the head."""
    with engine.connect() as conn:
        done = Action.from_row(repo.get(conn, action_id))
        head = repo.head_revision(conn, done.model_id)
    if done.state != APPLIED:
        raise EditConflict("invalid_state", f"action {action_id} is {done.state}, not applied")
    if head.id != done.result_revision_id:
        raise EditConflict("stale", "the model has a newer revision than this edit's result")
    swapped = done.preview | {"before": done.preview["after"], "after": done.preview["before"]}
    return _insert(engine, done.model_id, head, done.op, swapped, proposed_by=proposed_by, undo_of=action_id)


def approve(engine: Engine, action_id: int, *, preview_digest: str, approved_by: str = "local") -> Action:
    action = _load(engine, action_id)
    _require_state(action, PROPOSED)
    if preview_digest != action.preview_digest:
        raise EditConflict("digest_mismatch", "approval does not match the previewed change")
    _require_fresh(engine, action)
    # Store the approver with the state change. The digest still covers only the preview fields.
    return _set(
        engine, action_id, (PROPOSED,), state=APPROVED, approved_at=_now(),
        preview_json=action.preview | {"approved_by": approved_by},
    )  # fmt: skip


def reject(engine: Engine, action_id: int) -> Action:
    action = _load(engine, action_id)
    if action.state not in (PROPOSED, APPROVED):
        raise EditConflict("invalid_state", f"action {action_id} is {action.state}")
    return _set(engine, action_id, (PROPOSED, APPROVED), state=REJECTED)


def apply(
    engine: Engine, files_dir: Path, action_id: int, *, settings: Settings | None = None
) -> Action:
    """Write a new file, ingest, audit with the base revision's options, compare with the base."""
    action = _load(engine, action_id)
    _require_state(action, APPROVED)
    _require_fresh(engine, action)
    data = _output_bytes(engine, files_dir, action)
    applied_at = _now()
    try:
        stored = _store_checked(
            engine, settings, action.model_id, files_dir, _stamp(data, action.id, applied_at)
        )
        base_seq = revisions.revision_seq(engine, action.base_revision_id)
        try:
            ingested = revisions.ingest(
                engine, action.model_id, stored, files_dir=files_dir, after_seq=base_seq
            )
        except (HeadMoved, IntegrityError) as e:  # another apply or upload landed after the freshness check
            _set(engine, action_id, (APPROVED,), state=STALE, error_code="stale", error_detail=str(e))
            raise EditConflict("stale", "the model has a newer revision than this proposal") from e
        if (
            not ingested.created
        ):  # the stamp makes this impossible; never record an old revision as the result
            raise RuntimeError(f"ingest returned existing revision {ingested.revision_id}")
        audit = audits.run_audit(
            engine, ingested.revision_id, files_dir=files_dir, **_audit_options(engine, files_dir, action)
        )
        comparison = comparisons.compare(engine, action.base_revision_id, ingested.revision_id)
    except (EditConflict, uploads.QuotaExceededError):
        raise
    except Exception as e:  # files already written stay; the action records the failure
        log.exception("edit %s failed during apply", action_id)
        return _set(
            engine, action_id, (APPROVED,), state=FAILED, error_code="apply_failed", error_detail=str(e)
        )
    return _set(
        engine, action_id, (APPROVED,), state=APPLIED, applied_at=applied_at,
        result_revision_id=ingested.revision_id, audit_run_id=audit.audit_run_id,
        comparison_id=comparison.comparison_id,
    )  # fmt: skip


def get(engine: Engine, action_id: int) -> Action:
    return _load(engine, action_id)


def list_actions(engine: Engine, model_id: int) -> list[Action]:
    with engine.connect() as conn:
        return [Action.from_row(r) for r in repo.list_for_model(conn, model_id)]


def _output_bytes(engine: Engine, files_dir: Path, action: Action) -> bytes:
    if action.undo_of is not None:
        undone = _load(engine, action.undo_of)
        return _read(files_dir, undone.base_file_sha256)
    op = _OP.validate_python(action.op)
    result = writer.apply(_read(files_dir, action.base_file_sha256), op)
    if digest(action.base_file_sha256, action.op, asdict(result.diff), None) != action.preview_digest:
        raise EditConflict("stale", "the change no longer matches its preview")
    return result.new_bytes


def _audit_options(engine: Engine, files_dir: Path, action: Action) -> dict:
    """Same IDS and geometry as the base revision's latest audit; built-ins only when it was never audited."""
    with engine.connect() as conn:
        base = cmp_repo.latest_audit(conn, action.base_revision_id)
    if base is None:
        audits.run_audit(engine, action.base_revision_id, files_dir=files_dir)
        return {}
    geometry = bool(base.summary_json.get("reproducibility", {}).get("geometry"))
    return {"ids_path": files_dir / f"{base.ids_hash}.ids" if base.ids_hash else None, "geometry": geometry}


def _stamp(data: bytes, action_id: int, at: datetime) -> bytes:
    f = ifcopenshell.file.from_string(data.decode())
    f.header.file_name.name = f"axiom-action-{action_id}.ifc"
    f.header.file_name.time_stamp = at.isoformat(timespec="seconds")
    return f.to_string().encode()


def _store_checked(
    engine: Engine, settings: Settings | None, model_id: int, files_dir: Path, data: bytes
) -> Path:
    """Check project quota under the writer lock before publishing the stamped IFC blob."""
    if settings is None:
        return _store(files_dir, data)
    sha = hashlib.sha256(data).hexdigest()
    with write_transaction(engine) as conn:
        project_id = _project_of(conn, "model", model_id)
        added = 0 if sha in projects_repo.project_file_shas(conn, project_id) else len(data)
        uploads._check_quota(conn, settings, project_id, added)
        return _store(files_dir, data)


def _store(files_dir: Path, data: bytes) -> Path:
    """Content-addressed write via temp file + atomic rename; an existing file is never overwritten."""
    sha = hashlib.sha256(data).hexdigest()
    dest = files_dir / f"{sha}.ifc"
    if not dest.exists():
        tmp = files_dir / f".edit-{sha}.part"
        try:
            tmp.write_bytes(data)
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return dest


def _read(files_dir: Path, sha: str) -> bytes:
    path = files_dir / f"{sha}.ifc"
    if file_sha256(path) != sha:
        raise RuntimeError(f"stored file {sha[:12]} does not match its hash")
    return path.read_bytes()


def _require_state(action: Action, state: str) -> None:
    if action.state != state:
        raise EditConflict("invalid_state", f"action {action.id} is {action.state}, not {state}")


def _require_fresh(engine: Engine, action: Action) -> None:
    with engine.connect() as conn:
        head = repo.head_revision(conn, action.model_id)
    if head.id != action.base_revision_id or head.file_sha256 != action.base_file_sha256:
        _set(
            engine,
            action.id,
            (PROPOSED, APPROVED),
            state=STALE,
            error_code="stale",
            error_detail=f"head is revision {head.id}",
        )
        raise EditConflict("stale", "the model has a newer revision than this proposal")


def _insert(engine, model_id, head, op_json, preview, *, proposed_by, undo_of) -> Action:
    row = {
        "model_id": model_id, "base_revision_id": head.id, "base_file_sha256": head.file_sha256,
        "op_json": op_json, "preview_json": preview,
        "preview_digest": digest(head.file_sha256, op_json, preview, undo_of),
        "proposed_by": proposed_by, "state": PROPOSED, "undo_of": undo_of,
    }  # fmt: skip
    with engine.begin() as conn:
        return Action.from_row(repo.insert_action(conn, row))


def _load(engine: Engine, action_id: int) -> Action:
    with engine.connect() as conn:
        return Action.from_row(repo.get(conn, action_id))


def _set(engine: Engine, action_id: int, from_states: tuple[str, ...], **fields) -> Action:
    with engine.begin() as conn:
        row = repo.set_fields(conn, action_id, fields, from_states)
    if row is None:
        raise EditConflict("invalid_state", f"action {action_id} left {'/'.join(from_states)} concurrently")
    return Action.from_row(row)


def _now() -> datetime:
    return datetime.now(UTC)
