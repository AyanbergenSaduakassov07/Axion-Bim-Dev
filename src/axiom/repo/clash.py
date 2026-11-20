"""Clash runs and their results (P18 R4)."""

from __future__ import annotations

from sqlalchemy import Connection, Row, func, insert, select

from axiom.repo.tables import clash_results, clash_runs, models, revisions

_RESULT_COUNT = (
    select(func.count())
    .where(clash_results.c.run_id == clash_runs.c.id)
    .scalar_subquery()
    .label("result_count")
)


def insert_run(conn: Connection, values: dict, results: list[dict]) -> int:
    run_id = conn.execute(insert(clash_runs).values(**values)).inserted_primary_key[0]
    if results:
        conn.execute(insert(clash_results), [{**r, "run_id": run_id} for r in results])
    return run_id


def list_runs(conn: Connection, project_id: int) -> list[Row]:
    query = select(clash_runs, _RESULT_COUNT).where(clash_runs.c.project_id == project_id)
    return conn.execute(query.order_by(clash_runs.c.id.desc())).all()


def get_run(conn: Connection, run_id: int) -> Row | None:
    return conn.execute(select(clash_runs, _RESULT_COUNT).where(clash_runs.c.id == run_id)).first()


def list_results(conn: Connection, run_id: int, offset: int, limit: int | None) -> list[Row]:
    a_rev, b_rev = revisions.alias("a_rev"), revisions.alias("b_rev")
    a_model, b_model = models.alias("a_model"), models.alias("b_model")
    query = (
        select(clash_results, a_model.c.name.label("a_model"), b_model.c.name.label("b_model"))
        .join(a_rev, a_rev.c.id == clash_results.c.a_revision_id)
        .join(a_model, a_model.c.id == a_rev.c.model_id)
        .join(b_rev, b_rev.c.id == clash_results.c.b_revision_id)
        .join(b_model, b_model.c.id == b_rev.c.model_id)
        .where(clash_results.c.run_id == run_id)
        .order_by(clash_results.c.depth_m.desc(), clash_results.c.id)
        .offset(offset)
        .limit(limit)
    )
    return conn.execute(query).all()


def count_results(conn: Connection, run_id: int) -> int:
    return conn.execute(select(func.count()).where(clash_results.c.run_id == run_id)).scalar_one()
