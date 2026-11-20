"""Beam analysis runs (P19 R6)."""

from __future__ import annotations

from sqlalchemy import Connection, Row, insert, select

from axiom.repo.tables import analysis_runs


def insert_run(conn: Connection, values: dict) -> int:
    return conn.execute(insert(analysis_runs).values(**values)).inserted_primary_key[0]


def list_runs(conn: Connection, revision_id: int) -> list[Row]:
    query = select(analysis_runs).where(analysis_runs.c.revision_id == revision_id)
    return conn.execute(query.order_by(analysis_runs.c.id.desc())).all()


def get_run(conn: Connection, run_id: int) -> Row | None:
    return conn.execute(select(analysis_runs).where(analysis_runs.c.id == run_id)).first()
