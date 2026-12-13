"""Issue triage rows."""

from __future__ import annotations

from sqlalchemy import Connection, Row, func, select
from sqlalchemy.dialects.sqlite import insert

from axiom.repo.tables import (
    audit_runs,
    clash_results,
    elements,
    findings,
    issue_events,
    issues,
    revisions,
    spatial_nodes,
)

COLUMNS = (
    issues.c.identity_key,
    issues.c.state,
    issues.c.assignee,
    issues.c.due_date,
    issues.c.note,
    issues.c.updated_at,
)


def list_issues(conn: Connection, model_id: int) -> list[Row]:
    return list(conn.execute(select(*COLUMNS).where(issues.c.model_id == model_id).order_by(issues.c.id)))


def upsert(conn: Connection, model_id: int, keys: list[str], fields: dict) -> None:
    """Insert missing rows as `open`; on existing rows overwrite only `fields`."""
    rows = [{"model_id": model_id, "identity_key": k, "state": "open"} | fields for k in keys]
    stmt = insert(issues).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[issues.c.model_id, issues.c.identity_key],
        set_={**{k: stmt.excluded[k] for k in fields}, "updated_at": func.now()},
    )
    conn.execute(stmt)


def current(conn: Connection, model_id: int, keys: list[str]) -> dict[str, Row]:
    q = select(*COLUMNS).where(issues.c.model_id == model_id, issues.c.identity_key.in_(keys))
    return {r.identity_key: r for r in conn.execute(q)}


def insert_events(conn: Connection, rows: list[dict]) -> None:
    if rows:
        conn.execute(insert(issue_events), rows)


def history_by_key(conn: Connection, model_id: int) -> dict[str, list[dict]]:
    """All change events of a model, oldest first, grouped per finding (for reports)."""
    e = issue_events.c
    q = select(e.identity_key, e.field, e.old, e.new, e.author, e.at).where(e.model_id == model_id)
    out: dict[str, list[dict]] = {}
    for r in conn.execute(q.order_by(e.id)):
        out.setdefault(r.identity_key, []).append(
            {k: v for k, v in r._asdict().items() if k != "identity_key"}
        )
    return out


def history(conn: Connection, model_id: int, identity_key: str) -> list[Row]:
    e = issue_events.c
    q = select(e.field, e.old, e.new, e.author, e.at).where(
        e.model_id == model_id, e.identity_key == identity_key
    )
    return list(conn.execute(q.order_by(e.id)))


def finding_keys(conn: Connection, model_id: int) -> list[str]:
    """Identity keys of every finding ever recorded on the model (BCF topic GUIDs derive from them)."""
    q = (
        select(findings.c.identity_key)
        .join(audit_runs, audit_runs.c.id == findings.c.audit_run_id)
        .join(revisions, revisions.c.id == audit_runs.c.revision_id)
        .where(revisions.c.model_id == model_id)
        .distinct()
    )
    return list(conn.scalars(q))


def clash_pairs(conn: Connection, model_id: int) -> list[Row]:
    """Clash keys and element pairs whose A side is on this model (where clash issues live)."""
    r = clash_results.c
    q = (
        select(r.clash_key, r.a_global_id, r.b_global_id)
        .join(revisions, revisions.c.id == r.a_revision_id)
        .where(revisions.c.model_id == model_id)
        .distinct()
    )
    return list(conn.execute(q))


def known_global_ids(conn: Connection, model_id: int, ids: list[str]) -> set[str]:
    found: set[str] = set()
    for i in range(0, len(ids), 500):
        for table in (elements, spatial_nodes):  # spatial: project, site, building, storey findings
            q = (
                select(table.c.global_id)
                .join(revisions, revisions.c.id == table.c.revision_id)
                .where(revisions.c.model_id == model_id, table.c.global_id.in_(ids[i : i + 500]))
            )
            found.update(conn.scalars(q))
    return found


def events_of(conn: Connection, model_id: int, key: str, fields: tuple[str, ...]) -> list[Row]:
    e = issue_events.c
    q = select(e.field, e.new, e.author).where(
        e.model_id == model_id, e.identity_key == key, e.field.in_(fields)
    )
    return list(conn.execute(q))


def event_count(conn: Connection, model_id: int, key: str) -> int:
    e = issue_events.c
    return conn.scalar(select(func.count()).where(e.model_id == model_id, e.identity_key == key)) or 0
