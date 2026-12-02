"""Audit run + finding rows."""

from __future__ import annotations

from sqlalchemy import Connection, Row, func, insert, select

from axiom.findings import Finding
from axiom.repo.tables import audit_runs, findings, revisions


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


def _where(audit_run_id: int, filters: dict[str, str] | None, global_id: str | None) -> list:
    """Column filters are equality on stored values; keys are `findings` column names."""
    conds = [findings.c.audit_run_id == audit_run_id]
    conds += [findings.c[k] == v for k, v in (filters or {}).items()]
    if global_id:
        conds.append(findings.c.global_id == global_id)
    return conds


def load_findings(
    conn: Connection,
    audit_run_id: int,
    filters: dict[str, str] | None = None,
    *,
    global_id: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[Finding, ...]:
    q = select(findings).where(*_where(audit_run_id, filters, global_id)).order_by(findings.c.id)
    if limit is not None:
        q = q.limit(limit).offset(offset)
    return tuple(
        Finding(evidence=r["evidence_json"], **{k: r[k] for k in Finding.model_fields if k != "evidence"})
        for r in conn.execute(q).mappings()
    )


def count_findings(
    conn: Connection, audit_run_id: int, filters: dict[str, str] | None = None, global_id: str | None = None
) -> int:
    q = select(func.count()).select_from(findings).where(*_where(audit_run_id, filters, global_id))
    return conn.execute(q).scalar_one()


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
