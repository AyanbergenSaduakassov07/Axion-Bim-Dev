"""Read-only pre-submission evidence for СП РК 1.02-117."""

from collections import Counter
from collections.abc import Iterable
from datetime import date
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel
from sqlalchemy import Connection, Engine, Row

from axiom.coordination import model_sections
from axiom.i18n import Lang, tr
from axiom.repo import audits, browse, issues
from axiom.repo import clash as clash_repo
from axiom.score.gate import OPEN_STATUSES, VERDICTS
from axiom.services import gate
from axiom.services.clash import issue_key

LineKey = Literal["file", "itz", "documentation", "clashes"]
LineStatus = Literal["ok", "issues", "not_checked"]
RuleCounts = dict[str, dict[str, int]]

_FILE_RULES = ("IFC-SCHEMA", "GEO-002")
_BSI = "bSI-"
_IDS = "IDS:"
_PASSPORT = "AX-PASS-"
_TEP = "AX-TEP-"
_CLOSED = {"resolved", "closed"}
_UNCHECKED = {"not_evaluated", "insufficient_data", "error"}

_LABELS = {
    "file": "File opens without errors",
    "itz": "Model meets the ИТЗ by sections and content",
    "documentation": "Model matches the project documentation",
    "clashes": "Clashes resolved",
}
_CLAUSES = {
    "file": ["7.2.1", "8.1(1)"],
    "itz": ["7.2.2–7.2.4"],
    "documentation": ["8.1(4)"],
    "clashes": ["8.1(2)"],
}
_EVIDENCE = {
    "file": "Evaluated {checked} IFC schema, georeferencing and bSI checks. {blocking} of {total} findings block delivery.",  # noqa: E501  (i18n key)
    "itz": "Missing {missing_sections} of {required_sections} required sections. {untagged_models} untagged models. {ids_issues} IDS issues across {ids_checked} evaluated checks.",  # noqa: E501  (i18n key)
    "documentation": "Evaluated {passport_checked} passport and {tep_checked} ТЭП checks. {issues} findings. No stored schedule or delivery-plan result. Drawings deferred.",  # noqa: E501  (i18n key)
    "clashes": "{open_hard} of {hard_total} hard clashes open. Run on {date}.",
}  # fmt: skip


class PreCheckLine(BaseModel):
    key: LineKey
    label: str
    status: LineStatus
    counts: dict[str, int]
    clauses: list[str]
    evidence: str
    href: str
    sections_href: str | None = None
    run_date: date | None = None


class PreCheck(BaseModel):
    lines: tuple[PreCheckLine, PreCheckLine, PreCheckLine, PreCheckLine]


def _status(complete: bool, issues: int) -> LineStatus:
    if not complete:
        return "not_checked"
    return "issues" if issues else "ok"


def _line(
    key: LineKey,
    status: LineStatus,
    counts: dict[str, int],
    href: str,
    *,
    sections_href: str | None = None,
    run_date: date | None = None,
) -> PreCheckLine:
    return PreCheckLine(
        key=key,
        label=_LABELS[key],
        status=status,
        counts=counts,
        clauses=_CLAUSES[key],
        evidence=_evidence(key, counts, run_date, "en"),
        href=href,
        sections_href=sections_href,
        run_date=run_date,
    )


def _evidence(key: LineKey, counts: dict[str, int], run_date: date | None, lang: Lang) -> str:
    if key == "clashes" and run_date is None:
        return tr(lang, "No hard-clash run for this revision.")
    return tr(lang, _EVIDENCE[key], **counts, date=run_date or "—")


def localized(result: PreCheck, lang: Lang) -> PreCheck:
    if lang == "en":
        return result
    return PreCheck(
        lines=tuple(
            line.model_copy(
                update={
                    "label": tr(lang, line.label),
                    "evidence": _evidence(line.key, line.counts, line.run_date, lang),
                }
            )
            for line in result.lines
        )
    )


def _tally(counts: RuleCounts, *prefixes: str) -> Counter[str]:
    total: Counter[str] = Counter()
    for rule, outcomes in counts.items():
        if rule.startswith(prefixes):
            total.update(outcomes)
    return total


def _n(counts: dict[str, int], outcomes: Iterable[str]) -> int:
    return sum(counts.get(state, 0) for state in outcomes)


def _complete(counts: dict[str, int]) -> bool:
    return _n(counts, VERDICTS) > 0 and not _n(counts, _UNCHECKED)


def _quality_href(audit: Row, *prefixes: str, exact: tuple[str, ...] = ()) -> str:
    query = [("audit", audit.id), *(("rulePrefix", p) for p in prefixes), *(("rule", r) for r in exact)]
    return f"/revisions/{audit.revision_id}/quality?{urlencode(query)}#findings"


