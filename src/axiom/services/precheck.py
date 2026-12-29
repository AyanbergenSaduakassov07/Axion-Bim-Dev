"""Read-only pre-submission evidence for СП РК 1.02-117."""

from collections import Counter
from collections.abc import Iterable
from datetime import date
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel, PrivateAttr
from sqlalchemy import Connection, Engine, Row

from axiom.coordination import model_sections
from axiom.i18n import Lang, tr
from axiom.repo import audits, browse, issues
from axiom.repo import clash as clash_repo
from axiom.score.gate import OPEN_STATUSES, VERDICTS, ids_evaluated
from axiom.services import gate
from axiom.services.clash import DEFAULT_IGNORE_RULES, DEFAULT_TOLERANCE_M, issue_key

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
    "file": "IFC file reads without schema errors",
    "itz": "ITZ sections and IDS requirements present in model",
    "documentation": "Passport and ТЭП filled in the model (not compared with drawings)",
    "clashes": "No open hard clashes",
}
_CLAUSES = {
    "file": ["7.2.1", "8.1(1)"],
    "itz": ["7.2.2–7.2.4"],
    "documentation": ["8.1(4)"],
    "clashes": ["8.1(2)"],
}
_EVIDENCE = {
    "file": "Evaluated {checked} IFC schema, GlobalId uniqueness and bSI checks. {blocking} of {total} findings block delivery.",  # noqa: E501  (i18n key)
    "itz": "Missing {missing_sections} of {required_sections} required sections. {untagged_models} untagged models. {ids_issues} IDS issues across {ids_checked} evaluated checks.",  # noqa: E501  (i18n key)
    "documentation": "Evaluated {passport_checked} passport and {tep_checked} ТЭП checks. {issues} findings. No stored schedule or delivery-plan result. Not compared with drawings.",  # noqa: E501  (i18n key)
    "clashes": "{open_hard} of {hard_total} hard clashes open. Run on {date}.",
}  # fmt: skip
_SCHEMA = "the IFC schema"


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
    _incomplete: tuple[str, ...] = PrivateAttr(default=())
    _reasons: tuple[str, ...] = PrivateAttr(default=())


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
    incomplete: tuple[str, ...] = (),
    reasons: tuple[str, ...] = (),
) -> PreCheckLine:
    line = PreCheckLine(
        key=key,
        label=_LABELS[key],
        status=status,
        counts=counts,
        clauses=_CLAUSES[key],
        evidence=_evidence(key, counts, run_date, "en", incomplete, reasons=reasons),
        href=href,
        sections_href=sections_href,
        run_date=run_date,
    )
    line._incomplete = incomplete
    line._reasons = reasons
    return line


def _evidence(
    key: LineKey,
    counts: dict[str, int],
    run_date: date | None,
    lang: Lang,
    incomplete: tuple[str, ...],
    *,
    reasons: tuple[str, ...] = (),
) -> str:
    if key == "clashes" and run_date is None:
        evidence = tr(lang, "No hard-clash run for this revision.")
        return f"{evidence} {tr(lang, 'Clash resolution was not assessed.')}"
    evidence = tr(lang, _EVIDENCE[key], **counts, date=run_date or "—")
    if not incomplete:
        return evidence
    if incomplete == (_SCHEMA,):
        return f"{evidence} {tr(lang, 'IFC schema check did not run.')}"
    if reasons:
        evidence = f"{evidence} {' '.join(tr(lang, r) for r in reasons)}"
    checks = ", ".join(tr(lang, check) for check in incomplete)
    return f"{evidence} {tr(lang, 'Checks did not complete for {checks}.', checks=checks)}"


