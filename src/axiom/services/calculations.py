"""Engineer-entered calculation records, review and attachment storage."""

from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime
from typing import BinaryIO

from sqlalchemy import Connection, Engine, Row

from axiom.config import Settings
from axiom.repo import auth as auth_repo
from axiom.repo import browse as browse_repo
from axiom.repo import calculations as repo
from axiom.repo.db import write_transaction
from axiom.repo.scope import project_of
from axiom.services import browse, uploads

MAX_ATTACHMENT_MB = 50


class ReviewConflict(ValueError):
    pass


class ReviewForbidden(PermissionError):
    pass


def _require_approve(row: Row, may_approve: bool) -> None:
    # Editing resets an approval, so editors may not edit either: they would then delete the draft.
    if row.status == "approved" and not may_approve:
        raise ReviewForbidden("changing an approved calculation requires the approve action")


def _not_found() -> LookupError:
    return LookupError("calculation not found")


def _found(row: Row | None) -> Row:
    if row is None:
        raise _not_found()
    return row


def _require_project(conn: Connection, project_id: int) -> None:
    if browse_repo.get_project(conn, project_id) is None:
        raise LookupError("project not found")


def _public(row: Row) -> dict:
    """The record as the API serves it: `contributor_ids` only drives the review rules."""
    return {k: v for k, v in row._asdict().items() if k != "contributor_ids"}


def _detail(conn: Connection, row: Row) -> dict:
    files = repo.list_files(conn, row.project_id, row.id)
    return {**_public(row), "files": [f._asdict() for f in files]}


def list_calculations(engine: Engine, project_id: int, *, global_id: str | None = None) -> list[dict]:
    with engine.connect() as conn:
        _require_project(conn, project_id)
        rows = repo.list_calculations(conn, project_id)
        files = defaultdict(list)
        for f in repo.list_files(conn, project_id):
            files[f.calculation_id].append(f._asdict())
        return [
            {**_public(row), "files": files[row.id]}
            for row in rows
            if global_id is None or global_id in row.element_global_ids
        ]


def for_element(engine: Engine, revision_id: int, global_id: str) -> list[dict]:
    project_id = project_of(engine, "revision", revision_id)
    browse.get_element(engine, revision_id, global_id)
    return list_calculations(engine, project_id, global_id=global_id)


def get(engine: Engine, project_id: int, calculation_id: int) -> dict:
    with engine.connect() as conn:
        return _detail(conn, _found(repo.get(conn, project_id, calculation_id)))


def _clause_source(values: dict) -> dict:
    if "clause" not in values:
        return values
    return {**values, "clause_source": "engineer_entered" if values["clause"] else "pending_source"}


def _contributors(row: Row, actor: int | None) -> list[int]:
    """Everyone who wrote to the record. Never shrinks, not even when the review is reset."""
    return sorted({*row.contributor_ids, *([] if actor is None else [actor])})


def create(engine: Engine, project_id: int, actor: int | None, values: dict) -> dict:
    with engine.begin() as conn:
        _require_project(conn, project_id)
        row = repo.create(
            conn,
            {**_clause_source(values), "project_id": project_id, "created_by": actor, "status": "draft"}
            | {"contributor_ids": [] if actor is None else [actor]},
        )
        return {**_public(row), "files": []}


def _review(row: Row, status: str, actor: int | None, now: datetime) -> dict:
    if actor is None:
        raise ReviewConflict("review requires an authenticated user")
    if row.status == "draft" and status == "checked":
        if actor in (row.created_by, *row.contributor_ids):
            raise ReviewConflict("an author or contributor cannot check their own calculation")
        return {"status": status, "checked_by": actor, "checked_at": now}
    if row.status == "checked" and status == "approved":
        if actor in (row.created_by, row.checked_by, *row.contributor_ids):
            raise ReviewConflict("the approver must be neither an author, a contributor nor the checker")
        return {"status": status, "approved_by": actor, "approved_at": now}
    raise ReviewConflict("calculations must move from draft to checked to approved")


def _reset_review(conn: Connection, row: Row, actor: int | None, *, attachment: bool = False) -> dict:
    if row.status == "draft":
        return {}
    path = f"/api/v1/projects/{row.project_id}/calculations/{row.id}"
    auth_repo.record(
        conn,
        user_id=actor,
        method="POST" if attachment else "PATCH",
        path=path + "/files" if attachment else path,
        project_id=row.project_id,
        status=201 if attachment else 200,
        action="calculation_reset",
        detail=f"{row.status} → draft",
    )
    return {
        "status": "draft",
        "checked_by": None,
        "checked_at": None,
        "approved_by": None,
        "approved_at": None,
    }


def update(
    engine: Engine,
    project_id: int,
    calculation_id: int,
    actor: int | None,
    values: dict,
    *,
    may_approve: bool = True,
) -> dict:
    if not values:
        return get(engine, project_id, calculation_id)
    with engine.begin() as conn:
        row = _found(repo.lock(conn, project_id, calculation_id))
        _require_approve(row, may_approve)
        if values.get("status") == "approved" and not may_approve:
            raise ReviewForbidden("approving a calculation requires the approve action")
        now = datetime.now(UTC)
        if "status" in values:
            changes = _review(row, values["status"], actor, now)
        else:
            changes = _clause_source(values) | _reset_review(conn, row, actor)
            changes["contributor_ids"] = _contributors(row, actor)
        return _detail(conn, repo.save(conn, row, {**changes, "updated_at": now}))


def remove(engine: Engine, project_id: int, calculation_id: int, *, may_approve: bool = True) -> None:
    with engine.begin() as conn:
        _require_approve(_found(repo.lock(conn, project_id, calculation_id)), may_approve)
        if not repo.remove(conn, project_id, calculation_id):
            raise _not_found()


def attach(
    engine: Engine,
    settings: Settings,
    project_id: int,
    calculation_id: int,
    actor: int | None,
    *,
    src: BinaryIO,
    filename: str,
    may_approve: bool = True,
) -> dict:
    with engine.connect() as conn:
        _found(repo.get(conn, project_id, calculation_id))
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or "\x00" in name:
        raise ValueError("attachment filename is required")
    limits = replace(settings, max_upload_mb=min(settings.max_upload_mb, MAX_ATTACHMENT_MB))
    tmp, sha = uploads._receive(src, name, "", limits)
    try:
        size = tmp.stat().st_size
        directory = settings.files_dir / "calculations"
        directory.mkdir(parents=True, exist_ok=True)
        with write_transaction(engine) as conn:
            row = _found(repo.lock(conn, project_id, calculation_id))
            _require_approve(row, may_approve)
            added = 0 if any(f.sha256 == sha for f in repo.list_files(conn, project_id)) else size
            uploads._check_quota(conn, settings, project_id, added)
            changes = _reset_review(conn, row, actor, attachment=True)
            changes |= {"contributor_ids": _contributors(row, actor), "updated_at": datetime.now(UTC)}
            repo.save(conn, row, changes)
            saved = repo.add_file(
                conn, {"calculation_id": calculation_id, "filename": name, "sha256": sha, "size_bytes": size}
            )._asdict()
            uploads._commit(tmp, directory / sha)
            return saved
    finally:
        tmp.unlink(missing_ok=True)
