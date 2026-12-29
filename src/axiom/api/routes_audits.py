"""API routes for audits."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    authorize,
    require,
)
from axiom.api.route_dependencies import Db, PageLimit, PageOffset, _page
from axiom.api.schemas import (
    AuditSummaryOut,
    FindingGroupOut,
    FindingOut,
    FindingRuleGroupOut,
    GateOut,
)
from axiom.fix_guidance import for_finding
from axiom.i18n import Lang
from axiom.report import FORMATS, SUFFIX
from axiom.services import (
    browse,
    dashboard,
    gate,
    reports,
    submissions,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get(
    "/audits/{audit_id}",
    response_model=AuditSummaryOut,
    response_model_exclude_unset=True,
    dependencies=[require("read", ("audit", "audit_id"))],
)
def audit_summary(db: Db, audit_id: int) -> dict[str, Any]:
    return browse.audit_summary(db, audit_id)


@router.get(
    "/audits/{audit_id}/findings",
    response_model=list[FindingOut],
    dependencies=[require("read", ("audit", "audit_id"))],
    responses={200: {"headers": {"X-Total-Count": {"schema": {"type": "integer"}}}}},
)
def list_findings(
    db: Db,
    audit_id: int,
    response: Response,
    *,
    status: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    rule: str | None = None,
    global_id: str | None = None,
    identity_key: str | None = None,  # deep links (?finding=) fetch one finding by its stable key
    limit: Annotated[int | None, Query(ge=1, le=1000)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    lang: Lang = "en",
) -> list[FindingOut]:
    """Findings, optionally one page; `X-Total-Count` is the filtered total. No `limit`: all of them."""
    filters = {"status": status, "severity": severity, "category": category, "rule": rule}
    filters["identity_key"] = identity_key
    response.headers["X-Total-Count"] = str(browse.count_findings(db, audit_id, filters, global_id))
    sources = browse.finding_sources(db, audit_id)
    findings = browse.findings(db, audit_id, filters, lang, global_id=global_id, limit=limit, offset=offset)
    return [
        FindingOut(**row, source=sources.get(row["rule_id"]), fix_guidance=for_finding(row, lang))
        for row in (f.model_dump() for f in findings)
    ]


@router.get(
    "/audits/{audit_id}/findings/groups",
    response_model=list[FindingGroupOut],
    dependencies=[require("read", ("audit", "audit_id"))],
)
def list_finding_groups(
    db: Db,
    audit_id: int,
    *,
    status: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    rule: str | None = None,
    global_id: str | None = None,
    lang: Lang = "en",
    limit: PageLimit = None,
    offset: PageOffset = 0,
) -> list[dict]:
    filters = {"status": status, "severity": severity, "category": category, "rule": rule}
    return _page(browse.finding_groups(db, audit_id, filters, lang, global_id=global_id), limit, offset)


@router.get(
    "/audits/{audit_id}/findings/rules",
    response_model=list[FindingRuleGroupOut],
    dependencies=[require("read", ("audit", "audit_id"))],
)
def list_finding_rules(
    db: Db,
    audit_id: int,
    *,
    status: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    rule: str | None = None,
    global_id: str | None = None,
    lang: Lang = "en",
    limit: PageLimit = None,
    offset: PageOffset = 0,
) -> list[dict]:
    """One summary per matching rule, with distinct affected elements and delivery-blocking status."""
    values = {"status": status, "severity": severity, "category": category, "rule_id": rule}
    filters = {key: value for key, value in values.items() if value}
    return _page(dashboard.finding_rule_groups(db, audit_id, filters, global_id, lang), limit, offset)


@router.get(
    "/audits/{audit_id}/gate", response_model=GateOut, dependencies=[require("read", ("audit", "audit_id"))]
)
def audit_gate(db: Db, audit_id: int) -> dict:
    """Accept/reject decision for this delivery under the project's gate policy and current waivers."""
    return gate.audit_gate(db, audit_id)


@router.get("/audits/{audit_id}/health-index", dependencies=[require("read", ("audit", "audit_id"))])
def health_index(db: Db, audit_id: int) -> dict[str, Any]:
    return browse.health_index(db, audit_id)


ReportFormat = Literal["json", "csv", "xlsx", "html", "bcf", "bcf21", "bcf21-grouped"]


@router.post(
    "/audits/{audit_id}/reports",
    response_class=Response,
    responses={200: {"content": {t: {} for t in FORMATS.values()}}},
    dependencies=[require("read", ("audit", "audit_id"))],
)
def audit_report(
    request: Request,
    db: Db,
    audit_id: int,
    *,
    fmt: Annotated[ReportFormat, Query(alias="format")] = "json",
    comparison_id: int | None = None,
    lang: Lang = "en",
) -> Response:
    """Render the audit report (with the comparison headed by this audit, if any). HTML opens inline."""
    if comparison_id is not None:
        authorize(request, ("comparison", comparison_id))
    detail_cap = None if fmt in ("csv", "xlsx", "bcf21-grouped") else reports.DETAIL_CAP
    report = reports.build(
        db, audit_id, comparison_id, detail_cap=detail_cap, precheck_lang=lang if fmt == "html" else None
    )
    body = reports.render(report, fmt, lang)
    disposition = "inline" if fmt == "html" else "attachment"
    suffix = SUFFIX.get(fmt, f".{fmt}")
    return Response(
        body,
        media_type=FORMATS[fmt],
        headers={"Content-Disposition": f'{disposition}; filename="axiom-audit-{audit_id}{suffix}"'},
    )


@router.get(
    "/audits/{audit_id}/submission",
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}},
        404: {"description": "Audit not found"},
        409: {"description": "A recorded submission asset is unavailable"},
    },
    dependencies=[require("read", ("audit", "audit_id"))],
)
def audit_submission(request: Request, db: Db, audit_id: int, lang: Lang = "ru") -> Response:
    """Download the draft Kazakhstan expertise package for an audit.

    The format note defaults to Russian; `lang=en` or `kk` selects another language.
    """
    try:
        body = submissions.build(db, request.app.state.settings.files_dir, audit_id, lang)
    except submissions.SubmissionUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    return Response(
        body,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="axiom-audit-{audit_id}-submission.zip"',
            "Cache-Control": "no-store",
        },
    )
