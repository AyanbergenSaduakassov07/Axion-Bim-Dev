"""Assemble the expert-conclusion pre-check for one stored audit."""

from sqlalchemy import Engine

from axiom.conclusion import Conclusion, build_conclusion, run_header
from axiom.repo import audits, browse
from axiom.report.sources import advisory_kz, norm_coverage
from axiom.services import precheck


def for_audit(engine: Engine, audit_id: int) -> Conclusion:
    with engine.connect() as conn:
        lines = precheck.gosexpertiza_precheck(conn, audit_id)  # raises LookupError when absent
        audit = browse.get_audit(conn, audit_id)
        rev = browse.get_revision(conn, audit.revision_id)
        model = browse.get_model(conn, rev.model_id)
        project = browse.get_project(conn, model.project_id)
        tags = {m.section for m in browse.list_models(conn, project.id) if m.section}
        summary = audits.load_audit_summary(conn, audit_id)
        findings = audits.load_findings(conn, audit_id)
    review = summary.get("model_review") or {}
    repro = summary.get("reproducibility") or {}
    run = run_header(
        file_name=model.name,
        file_sha256=rev.file_sha256,
        ruleset_version=audit.ruleset_version,
        engine_version=audit.engine_version,
        audited_at=repro.get("created_at"),
    )
    result = build_conclusion(
        audit_id,
        passport=review.get("passport"),
        tep=review.get("tep", []),
        findings=findings,
        summary=summary,
        required_sections=list(project.required_sections),
        model_tags=tags,
        checks=list(precheck.localized(lines, "ru").lines),
        run=run,
    )
    result._advisory_kz = advisory_kz(norm_coverage(summary.get("counts") or {}, summary.get("rules") or []))
    return result