def _file(conn: Connection, audit: Row, rev: Row, summary: dict) -> PreCheckLine:
    counts = summary["counts"]
    schema = counts.get("IFC-SCHEMA", {})
    bsi = _tally(counts, _BSI)
    georef = counts.get("GEO-002", {})
    results = Counter(schema) + bsi + Counter(georef)
    conformance = summary["conformance"]
    complete = (
        _complete(schema) and _complete(bsi) and (conformance is None or conformance["status"] == "completed")
    )
    rules = tuple(r for r in counts if r in _FILE_RULES or r.startswith(_BSI))
    stored = audits.load_findings(conn, audit.id, rule_ids=rules)
    blocking = gate.blocking_finding_keys(conn, rev, stored, summary)
    return _line(
        "file",
        _status(complete, _n(results, OPEN_STATUSES)),
        {"checked": _n(results, VERDICTS), "total": len(stored), "blocking": len(blocking)},
        _quality_href(audit, _BSI, exact=_FILE_RULES),
    )


def _itz(conn: Connection, audit: Row, project: Row, counts: RuleCounts) -> PreCheckLine:
    actual = {m.name: m.section for m in browse.list_models(conn, project.id)}
    sections = model_sections(project.required_sections, actual)
    ids = _tally(counts, _IDS)
    missing = len(sections.get("missing_sections", []))
    untagged = len(sections.get("untagged_models", []))
    ids_issues = _n(ids, OPEN_STATUSES)
    return _line(
        "itz",
        _status(sections["status"] != "not_evaluated" and _complete(ids), missing + untagged + ids_issues),
        {
            "required_sections": len(project.required_sections),
            "missing_sections": missing,
            "untagged_models": untagged,
            "ids_issues": ids_issues,
            "ids_checked": _n(ids, VERDICTS),
        },
        _quality_href(audit, _IDS),
        sections_href=f"/projects/{project.id}#model-sections",
    )


def _documentation(audit: Row, counts: RuleCounts) -> PreCheckLine:
    passport, tep = _tally(counts, _PASSPORT), _tally(counts, _TEP)
    findings = _n(passport + tep, OPEN_STATUSES)
    # Delivery-plan and schedule POSTs return transient results. There is no stored result to read.
    return _line(
        "documentation",
        _status(_complete(passport) and _complete(tep), findings),
        {"passport_checked": _n(passport, VERDICTS), "tep_checked": _n(tep, VERDICTS), "issues": findings},
        _quality_href(audit, _PASSPORT, _TEP),
    )


def _clashes(conn: Connection, rev: Row, project_id: int) -> PreCheckLine:
    run = next(
        (r for r in clash_repo.list_runs(conn, project_id) if r.mode == "hard" and rev.id in r.revision_ids),
        None,
    )
    href = f"/projects/{project_id}"
    if run is None:
        return _line("clashes", "not_checked", {"hard_total": 0, "open_hard": 0}, f"{href}#clashes")
    evaluated = run.status == "done" and any(rev.model_id in pair for pair in run.model_pairs)
    rows = clash_repo.hard_results_for_revision(conn, run.id, rev.id) if evaluated else []
    closed = {
        (model_id, issue.identity_key)
        for model_id in {r.model_id for r in rows}
        for issue in issues.list_issues(conn, model_id)
        if issue.state in _CLOSED
    }
    open_hard = sum((row.model_id, issue_key(row.clash_key)) not in closed for row in rows)
    return _line(
        "clashes",
        _status(evaluated and not run.skipped_count and not run.reason, open_hard),
        {"hard_total": len(rows), "open_hard": open_hard},
        f"{href}?clashRun={run.id}#clashes",
        run_date=run.created_at.date(),
    )


def gosexpertiza_precheck(conn: Connection, audit_id: int) -> PreCheck:
    audit = browse.get_audit(conn, audit_id)
    if audit is None:
        raise LookupError(f"audit {audit_id} not found")
    rev = browse.get_revision(conn, audit.revision_id)
    model = browse.get_model(conn, rev.model_id)
    project = browse.get_project(conn, model.project_id)
    summary = audits.load_audit_summary(conn, audit_id)
    return PreCheck(
        lines=(
            _file(conn, audit, rev, summary),
            _itz(conn, audit, project, summary["counts"]),
            _documentation(audit, summary["counts"]),
            _clashes(conn, rev, project.id),
        )
    )


def for_api(engine: Engine, audit_id: int, lang: Lang) -> PreCheck:
    with engine.connect() as conn:
        result = gosexpertiza_precheck(conn, audit_id)
    return localized(result, lang)
