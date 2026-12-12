"""Audit run + finding rows."""

from __future__ import annotations

from sqlalchemy import Connection, Row, Select, String, and_, case, cast, func, insert, literal, select

from axiom.findings import Finding, Severity
from axiom.repo.tables import audit_runs, findings, issues, revisions
from axiom.score.gate import ALWAYS_BLOCKING_SCHEMA, WHERE_RULE_LAYER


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
) -> tuple[Finding, ...]:
    q = (
        select(findings)
        .where(*_where(audit_run_id, filters, global_id, exclude_pass=exclude_pass))
        .order_by(findings.c.id)
    )
    if limit is not None:
        q = q.limit(limit).offset(offset)
    return _read_findings(conn, q)


def _read_findings(conn: Connection, q: Select) -> tuple[Finding, ...]:
    return tuple(
        Finding(evidence=r["evidence_json"], **{k: r[k] for k in Finding.model_fields if k != "evidence"})
        for r in conn.execute(q).mappings()
    )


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
    model_id: int,
    filters: dict[str, str],
    global_id: str | None,
    *,
    block_severity: str,
    waived_state: str,
    advisory_rules: set[str],
    advisory_prefix: str,
    schema_blocks: bool,
) -> list[dict]:
    f = findings.c
    rank = {severity.value: i for i, severity in enumerate(Severity)}
    severity_rank = case(rank, value=f.severity, else_=len(rank))
    element = func.coalesce(f.global_id, literal("#") + cast(f.step_id, String))
    waived = (
        select(issues.c.id)
        .where(
            issues.c.model_id == model_id,
            issues.c.identity_key == f.identity_key,
            issues.c.state == waived_state,
        )
        .exists()
    )
    # Match the gate's report-only exception for non-identity-breaking EXPRESS violations.
    report_only = and_(
        f.rule_id == "IFC-SCHEMA",
        func.coalesce(f.evidence_json["layer"].as_string(), "") == WHERE_RULE_LAYER,
        f.issue_key.not_in(ALWAYS_BLOCKING_SCHEMA),
    )
    blocking = and_(
        f.status == "fail",
        severity_rank <= rank[block_severity],
        ~waived,
        f.rule_id.not_in(advisory_rules),
        ~f.rule_id.startswith(advisory_prefix, autoescape=True),
        True if schema_blocks else ~report_only,
    )
    q = (
        select(
            f.rule_id,
            func.count().label("n"),
            func.count(element.distinct()).label("element_count"),
            func.min(severity_rank).label("severity_rank"),
            func.min(f.message).label("message"),
            func.max(case((blocking, 1), else_=0)).label("blocking"),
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
