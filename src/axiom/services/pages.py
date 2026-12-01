"""Project pages: Markdown notes that never touch the gate, score or findings (P24/T9)."""

from datetime import UTC, datetime

from sqlalchemy import Connection, Engine

from axiom.repo import browse as browse_repo
from axiom.repo import pages as repo


def _require_project(conn: Connection, project_id: int) -> None:
    if browse_repo.get_project(conn, project_id) is None:
        raise LookupError("project not found")


def _check_parent(conn: Connection, project_id: int, page_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    by_id = {r.id: r.parent_id for r in repo.list_pages(conn, project_id)}
    if parent_id not in by_id:
        raise ValueError("parent page not found in this project")
    node: int | None = parent_id
    while node is not None:  # walk up: a page can't move under itself or its own subpage
        if node == page_id:
            raise ValueError("a page cannot be moved under itself")
        node = by_id.get(node)


def list_pages(engine: Engine, project_id: int) -> list[dict]:
    with engine.connect() as conn:
        _require_project(conn, project_id)
        return [r._asdict() for r in repo.list_pages(conn, project_id)]


def get(engine: Engine, project_id: int, page_id: int) -> dict:
    with engine.connect() as conn:
        row = repo.get(conn, project_id, page_id)
    if row is None:
        raise LookupError("page not found")
    return row._asdict()


def create(engine: Engine, project_id: int, actor: int | None, values: dict) -> dict:
    with engine.begin() as conn:
        _require_project(conn, project_id)
        _check_parent(conn, project_id, None, values.get("parent_id"))
        row = repo.create(
            conn, {**values, "project_id": project_id, "created_by": actor, "updated_by": actor}
        )
        return row._asdict()


def update(engine: Engine, project_id: int, page_id: int, actor: int | None, values: dict) -> dict:
    with engine.begin() as conn:
        if repo.get(conn, project_id, page_id) is None:
            raise LookupError("page not found")
        if "parent_id" in values:
            _check_parent(conn, project_id, page_id, values["parent_id"])
        row = repo.save(
            conn, project_id, page_id, {**values, "updated_by": actor, "updated_at": datetime.now(UTC)}
        )
        return row._asdict()


def remove(engine: Engine, project_id: int, page_id: int) -> None:
    with engine.begin() as conn:
        if not repo.remove(conn, project_id, page_id):
            raise LookupError("page not found")
