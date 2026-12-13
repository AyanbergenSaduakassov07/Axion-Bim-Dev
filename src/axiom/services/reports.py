"""Assemble the canonical audit report from stored results (no IFC processing). Raises LookupError."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import Connection, Engine

from axiom.findings import Finding
from axiom.i18n import Lang
from axiom.repo import audits as audit_repo
from axiom.repo import browse as repo
from axiom.repo import comparisons as cmp_repo
from axiom.repo import issues as issue_repo
from axiom.repo import projects as project_repo
from axiom.report import DETAIL_CAP, FORMAT_VERSION, OPEN, render  # noqa: F401  (report entry points re-exported)
from axiom.score.requirement_set import requirement_set
from axiom.services import gate, precheck, provenance
from axiom.services.issues import EDITABLE

REVISION_META = ("project_name", "authoring_app")


def build(
    engine: Engine,
    audit_run_id: int,
    comparison_id: int | None = None,
    *,
    detail_cap: int | None = None,
    precheck_lang: Lang | None = None,
) -> dict:
    """Audit report with optional per-rule finding detail cap and the comparison headed by this audit."""
    with engine.connect() as conn:
        audit = repo.get_audit(conn, audit_run_id)
        if audit is None:
            raise LookupError(f"audit {audit_run_id} not found")
        summary = audit_repo.load_audit_summary(conn, audit_run_id)
        cmp = (
            repo.get_comparison(conn, comparison_id)
            if comparison_id
            else repo.latest_comparison_for_audit(conn, audit_run_id)
        )
        if comparison_id and (cmp is None or cmp.head_audit_run_id != audit_run_id):
            raise LookupError(f"comparison {comparison_id} not found for audit {audit_run_id}")
        if detail_cap is None:
            items, omitted = audit_repo.load_findings(conn, audit_run_id), []
        else:
            items, omitted = audit_repo.load_capped_findings(conn, audit_run_id, detail_cap, OPEN)
        card = (
            precheck.localized(precheck.gosexpertiza_precheck(conn, audit_run_id), precheck_lang)
            if precheck_lang
            else None
        )
        return {
            "format": FORMAT_VERSION,
            "audit": {
                "id": audit.id,
                "status": audit.status,
                "concept": _is_concept(conn, audit.revision_id),
                "revision": _revision(conn, audit.revision_id),
            },
            "reproducibility": summary["reproducibility"],
            "mhi": summary["mhi"],
            "requirement_set": requirement_set(summary["reproducibility"]),
            "completeness": summary["completeness"],
            "evidence_manifest_sha256": (summary["evidence_manifest"] or {}).get("sha256"),
            "gate": gate.for_audit(conn, audit),
            **({"precheck": card.model_dump(mode="json")} if card is not None else {}),
            "counts": summary["counts"],
            "rules": summary["rules"],
            "ids_version_mismatch": summary.get("ids_version_mismatch"),
            "model_review": summary.get("model_review"),
            "findings": _findings(
                conn, audit.revision_id, provenance.finding_sources(conn, audit, summary), items
            ),
            "comparison": _comparison(conn, cmp) if cmp else None,
            **({"findings_omitted": omitted} if omitted else {}),
        }


def _findings(
    conn: Connection, revision_id: int, sources: dict[str, dict], items: tuple[Finding, ...]
) -> list[dict]:
    locators = repo.element_locators(conn, revision_id)  # for BCF viewpoints
    model_id = repo.get_revision(conn, revision_id).model_id
    triage = {
        i.identity_key: {k: getattr(i, k) for k in EDITABLE} for i in issue_repo.list_issues(conn, model_id)
    }
    history = issue_repo.history_by_key(conn, model_id)
    return [
        {
            **f.model_dump(),
            "source": sources.get(f.rule_id),
            "origin_m": locators.get(f.step_id, (None, None))[0],
            "authoring_tool_id": locators.get(f.step_id, (None, None))[1],
            "issue": triage.get(f.identity_key),
            "history": history.get(f.identity_key, []),
        }
        for f in items
    ]


def _is_concept(conn: Connection, revision_id: int) -> bool:
    return project_repo.is_concept_revision(conn, revision_id)


def _revision(conn: Connection, revision_id: int) -> dict:
    rev = repo.get_revision(conn, revision_id)
    meta = rev.metadata_json or {}
    return {
        "id": rev.id,
        "model_id": rev.model_id,
        "seq": rev.seq,
        "file_sha256": rev.file_sha256,
        "schema_name": rev.schema_name,
        **{k: meta.get(k) for k in REVISION_META},
    }


def _comparison(conn: Connection, cmp) -> dict:
    return {
        "id": cmp.id,
        "base": _revision(conn, cmp.base_revision_id),
        "head": _revision(conn, cmp.head_revision_id),
        "identity_unstable": cmp.identity_unstable,
        "summary": cmp.summary_json,
        "changes": [
            {
                "kind": r.kind,
                "global_id": r.global_id,
                "ifc_class": r.ifc_class,
                "path": r.path,
                "old": r.old_json,
                "new": r.new_json,
            }
            for r in repo.list_changes(conn, cmp.id)
        ],  # fmt: skip
        "events": [asdict(e) for e in cmp_repo.load_events(conn, cmp.id)],
    }
