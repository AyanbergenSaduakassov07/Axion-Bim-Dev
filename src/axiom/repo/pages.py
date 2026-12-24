"""Project pages: Markdown notes per project (P24/T9)."""

from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    ForeignKey,
    Integer,
    Row,
    Table,
    Text,
    delete,
    func,
    insert,
    select,
    update,
)

from axiom.repo.tables import metadata

project_pages = Table(
    "project_pages",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("project_id", Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("parent_id", Integer, ForeignKey("project_pages.id", ondelete="CASCADE"), index=True),
    Column("title", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("created_by", Integer, ForeignKey("users.id"), index=True),
    Column("updated_by", Integer, ForeignKey("users.id"), index=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)


def list_pages(conn: Connection, project_id: int) -> list[Row]:
    p = project_pages.c
    return list(conn.execute(select(project_pages).where(p.project_id == project_id).order_by(p.id)))


def get(conn: Connection, project_id: int, page_id: int) -> Row | None:
    p = project_pages.c
    return conn.execute(
        select(project_pages).where(p.project_id == project_id, p.id == page_id)
    ).one_or_none()


def create(conn: Connection, values: dict) -> Row:
    return conn.execute(insert(project_pages).returning(project_pages), values).one()


def save(conn: Connection, project_id: int, page_id: int, values: dict) -> Row | None:
    p = project_pages.c
    stmt = (
        update(project_pages)
        .where(p.project_id == project_id, p.id == page_id)
        .values(**values)
        .returning(project_pages)
    )
    return conn.execute(stmt).one_or_none()


def remove(conn: Connection, project_id: int, page_id: int) -> list[int]:
    """Delete a page and its subpages; returns the deleted ids (SQLite may not enforce ON DELETE CASCADE)."""
    rows = list_pages(conn, project_id)
    doomed, frontier = set(), {page_id} & {r.id for r in rows}
    while frontier:
        doomed |= frontier
        frontier = {r.id for r in rows if r.parent_id in frontier} - doomed
    if doomed:
        conn.execute(delete(project_pages).where(project_pages.c.id.in_(doomed)))
    return sorted(doomed)