def localized(result: PreCheck, lang: Lang) -> PreCheck:
    if lang == "en":
        return result
    return PreCheck(
        lines=tuple(
            line.model_copy(
                update={
                    "label": tr(lang, line.label),
                    "evidence": _evidence(
                        line.key, line.counts, line.run_date, lang, line._incomplete, reasons=line._reasons
                    ),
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
    unique_ids = counts.get("GEO-002", {})
    results = Counter(schema) + bsi + Counter(unique_ids)
    conformance = summary["conformance"]
    schema_completed = conformance is None or conformance["status"] == "completed"
    schema_check = "IFC schema validation" if not schema_completed or schema.get("error") else _SCHEMA
    incomplete = tuple(
        check
        for check, complete in (
            (schema_check, _complete(schema) and schema_completed),
            ("bSI rules", _complete(bsi)),
            ("GlobalId uniqueness", _complete(unique_ids)),
        )
        if not complete
    )
    rules = tuple(r for r in counts if r in _FILE_RULES or r.startswith(_BSI))
    stored = audits.load_findings(conn, audit.id, rule_ids=rules)
    blocking = gate.blocking_finding_keys(conn, rev, stored, summary)
    return _line(
        "file",
        _status(not incomplete, _n(results, OPEN_STATUSES)),
        {"checked": _n(results, VERDICTS), "total": len(stored), "blocking": len(blocking)},
        _quality_href(audit, _BSI, exact=_FILE_RULES),
        incomplete=incomplete,
    )


def _itz(conn: Connection, audit: Row, project: Row, summary: dict) -> PreCheckLine:
    counts: RuleCounts = summary["counts"]
    actual = {m.name: m.section for m in browse.list_models(conn, project.id)}
    sections = model_sections(project.required_sections, actual)
    ids = _tally(counts, _IDS)
    missing = len(sections.get("missing_sections", []))
    untagged = len(sections.get("untagged_models", []))
    ids_issues = _n(ids, OPEN_STATUSES)
    incomplete = tuple(
        check
        for check, complete in (
            ("required section coverage", sections["status"] != "not_evaluated"),
            (
                "IDS conformance",
                _complete(ids)
                and ids_evaluated(counts, summary.get("rules", ()), summary.get("ids_version_mismatch")),
            ),
        )
        if not complete
    )
    return _line(
        "itz",
        _status(not incomplete, missing + untagged + ids_issues),
        {
            "required_sections": len(project.required_sections),
            "missing_sections": missing,
            "untagged_models": untagged,
            "ids_issues": ids_issues,
            "ids_checked": _n(ids, VERDICTS),
        },
        _quality_href(audit, _IDS),
        sections_href=f"/projects/{project.id}#model-sections",
        incomplete=incomplete,
    )


def _documentation(audit: Row, counts: RuleCounts) -> PreCheckLine:
    passport, tep = _tally(counts, _PASSPORT), _tally(counts, _TEP)
    findings = _n(passport + tep, OPEN_STATUSES)
    incomplete = tuple(
        check for check, results in (("the passport", passport), ("ТЭП", tep)) if not _complete(results)
    )
    # Delivery-plan and schedule POSTs return transient results. There is no stored result to read.
    return _line(
        "documentation",
        _status(not incomplete, findings),
        {"passport_checked": _n(passport, VERDICTS), "tep_checked": _n(tep, VERDICTS), "issues": findings},
        _quality_href(audit, _PASSPORT, _TEP),
        incomplete=incomplete,
    )


def _filtered(run: Row) -> bool:
    """True when the run could miss a hard clash that the default settings would report."""
    return bool(
        run.a_classes
        or run.b_classes
        or run.tolerance_m > DEFAULT_TOLERANCE_M
        or any(rule not in DEFAULT_IGNORE_RULES for rule in run.ignore_rules)
        or any(
            pair["tolerance_m"] > DEFAULT_TOLERANCE_M or pair.get("insulation") is False
            for pair in run.pair_settings or []
        )
    )


def _all_partners_run(conn: Connection, run: Row, model_id: int, project_id: int) -> bool:
    partners = {m for pair in run.model_pairs if model_id in pair for m in pair}
    revisions = set(run.revision_ids)
    return all(
        row.model_id in partners and row.revision_id in revisions
        for row in browse.latest_delivery_metadata(conn, project_id)
        if row.model_id != model_id
    )


def _clash_reasons(conn: Connection, run: Row, rev: Row, project_id: int, evaluated: bool) -> tuple[str, ...]:
    if not evaluated:
        return ()
    reasons = []
    if run.skipped_count:
        reasons.append("Some elements were skipped by the run.")
    if run.reason:
        reasons.append("The run stopped before checking every element.")
    if _filtered(run):
        reasons.append("The run used filters or a looser tolerance than the default.")
    if not _all_partners_run(conn, run, rev.model_id, project_id):
        reasons.append("Not all partner models in this project were included in the run.")
    return tuple(reasons)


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
    reasons = _clash_reasons(conn, run, rev, project_id, evaluated)
    complete = evaluated and not reasons
    return _line(
        "clashes",
        _status(complete, open_hard),
        {"hard_total": len(rows), "open_hard": open_hard},
        f"{href}?clashRun={run.id}#clashes",
        run_date=run.created_at.date(),
        incomplete=() if complete else ("hard clashes",),
        reasons=() if complete else reasons,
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
            _itz(conn, audit, project, summary),
            _documentation(audit, summary["counts"]),
            _clashes(conn, rev, project.id),
        )
    )


def for_api(engine: Engine, audit_id: int, lang: Lang) -> PreCheck:
    with engine.connect() as conn:
        result = gosexpertiza_precheck(conn, audit_id)
    return localized(result, lang)
