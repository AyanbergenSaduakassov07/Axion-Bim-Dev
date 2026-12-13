"""Audit run + finding rows."""

from __future__ import annotations

from sqlalchemy import Connection, Row, Select, String, case, cast, func, insert, literal, select

from axiom.findings import Finding, Severity
from axiom.repo.browse import join_label_element, spatial_name
from axiom.repo.tables import audit_runs, findings, revisions


class LocatedFinding(Finding):
    storey_name: str | None = None


def model_id_for_revision(conn: Connection, revision_id: int) -> int:
    return conn.execute(select(revisions.c.model_id).where(revisions.c.id == revision_id)).scalar_one()


def insert_audit_run(conn: Connection, revision_id: int, row: dict, items: tuple[Finding, ...]) -> Row:
    run = conn.execute(insert(audit_runs).returning(audit_runs), {"revision_id": revision_id, **row}).one()
    if items:
        conn.execute(insert(findings), [_finding_row(run.id, f) for f in items])
    return run


def _finding_row(run_id: int, f: Finding) -> dict:
    data = f.model_dump()
    return {"audit_run_id": run_id, "evidence_json": data.pop("evidence"), **data}


def _where(
    audit_run_id: int, filters: dict[str, str] | None, global_id: str | None, *, exclude_pass: bool = False
) -> list:
    """Column filters are equality on stored values; keys are `findings` column names."""
    conds = [findings.c.audit_run_id == audit_run_id]
    conds += [findings.c[k] == v for k, v in (filters or {}).items()]
    if global_id:
        conds.append(findings.c.global_id == global_id)
    if exclude_pass:
        conds.append(findings.c.status != "pass")
    return conds


def load_findings(
    conn: Connection,
    audit_run_id: int,
    filters: dict[str, str] | None = None,
    *,
    global_id: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    exclude_pass: bool = False,
    rule_ids: tuple[str, ...] | None = None,
) -> tuple[Finding, ...]:
    q = select(findings).where(*_where(audit_run_id, filters, global_id, exclude_pass=exclude_pass))
    if rule_ids is not None:
        q = q.where(findings.c.rule_id.in_(rule_ids))
    return _read_findings(conn, _page_findings(q, limit, offset))


def load_located_findings(
    conn: Connection,
    audit_run_id: int,
    revision_id: int,
    filters: dict[str, str],
    *,
    global_id: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[LocatedFinding, ...]:
    f = findings.c
    q, e = join_label_element(select(findings), findings, revision_id, f.global_id, step_id=f.step_id)
    q = q.add_columns(
        e.name.label("stored_name"), spatial_name(e.revision_id, e.storey_global_id).label("storey_name")
    )
    q = _page_findings(q.where(*_where(audit_run_id, filters, global_id)), limit, offset)
    return tuple(
        LocatedFinding(
            **(
                _finding_data(r)
                | {
                    "element_name": r["stored_name"] if r["stored_name"] is not None else r["element_name"],
                    "storey_name": r["storey_name"],
                }
            )
        )
        for r in conn.execute(q).mappings()
    )


def _page_findings(q: Select, limit: int | None, offset: int) -> Select:
    ordered = q.order_by(findings.c.id)
    return ordered.limit(limit).offset(offset) if limit is not None else ordered


def _finding_data(row) -> dict:
    return {k: row["evidence_json" if k == "evidence" else k] for k in Finding.model_fields}


def _read_findings(conn: Connection, q: Select) -> tuple[Finding, ...]:
    return tuple(Finding(**_finding_data(r)) for r in conn.execute(q).mappings())


def count_findings(
    conn: Connection,
    audit_run_id: int,
    filters: dict[str, str] | None = None,
    global_id: str | None = None,
    *,
    exclude_pass: bool = False,
) -> int:
    q = (
        select(func.count())
        .select_from(findings)
        .where(*_where(audit_run_id, filters, global_id, exclude_pass=exclude_pass))
    )
    return conn.execute(q).scalar_one()


def load_capped_findings(
    conn: Connection, audit_run_id: int, cap: int, open_statuses: tuple[str, ...]
) -> tuple[tuple[Finding, ...], list[dict]]:
    ranked = (
        select(
            findings.c.id,
            findings.c.rule_id,
            func.row_number()
            .over(
                partition_by=findings.c.rule_id,
                order_by=(findings.c.status.not_in(open_statuses), findings.c.id),
            )
            .label("rank"),
        )
        .where(findings.c.audit_run_id == audit_run_id)
        .subquery()
    )
    kept = (
        select(findings)
        .join(ranked, ranked.c.id == findings.c.id)
        .where(ranked.c.rank <= cap)
        .order_by(findings.c.id)
    )
    # Match the report's order of first omitted occurrence, even when open rows were kept first.
    omitted = (
        select(ranked.c.rule_id, func.count().label("n"))
        .where(ranked.c.rank > cap)
        .group_by(ranked.c.rule_id)
        .order_by(func.min(ranked.c.id))
    )
    return _read_findings(conn, kept), [r._asdict() for r in conn.execute(omitted)]


def finding_groups(
    conn: Connection, audit_run_id: int, filters: dict[str, str] | None = None, global_id: str | None = None
) -> list[dict]:
    """One row per (rule, severity, status, category) with its count and one sample message."""
    cols = (findings.c.rule_id, findings.c.severity, findings.c.status, findings.c.category)
    q = (
        select(*cols, func.count().label("n"), func.min(findings.c.message).label("message"))
        .where(*_where(audit_run_id, filters, global_id))
        .group_by(*cols)
    )
    return [r._asdict() for r in conn.execute(q)]


def finding_rule_groups(
    conn: Connection,
    audit_run_id: int,
    filters: dict[str, str],
    global_id: str | None,
) -> list[dict]:
    f = findings.c
    rank = {severity.value: i for i, severity in enumerate(Severity)}
    severity_rank = case(rank, value=f.severity, else_=len(rank))
    element = func.coalesce(f.global_id, literal("#") + cast(f.step_id, String))
    q = (
        select(
            f.rule_id,
            func.count().label("n"),
            func.count(element.distinct()).label("element_count"),
            func.min(severity_rank).label("severity_rank"),
            func.min(f.message).label("message"),
        )
        .where(*_where(audit_run_id, filters, global_id))
        .group_by(f.rule_id)
    )
    return [row._asdict() for row in conn.execute(q)]


def load_audit_summary(conn: Connection, audit_run_id: int) -> dict:
    row = conn.execute(
        select(audit_runs.c.summary_json, audit_runs.c.scoring_config_json).where(
            audit_runs.c.id == audit_run_id
        )
    ).one()
    return {
        "evidence_manifest": None,
        "conformance": None,
        "completeness": None,
        **row.summary_json,
        "scoring_config": row.scoring_config_json,
    }


def finding_keys(conn: Connection, audit_run_id: int) -> list[tuple[str, str]]:
    """(identity_key, rule_id) of every finding in a run, without loading evidence."""
    q = select(findings.c.identity_key, findings.c.rule_id).where(findings.c.audit_run_id == audit_run_id)
    return [(r.identity_key, r.rule_id) for r in conn.execute(q)]
