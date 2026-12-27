"""Acceptance gate for an audit: stored findings + current issue triage + the project's policy (D-36).

Computed at read time, so a waiver or a policy change shows at once and no IFC is touched.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from typing import Literal

from sqlalchemy import Connection, Engine, Row

from axiom.findings import Finding
from axiom.repo import audits as audit_repo
from axiom.repo import browse as repo
from axiom.repo import issues as issue_repo
from axiom.repo import projects as project_repo
from axiom.report.sources import norm_coverage
from axiom.rules.kz_fire import FIRE_RULE_IDS
from axiom.rules.kz_mgn import MGN_RULE_IDS
from axiom.rules.kz_norms import NORM_RULE_IDS
from axiom.rules.kz_norms.needs_input import NEEDS_INPUT_PREFIX
from axiom.rules.kz_norms.reference import REFERENCE_PREFIX
from axiom.rules.passport import REVIEW_PREFIXES
from axiom.rules.property_consistency import PROPERTY_CONSISTENCY_PREFIX
from axiom.score.gate import (
    GatePolicy,
    advisory_keys,
    blocking_keys,
    decide,
    ids_evaluated,
    schema_blocks,
    schema_report_only_keys,
)

WAIVED_STATE = "accepted"  # issue state meaning "the reviewer takes this finding as it is"
# Upload names; "working"/"as_built" are the gate-policy names for the same stages (pilot P7).
DeliveryStage = Literal["concept", "design", "construction", "handover", "working", "as_built", "unknown"]
_STORED_STAGES = {"construction": "working", "handover": "as_built", "unknown": None}
ADVISORY_RULE_IDS = MGN_RULE_IDS | FIRE_RULE_IDS | NORM_RULE_IDS
ADVISORY_RULE_PREFIXES = (
    PROPERTY_CONSISTENCY_PREFIX,
    *REVIEW_PREFIXES,
    REFERENCE_PREFIX,
    NEEDS_INPUT_PREFIX,
)


def _policy(project) -> GatePolicy:
    return GatePolicy(project.gate_min_score, project.gate_block_severity, project.gate_require_ids)


def _effective(conn: Connection, project, stage: str | None) -> GatePolicy:
    """The stage's own policy when one is stored, else the project default (D-45)."""
    return _policy((stage and project_repo.stage_policy(conn, project.id, stage)) or project)


def finding_policy(conn: Connection, revision: Row, stage: str | None) -> tuple[GatePolicy, set[str]]:
    model = repo.get_model(conn, revision.model_id)
    policy = _effective(conn, repo.get_project(conn, model.project_id), stage)
    waived = {i.identity_key for i in issue_repo.list_issues(conn, model.id) if i.state == WAIVED_STATE}
    return policy, waived


