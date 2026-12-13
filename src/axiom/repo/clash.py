"""Clash runs and their results (P18 R4)."""

from __future__ import annotations

from sqlalchemy import Connection, Row, case, func, insert, select, true
from sqlalchemy.dialects.sqlite import insert as upsert

from axiom.repo.browse import join_label_element, spatial_name
from axiom.repo.tables import clash_results, clash_runs, clash_statuses, models, revisions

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


def hard_results_for_revision(conn: Connection, run_id: int, revision_id: int) -> list[Row]:
    r = clash_results.c
    q = (
        select(r.clash_key, revisions.c.model_id)
        .join(revisions, revisions.c.id == r.a_revision_id)
        .where(
            r.run_id == run_id,
            r.kind == "hard",
            (r.a_revision_id == revision_id) | (r.b_revision_id == revision_id),
        )
    )
    return conn.execute(q).all()


def model_ids_with_revisions(conn: Connection, project_id: int) -> list[int]:
    query = select(models.c.id).join(revisions).where(models.c.project_id == project_id).distinct()
    return list(conn.scalars(query))


def previous_run_id(conn: Connection, run: dict) -> int | None:
    runs = clash_runs.c
    return conn.scalar(
        select(func.max(runs.id)).where(
            runs.project_id == run["project_id"],
            runs.mode == run["mode"],
            runs.status == "done",
            runs.id < run["id"],
        )
    )


def _result_status(run: dict, previous_id: int | None):
    statuses = clash_statuses.c
    approved = (
        select(statuses.clash_key)
        .where(statuses.project_id == run["project_id"], statuses.clash_key == clash_results.c.clash_key)
        .exists()
    )
    previous = clash_results.alias("previous")
    active = (
        select(previous.c.id)
        .where(previous.c.run_id == previous_id, previous.c.clash_key == clash_results.c.clash_key)
        .exists()
        if previous_id is not None
        else False
    )
    return case((approved, "approved"), (active, "active"), else_="new")


def list_results(
    conn: Connection, run: dict, offset: int = 0, limit: int | None = None, status: str | None = None
) -> tuple[list[Row], int]:
    r = clash_results.c
    a_rev, b_rev = revisions.alias("a_rev"), revisions.alias("b_rev")
    a_model, b_model = models.alias("a_model"), models.alias("b_model")
    state = _result_status(run, previous_run_id(conn, run))
    filters = (clash_results.c.run_id == run["id"],)
    total = run["result_count"]
    if status is not None:
        filters += (state == status,)
        total = conn.execute(select(func.count()).where(*filters)).scalar_one()
    query = (
        select(
            clash_results,
            a_model.c.name.label("a_model"),
            a_model.c.id.label("a_model_id"),
            b_model.c.name.label("b_model"),
            state.label("status"),
        )
        .join(a_rev, a_rev.c.id == clash_results.c.a_revision_id)
        .join(a_model, a_model.c.id == a_rev.c.model_id)
        .join(b_rev, b_rev.c.id == clash_results.c.b_revision_id)
        .join(b_model, b_model.c.id == b_rev.c.model_id)
        .where(*filters)
        .order_by(clash_results.c.depth_m.desc(), clash_results.c.id)
        .offset(offset)
        .limit(limit)
    )
    query, a_element = join_label_element(query, clash_results, r.a_revision_id, r.a_global_id)
    query, b_element = join_label_element(query, clash_results, r.b_revision_id, r.b_global_id)
    query = query.add_columns(
        func.coalesce(a_element.name, spatial_name(r.a_revision_id, r.a_global_id)).label("a_element_name"),
        func.coalesce(b_element.name, spatial_name(r.b_revision_id, r.b_global_id)).label("b_element_name"),
    )
    return conn.execute(query).all(), total


def list_groups(conn: Connection, run: dict, by: str, offset: int, limit: int) -> tuple[list[Row], int]:
    c = clash_results.c
    status = _result_status(run, previous_run_id(conn, run))
    source = clash_results
    in_run = c.run_id == run["id"]
    if by == "element":
        gids = (
            select(c.a_global_id.label("gid"))
            .where(in_run)
            .union_all(select(c.b_global_id).where(in_run, c.b_global_id != c.a_global_id))
            .subquery()
        )
        counts = select(gids.c.gid, func.count().label("n")).group_by(gids.c.gid).cte()
        a, b = counts.alias(), counts.alias()
        source = source.join(a, a.c.gid == c.a_global_id).join(b, b.c.gid == c.b_global_id)
        key = case(
            (a.c.n > b.c.n, c.a_global_id),
            (b.c.n > a.c.n, c.b_global_id),
            else_=func.min(c.a_global_id, c.b_global_id),
        )
    elif by == "storey":
        key = func.coalesce(func.nullif(c.a_storey, ""), func.nullif(c.b_storey, ""), "(no storey)")
    elif by == "system":
        key = func.coalesce(func.nullif(c.a_system, ""), func.nullif(c.b_system, ""), "(no system)")
    else:
        first = func.min(c.a_ifc_class, c.b_ifc_class)
        key = first.concat("|").concat(func.max(c.a_ifc_class, c.b_ifc_class))

    grouped = (
        select(
            key.label("key"),
            func.count().label("n"),
            func.max(c.depth_m).label("max_depth_m"),
            func.count().filter(status == "new").label("new_count"),
            func.count().filter(status == "active").label("active_count"),
            func.count().filter(status == "approved").label("approved_count"),
        )
        .select_from(source)
        .where(in_run)
        .group_by(key)
        .cte()
    )
    total = select(func.count().label("total")).select_from(grouped).subquery()
    page = select(grouped).order_by(grouped.c.n.desc(), grouped.c.key).offset(offset).limit(limit).subquery()
    # Keep the total even when the requested page is empty.
    query = select(total.c.total, page).select_from(total.outerjoin(page, true()))
    rows = conn.execute(query.order_by(page.c.n.desc(), page.c.key)).all()
    return [row for row in rows if row.key is not None], rows[0].total


def comparison_rows(conn: Connection, run_id: int) -> list[Row]:
    c = clash_results.c
    return conn.execute(
        select(c.clash_key, c.a_global_id, c.b_global_id, c.a_ifc_class, c.b_ifc_class)
        .where(c.run_id == run_id)
        .order_by(c.clash_key, c.id)
    ).all()


def set_status(
    conn: Connection, project_id: int, clash_key: str, status: str | None, user_id: int | None
) -> None:
    c = clash_statuses.c
    if status is None:
        conn.execute(clash_statuses.delete().where(c.project_id == project_id, c.clash_key == clash_key))
        return
    values = {"status": status, "updated_by": user_id, "updated_at": func.now()}
    stmt = upsert(clash_statuses).values(project_id=project_id, clash_key=clash_key, **values)
    conn.execute(stmt.on_conflict_do_update(index_elements=[c.project_id, c.clash_key], set_=values))
