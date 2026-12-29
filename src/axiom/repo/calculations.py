"""Project calculation register storage."""

from sqlalchemy import (
    JSON,
    Column,
    Connection,
    DateTime,
    ForeignKey,
    Integer,
    Row,
    String,
    Table,
    Text,
    delete,
    func,
    insert,
    select,
    update,
)

from axiom.repo.tables import metadata

calculations = Table(
    "calculations",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("project_id", Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("title", Text, nullable=False),
    Column("discipline", String, nullable=False),
    Column("method", Text, nullable=False),
    Column("clause", Text, nullable=False),
    Column("clause_source", String, nullable=False),
    Column("status", String, nullable=False),
    Column("element_global_ids", JSON, nullable=False),
    Column("results_json", JSON, nullable=False),
    Column("created_by", Integer, ForeignKey("users.id"), index=True),
    Column("checked_by", Integer, ForeignKey("users.id"), index=True),
    Column("approved_by", Integer, ForeignKey("users.id"), index=True),
    Column("contributor_ids", JSON, nullable=False, server_default="[]"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("checked_at", DateTime(timezone=True)),
    Column("approved_at", DateTime(timezone=True)),
)

calculation_files = Table(
    "calculation_files",
    metadata,
    Column("id", Integer, primary_key=True),
    Column(
        "calculation_id",
        Integer,
        ForeignKey("calculations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("filename", Text, nullable=False),
    Column("sha256", String(64), nullable=False),
    Column("size_bytes", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)


def list_calculations(conn: Connection, project_id: int) -> list[Row]:
    c = calculations.c
    return list(conn.execute(select(calculations).where(c.project_id == project_id).order_by(c.id)))


def get(conn: Connection, project_id: int, calculation_id: int) -> Row | None:
    c = calculations.c
    return conn.execute(
        select(calculations).where(c.project_id == project_id, c.id == calculation_id)
    ).one_or_none()


def lock(conn: Connection, project_id: int, calculation_id: int) -> Row | None:
    # A write lock also serializes review and edits on SQLite, which ignores SELECT FOR UPDATE.
    c = calculations.c
    stmt = (
        update(calculations)
        .where(c.project_id == project_id, c.id == calculation_id)
        .values(updated_at=c.updated_at)
        .returning(calculations)
    )
    return conn.execute(stmt).one_or_none()


def create(conn: Connection, values: dict) -> Row:
    return conn.execute(insert(calculations).returning(calculations), values).one()


def save(conn: Connection, row: Row, values: dict) -> Row:
    stmt = update(calculations).where(calculations.c.id == row.id).values(**values).returning(calculations)
    return conn.execute(stmt).one()


def remove(conn: Connection, project_id: int, calculation_id: int) -> bool:
    c = calculations.c
    stmt = delete(calculations).where(c.project_id == project_id, c.id == calculation_id).returning(c.id)
    return conn.execute(stmt).scalar_one_or_none() is not None


def list_files(conn: Connection, project_id: int, calculation_id: int | None = None) -> list[Row]:
    f = calculation_files.c
    stmt = (
        select(calculation_files)
        .join(calculations)
        .where(calculations.c.project_id == project_id)
        .order_by(f.id)
    )
    if calculation_id is not None:
        stmt = stmt.where(f.calculation_id == calculation_id)
    return list(conn.execute(stmt))


def add_file(conn: Connection, values: dict) -> Row:
    return conn.execute(insert(calculation_files).returning(calculation_files), values).one()


def file_hashes_in_use(conn: Connection, hashes: set[str]) -> set[str]:
    if not hashes:
        return set()
    f = calculation_files.c
    return set(conn.execute(select(f.sha256).where(f.sha256.in_(hashes))).scalars())