def delivery_findings(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    """Exclude informational checks from the delivery decision and its comment count."""
    return tuple(
        f
        for f in findings
        if not f.rule_id.startswith(ADVISORY_RULE_PREFIXES) and f.rule_id not in ADVISORY_RULE_IDS
    )


def _rule_kinds(summary: dict) -> dict[str, str]:
    """Rule id -> provenance kind, from the rules frozen in the audit summary."""
    return {r["id"]: (r.get("source") or {}).get("kind") for r in summary.get("rules") or []}


def _missing_hints(completeness: dict | None, stored) -> list[dict]:
    """Per unresolved required rule: the outcome and how much is affected, read from the stored results.
    Explanation only; `decide` never sees it."""
    hints = []
    for r in (completeness or {}).get("reasons", []):
        rows = [f for f in stored if f.rule_id == r["rule_id"] and f.status == r["code"]]
        hint = {
            "rule_id": r["rule_id"],
            "outcome": r["code"],
            "elements": len(
                {
                    g
                    for f in rows
                    for g in ([f.global_id] if f.global_id else f.evidence.get("element_ids", []))
                }
            ),
        }
        truncated = next((f.evidence for f in rows if "assertions_total" in f.evidence), None)
        if truncated:
            hint["truncated_at"] = truncated["assertions_retained"]
        hints.append(hint)
    return hints


def blocking_rule_ids(conn: Connection, audit) -> set[str]:
    """Rules with a finding that blocks this audit's gate decision (same predicate as `for_audit`)."""
    rev = repo.get_revision(conn, audit.revision_id)
    stored = delivery_findings(audit_repo.load_findings(conn, audit.id))
    summary = audit_repo.load_audit_summary(conn, audit.id)
    keys = blocking_finding_keys(conn, rev, stored, summary)
    return {f.rule_id for f in stored if f.identity_key in keys}


def blocking_finding_keys(
    conn: Connection, rev: Row, stored: tuple[Finding, ...], summary: dict
) -> tuple[str, ...]:
    """Gate blocking predicate for a subset of delivery findings."""
    policy, waived = finding_policy(conn, rev, rev.stage)
    advisory = advisory_keys(stored, _rule_kinds(summary))
    excluded = waived | schema_report_only_keys(stored, rev.stage) | advisory
    triples = ((f.severity, f.status, f.identity_key) for f in stored)
    return blocking_keys(triples, policy=policy, excluded=excluded)


def for_audit(conn: Connection, audit, summary: dict | None = None) -> dict:
    rev = repo.get_revision(conn, audit.revision_id)
    policy, waived = finding_policy(conn, rev, rev.stage)
    stored = delivery_findings(audit_repo.load_findings(conn, audit.id))
    findings = [(f.severity, f.status, f.identity_key) for f in stored]
    summary = summary or audit_repo.load_audit_summary(conn, audit.id)
    has_ids = audit.ids_hash is not None or bool(summary.get("reproducibility", {}).get("packs"))
    ids_checked = has_ids and ids_evaluated(
        summary["counts"], summary.get("rules", ()), summary.get("ids_version_mismatch")
    )
    mhi = summary["mhi"]
    result = decide(
        mhi["score"],
        findings,
        waived=waived,
        ids_checked=ids_checked,
        coverage=mhi["coverage"],
        policy=policy,
        completeness=summary["completeness"],
        report_only=schema_report_only_keys(stored, rev.stage),
        advisory=advisory_keys(stored, _rule_kinds(summary)),
    )
    hints = _missing_hints(summary["completeness"], stored)
    reasons = [
        {**r, "missing": hints} if r["code"] == "required_checks_incomplete" else r for r in result["reasons"]
    ]
    return {
        **result,
        "reasons": reasons,
        "policy": asdict(policy),
        "stage": rev.stage,
        "schema_blocks": schema_blocks(rev.stage),
    }


def audit_gate(engine: Engine, audit_run_id: int) -> dict:
    with engine.connect() as conn:
        audit = repo.get_audit(conn, audit_run_id)
        if audit is None:
            raise LookupError(f"audit {audit_run_id} not found")
        summary = audit_repo.load_audit_summary(conn, audit_run_id)
        result = for_audit(conn, audit, summary)
    result["coverage"] = norm_coverage(summary.get("counts") or {}, summary.get("rules") or [])
    if result["stage"] is None:
        result["reasons"].append({"code": "stage_unset"})
    return result


def get_policy(engine: Engine, project_id: int, stage: str | None = None) -> dict:
    with engine.connect() as conn:
        project = repo.get_project(conn, project_id)
        if project is None:
            raise LookupError(f"project {project_id} not found")
        return asdict(_effective(conn, project, stage))


def set_policy(engine: Engine, project_id: int, policy: GatePolicy, stage: str | None = None) -> dict:
    values = {f"gate_{k}": v for k, v in asdict(policy).items()}
    with engine.begin() as conn:
        if repo.get_project(conn, project_id) is None:
            raise LookupError(f"project {project_id} not found")
        if stage:
            project_repo.set_stage_policy(conn, project_id, stage, values)
        else:
            project_repo.set_gate_policy(conn, project_id, values)
    return asdict(policy)


def stored_stage(stage: DeliveryStage) -> str | None:
    return _STORED_STAGES.get(stage, stage)


def set_delivery_stage(
    engine: Engine,
    revision_id: int,
    stage: DeliveryStage,
    *,
    suitability: str | None = None,
    revision_code: str | None = None,
) -> None:
    set_stage(
        engine, revision_id, stored_stage(stage),
        suitability=suitability, revision_code=revision_code,
    )  # fmt: skip


def set_stage(
    engine: Engine,
    revision_id: int,
    stage: str | None,
    *,
    suitability: str | None = None,
    revision_code: str | None = None,
) -> dict:
    with engine.begin() as conn:
        if repo.get_revision(conn, revision_id) is None:
            raise LookupError(f"revision {revision_id} not found")
        project_repo.set_revision_stage(
            conn, revision_id, stage, suitability=suitability, revision_code=revision_code
        )
        return repo.get_revision(conn, revision_id)._asdict()
