"""/api/v1 routes. Thin: parse, call a service, return. No DB or IFC access here."""

from __future__ import annotations

from asyncio import CancelledError, create_task
from contextlib import suppress
from datetime import UTC, datetime
from threading import Event
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from axiom import concept_intake
from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    CurrentUser,
    authorize,
    create_project_for_user,
    requester_id,
    require,
    visible_projects,
)
from axiom.api.schemas import (
    SECTION_CODES,
    Accepted,
    AuditOut,
    AuditSummaryOut,
    CertificateIn,
    CertificateOut,
    ChangeOut,
    CompareIn,
    ComparisonOut,
    ConceptAccepted,
    ConceptBriefDraftIn,
    ConceptBriefDraftOut,
    ConceptBriefIn,
    Coordination,
    CopilotAnswer,
    CopilotQuery,
    CopilotStatus,
    Dashboard,
    DefaultIn,
    ElementPage,
    FindingEventOut,
    FindingGroupOut,
    FindingOut,
    FindingRuleGroupOut,
    GateOut,
    GatePolicyIO,
    IdentityKey,
    IdentityMatchDecision,
    IdentityMatchOut,
    IdsDiff,
    IdsEntry,
    IdsOut,
    IssueEvent,
    IssueOut,
    IssuesUpdated,
    IssueUpdate,
    LoinOut,
    ModelIn,
    ModelOut,
    ModelSectionIn,
    NameIn,
    PackOut,
    ProjectRoleOut,
    QuantitiesOut,
    QueryRefusal,
    RequiredSectionsIn,
    RequiredSectionsOut,
    RevisionOut,
    RevisionSummary,
    SpatialTree,
    Stage,
    StageIn,
    StandardsIn,
    StandardsOut,
    UploadStage,
    VocabPack,
)
from axiom.concept import ConceptBriefV1
from axiom.copilot import cancel_event
from axiom.extract.snapshot import Element
from axiom.i18n import Lang
from axiom.jobs.cancellation import JobNotFound
from axiom.jobs.contracts import JobOut
from axiom.quantities import GROUPS, QuantityDelta, QuantityRow
from axiom.quantities.export import to_csv, to_xlsx
from axiom.query import QueryResult, ReadQuery
from axiom.report import FORMATS, SUFFIX, XLSX_MEDIA_TYPE
from axiom.score.gate import GatePolicy
from axiom.services import (
    browse,
    certificates,
    comparisons,
    concepts,
    coordination,
    copilot,
    dashboard,
    gate,
    ids_library,
    issues,
    jobs,
    projects,
    quantities,
    query,
    reports,
    standards,
    submissions,
    uploads,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
MAX_PAGE = 500
PageLimit = Annotated[int | None, Query(ge=1, le=MAX_PAGE)]
PageOffset = Annotated[int, Query(ge=0)]


def _page[T](rows: list[T], limit: int | None, offset: int) -> list[T]:
    end = None if limit is None else offset + limit
    return rows[offset:end]


def _engine(request: Request) -> Engine:
    return request.app.state.engine


Db = Annotated[Engine, Depends(_engine)]


@router.get("/projects", response_model=list[ProjectRoleOut], dependencies=[require("authenticated")])
def list_projects(
    request: Request, user: CurrentUser, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    return _page(visible_projects(request, user), limit, offset)


@router.post(
    "/projects", response_model=ProjectRoleOut, status_code=201, dependencies=[require("authenticated")]
)
def create_project(request: Request, body: NameIn, user: CurrentUser) -> dict:
    return create_project_for_user(request, body.name, user)


@router.delete(
    "/projects/{project_id}", status_code=204, dependencies=[require("admin", ("project", "project_id"))]
)
def delete_project(request: Request, db: Db, project_id: int) -> None:
    """Owner only. Removes every model, revision, audit and issue of the project, and its unshared files."""
    projects.delete_project(db, request.app.state.settings.files_dir, project_id)


@router.get(
    "/projects/{project_id}/required-sections",
    response_model=RequiredSectionsOut,
    dependencies=[require("read", ("project", "project_id"))],
)
def get_required_sections(db: Db, project_id: int) -> dict:
    return {
        "required_sections": projects.required_sections(db, project_id),
        "available_sections": SECTION_CODES,
    }


@router.put(
    "/projects/{project_id}/required-sections",
    response_model=RequiredSectionsOut,
    dependencies=[require("write", ("project", "project_id"))],
)
def set_required_sections(db: Db, project_id: int, body: RequiredSectionsIn) -> dict:
    sections = projects.set_required_sections(db, project_id, body.required_sections)
    return {"required_sections": sections, "available_sections": SECTION_CODES}


@router.get(
    "/projects/{project_id}/models",
    response_model=list[ModelOut],
    dependencies=[require("read", ("project", "project_id"))],
)
def list_models(db: Db, project_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.list_models(db, project_id), limit, offset)


@router.post(
    "/projects/{project_id}/models",
    response_model=ModelOut,
    status_code=201,
    dependencies=[require("write", ("project", "project_id"))],
)
def create_model(db: Db, project_id: int, body: ModelIn) -> dict:
    browse.list_models(db, project_id)  # 404 for an unknown project
    mid = projects.create_model(db, project_id, body.name, section=body.section)
    return browse.get_model(db, mid)


@router.post(
    "/projects/{project_id}/concept-models",
    response_model=ConceptAccepted,
    status_code=202,
    dependencies=[require("write", ("project", "project_id"))],
)
def create_concept_model(request: Request, project_id: int, body: ConceptBriefIn, user: CurrentUser) -> dict:
    """Generate a one-storey concept IFC from a brief and run it through the normal pipeline (P19/R7)."""
    s = request.app.state
    brief = ConceptBriefV1(**body.model_dump())
    out = concepts.create(s.engine, s.settings, project_id, brief, user.id if user else None, kinds=s.kinds)
    s.wake()
    return out


@router.post(
    "/projects/{project_id}/concept-brief-drafts",
    response_model=ConceptBriefDraftOut,
    responses={
        403: {"description": "Project role, model egress or request consent forbids this action."},
        429: {"description": "Copilot is busy or its rate limit has been reached."},
        503: {"description": "Model credentials are missing or the model service failed."},
    },
    dependencies=[require("write", ("project", "project_id"))],
)
def draft_concept_brief(request: Request, db: Db, project_id: int, body: ConceptBriefDraftIn) -> dict:
    """Extract a concept brief draft from user-provided text."""
    return concept_intake.draft(
        db, project_id, body.prompt, egress=request.app.state.settings.copilot_egress, consent=body.consent
    )


@router.get(
    "/projects/{project_id}/dashboard",
    response_model=Dashboard,
    dependencies=[require("read", ("project", "project_id"))],
)
def project_dashboard(
    db: Db, project_id: int, tz: Annotated[str | None, Query(max_length=64)] = None
) -> dict:
    """`tz` (IANA name, sent by the browser) decides which day "overdue" is measured against."""
    try:
        today = datetime.now(ZoneInfo(tz) if tz else UTC).date()
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise ValueError(f"unknown timezone {tz!r}") from e
    return dashboard.project_dashboard(db, project_id, today)


@router.post(
    "/audits/{audit_run_id}/certificates",
    response_model=CertificateOut,
    status_code=201,
    dependencies=[require("approve", ("audit", "audit_run_id"))],
)
def issue_certificate(db: Db, user: CurrentUser, audit_run_id: int, body: CertificateIn) -> dict:
    """Freeze this audit's gate decision with its hashes (D-42). Issuer is the signed-in user."""
    issuer = user.name if user is not None else body.issued_by or "local (sign-in off)"
    return certificates.issue(db, audit_run_id, issuer)


@router.get(
    "/audits/{audit_run_id}/certificates",
    response_model=list[CertificateOut],
    dependencies=[require("read", ("audit", "audit_run_id"))],
)
def list_certificates(
    db: Db, audit_run_id: int, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    return _page(certificates.list_for_audit(db, audit_run_id), limit, offset)


@router.get(
    "/projects/{project_id}/coordination",
    response_model=Coordination,
    dependencies=[require("read", ("project", "project_id"))],
)
def project_coordination(request: Request, db: Db, project_id: int, stage: Stage | None = None) -> dict:
    """Project-level delivery decision and cross-model consistency of the latest revisions (D-39, D-46)."""
    return coordination.project_coordination(
        db, project_id, stage, files_dir=request.app.state.settings.files_dir
    )


@router.get(
    "/projects/{project_id}/gate-policy",
    response_model=GatePolicyIO,
    dependencies=[require("read", ("project", "project_id"))],
)
def get_gate_policy(db: Db, project_id: int, stage: Stage | None = None) -> dict:
    """The stage's policy, or the project default when that stage has none (D-45)."""
    return gate.get_policy(db, project_id, stage)


@router.put(
    "/projects/{project_id}/gate-policy",
    response_model=GatePolicyIO,
    dependencies=[require("approve", ("project", "project_id"))],
)
def set_gate_policy(db: Db, project_id: int, body: GatePolicyIO, stage: Stage | None = None) -> dict:
    return gate.set_policy(db, project_id, GatePolicy(**body.model_dump()), stage)


@router.put(
    "/revisions/{revision_id}/stage",
    response_model=RevisionOut,
    dependencies=[require("approve", ("revision", "revision_id"))],
)
def set_revision_stage(db: Db, revision_id: int, body: StageIn) -> dict:
    return gate.set_stage(db, revision_id, body.stage)


@router.get(
    "/models/{model_id}", response_model=ModelOut, dependencies=[require("read", ("model", "model_id"))]
)
def get_model(db: Db, model_id: int) -> dict:
    return browse.get_model(db, model_id)


@router.put(
    "/models/{model_id}/section",
    response_model=ModelOut,
    dependencies=[require("write", ("model", "model_id"))],
)
def set_model_section(db: Db, model_id: int, body: ModelSectionIn) -> dict:
    return projects.set_model_section(db, model_id, body.section)


@router.get(
    "/models/{model_id}/issues",
    response_model=list[IssueOut],
    dependencies=[require("read", ("model", "model_id"))],
)
def list_issues(db: Db, model_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(issues.list_issues(db, model_id), limit, offset)


@router.put(
    "/models/{model_id}/issues",
    response_model=IssuesUpdated,
    dependencies=[require("write", ("model", "model_id"))],
)
def update_issues(db: Db, model_id: int, body: IssueUpdate) -> dict:
    return {"updated": issues.update(db, model_id, body.identity_keys, body.changes(), author=body.author)}


@router.get(
    "/models/{model_id}/issues/{identity_key}/history",
    response_model=list[IssueEvent],
    dependencies=[require("read", ("model", "model_id"))],
)
def issue_history(
    db: Db, model_id: int, identity_key: IdentityKey, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    """Every change to one issue, oldest first (D-41)."""
    return _page(issues.history(db, model_id, identity_key), limit, offset)


@router.get(
    "/models/{model_id}/revisions",
    response_model=list[RevisionOut],
    dependencies=[require("read", ("model", "model_id"))],
)
def list_revisions(db: Db, model_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return [
        {**r, "blocked": None if r["decision"] is None else r["decision"] == "rejected"}
        for r in _page(browse.list_revisions(db, model_id), limit, offset)
    ]


@router.post(
    "/models/{model_id}/revisions",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("model", "model_id"))],
)
def upload_revision(
    request: Request,
    model_id: int,
    *,
    file: Annotated[UploadFile, File()],
    stage: Annotated[UploadStage, Form()],
    suitability: Annotated[str | None, Form(max_length=64)] = None,
    revision_code: Annotated[str | None, Form(max_length=64)] = None,
    ids_hash: Annotated[str | None, Form()] = None,
    geometry: Annotated[bool, Form()] = False,
) -> dict:
    s = request.app.state
    job_id = uploads.accept_revision(
        s.engine, s.settings, model_id, file.file, file.filename or "",
        stage=stage, suitability=suitability, revision_code=revision_code,
        ids_hash=ids_hash, geometry=geometry, kinds=s.kinds, user_id=requester_id(request),
    )  # fmt: skip
    s.wake()
    return {"job_id": job_id}


@router.get(
    "/projects/{project_id}/ids",
    response_model=list[IdsEntry],
    dependencies=[require("read", ("project", "project_id"))],
)
def list_project_ids(db: Db, project_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(ids_library.list_entries(db, project_id), limit, offset)


@router.post(
    "/projects/{project_id}/ids",
    response_model=IdsEntry,
    status_code=201,
    dependencies=[require("write", ("project", "project_id"))],
)
def add_project_ids(
    request: Request,
    db: Db,
    project_id: int,
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form(max_length=200)] = "",
) -> dict:
    settings = request.app.state.settings
    return ids_library.add(db, settings, project_id, file.file, filename=file.filename or "", name=name)


@router.put(
    "/projects/{project_id}/ids/{entry_id}/default",
    response_model=list[IdsEntry],
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def set_default_ids(db: Db, project_id: int, entry_id: int, body: DefaultIn) -> list[dict]:
    return ids_library.set_default(db, project_id, entry_id, body.is_default)


@router.get(
    "/projects/{project_id}/ids/{entry_id}/diff",
    response_model=IdsDiff,
    dependencies=[require("read", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def diff_project_ids(request: Request, db: Db, project_id: int, entry_id: int, against: int) -> dict:
    """Specifications added, removed or changed going from library entry `against` to `entry_id`."""
    authorize(request, ("ids_entry", against))
    return ids_library.diff(db, request.app.state.settings, project_id, entry_id, against)


@router.patch(
    "/projects/{project_id}/ids/{entry_id}",
    response_model=IdsEntry,
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def rename_project_ids(db: Db, project_id: int, entry_id: int, body: NameIn) -> dict:
    return ids_library.rename(db, project_id, entry_id, body.name)


@router.delete(
    "/projects/{project_id}/ids/{entry_id}",
    status_code=204,
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def delete_project_ids(db: Db, project_id: int, entry_id: int) -> None:
    ids_library.remove(db, project_id, entry_id)


@router.get("/standards/packs", response_model=list[PackOut], dependencies=[require("authenticated")])
def list_standards_packs(limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(standards.catalog(), limit, offset)


@router.get(
    "/standards/packs/{pack_id}/loin", response_model=LoinOut, dependencies=[require("authenticated")]
)
def get_pack_loin(pack_id: str) -> dict:
    return standards.loin(pack_id)


@router.get(
    "/projects/{project_id}/standards",
    response_model=StandardsOut,
    dependencies=[require("read", ("project", "project_id"))],
)
def get_project_standards(db: Db, project_id: int) -> dict:
    return standards.get_selection(db, project_id)


@router.put(
    "/projects/{project_id}/standards",
    response_model=StandardsOut,
    dependencies=[require("write", ("project", "project_id"))],
)
def set_project_standards(db: Db, project_id: int, body: StandardsIn) -> dict:
    fields = body.model_fields_set
    return standards.set_selection(
        db,
        project_id,
        body.jurisdiction,
        body.object_type,
        building_use_update={"building_use": body.building_use} if "building_use" in fields else None,
        update_packs=fields != {"building_use"},
    )


@router.post("/ids", response_model=IdsOut, status_code=201, dependencies=[require("authenticated")])
def upload_ids(request: Request, file: Annotated[UploadFile, File()]) -> dict:
    return {"ids_hash": uploads.accept_ids(request.app.state.settings, file.file, file.filename or "")}


@router.get("/jobs/{job_id}", response_model=JobOut, dependencies=[require("read", ("job", "job_id"))])
def get_job(db: Db, job_id: int) -> dict:
    job = jobs.get_job(db, job_id)
    if job is None:
        raise JobNotFound(f"job {job_id} not found")
    return job


@router.get(
    "/revisions/{revision_id}",
    response_model=RevisionSummary,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def revision_summary(db: Db, revision_id: int) -> dict:
    return browse.revision_summary(db, revision_id)


@router.get(
    "/revisions/{revision_id}/file",
    response_class=FileResponse,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def revision_file(request: Request, revision_id: int) -> FileResponse:
    s = request.app.state
    path = browse.revision_file(s.engine, s.settings.files_dir, revision_id)
    cache_control = "no-store" if s.settings.auth else "private, max-age=31536000, immutable"
    return FileResponse(
        path,
        media_type="application/x-step",
        filename=f"revision-{revision_id}.ifc",
        headers={"cache-control": cache_control},
    )


@router.get(
    "/revisions/{revision_id}/tree",
    response_model=SpatialTree,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def spatial_tree(db: Db, revision_id: int) -> dict:
    """Spatial structure + every element's container, for the explorer tree (no IFC processing)."""
    return browse.spatial_tree(db, revision_id)


@router.get(
    "/revisions/{revision_id}/elements",
    response_model=ElementPage,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_elements(
    db: Db,
    revision_id: int,
    *,
    ifc_class: str | None = None,
    storey: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    filters = {"ifc_class": ifc_class, "storey": storey, "search": search}
    return browse.elements_page(db, revision_id, filters, limit, offset)


@router.get(
    "/revisions/{revision_id}/elements/{global_id}",
    response_model=Element,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def get_element(db: Db, revision_id: int, global_id: str) -> Element:
    return browse.get_element(db, revision_id, global_id)


@router.get(
    "/revisions/{revision_id}/audits",
    response_model=list[AuditOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_audits(db: Db, revision_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.list_audits(db, revision_id), limit, offset)


@router.post(
    "/revisions/{revision_id}/audits",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("revision", "revision_id"))],
)
def reaudit_revision(request: Request, revision_id: int) -> dict:
    """Audit the stored revision again, e.g. after a standards pack changed. Poll the job for the result."""
    s = request.app.state
    job_id = uploads.reaudit(
        s.engine, revision_id, kinds=s.kinds, user_id=requester_id(request), settings=s.settings
    )
    s.wake()
    return {"job_id": job_id}


QUANTITY_EXPORT_CONTENT = {
    "text/csv": {},
    XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}},
}
PropertyName = Annotated[str | None, Query(pattern=r"\S", description="Required when by=property.")]


def _quantity_rows(
    request: Request,
    db: Db,
    revision_id: int,
    by: str,
    against: int | None,
    *,
    pset: str | None,
    prop: str | None,
) -> tuple[tuple[QuantityRow, ...], tuple[QuantityDelta, ...]]:
    if by not in GROUPS:
        raise ValueError(f"unknown grouping {by!r}; use one of {', '.join(GROUPS)}")
    if by == "property" and (pset is None or prop is None):
        raise HTTPException(422, "pset and prop are required when by=property")
    if against is not None:
        authorize(request, ("revision", against))
    browse.revision_summary(db, revision_id)  # 404 for an unknown revision
    files = request.app.state.settings.files_dir
    rows = quantities.report(db, revision_id, by, files_dir=files, pset=pset, prop=prop)
    deltas = (
        quantities.delta(db, against, revision_id, by, files_dir=files, pset=pset, prop=prop)
        if against is not None
        else ()
    )
    return rows, deltas


def _quantity_download(
    rows: tuple[QuantityRow, ...],
    deltas: tuple[QuantityDelta, ...],
    revision_id: int,
    by: str,
    fmt: Literal["csv", "xlsx"],
) -> Response:
    body, media_type = (
        (to_xlsx(rows, deltas), XLSX_MEDIA_TYPE)
        if fmt == "xlsx"
        else (to_csv(rows, deltas), "text/csv; charset=utf-8")
    )
    name = f"axiom-quantities-r{revision_id}-by-{by}.{fmt}"
    return Response(
        body, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@router.get(
    "/revisions/{revision_id}/quantities",
    response_model=QuantitiesOut,
    responses={200: {"content": QUANTITY_EXPORT_CONTENT}},
    dependencies=[require("read", ("revision", "revision_id"))],
)
def get_quantities(
    request: Request,
    db: Db,
    revision_id: int,
    *,
    by: str = "class",
    against: int | None = None,
    pset: PropertyName = None,
    prop: PropertyName = None,
    fmt: Annotated[Literal["json", "csv", "xlsx"], Query(alias="format")] = "json",
) -> QuantitiesOut | Response:
    """Qto totals (method=qto), plus geometry volumes cached by a geometry audit (method=geometry)."""
    rows, deltas = _quantity_rows(request, db, revision_id, by, against, pset=pset, prop=prop)
    if fmt == "json":
        return QuantitiesOut(rows=rows, delta=deltas)
    return _quantity_download(rows, deltas, revision_id, by, fmt)


@router.get(
    "/revisions/{revision_id}/quantities/export",
    response_class=Response,
    responses={200: {"content": QUANTITY_EXPORT_CONTENT}},
    dependencies=[require("read", ("revision", "revision_id"))],
)
def export_quantities(
    request: Request,
    db: Db,
    revision_id: int,
    *,
    by: str = "class",
    against: int | None = None,
    pset: PropertyName = None,
    prop: PropertyName = None,
    format: Literal["csv", "xlsx"] = "csv",
) -> Response:
    """Download the grouped quantity results, including units and any revision deltas."""
    rows, deltas = _quantity_rows(request, db, revision_id, by, against, pset=pset, prop=prop)
    return _quantity_download(rows, deltas, revision_id, by, format)


@router.get(
    "/revisions/{revision_id}/comparisons",
    response_model=list[ComparisonOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_comparisons(db: Db, revision_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.list_comparisons(db, revision_id), limit, offset)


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
    return [
        FindingOut(**f.model_dump(), source=sources.get(f.rule_id))
        for f in browse.findings(db, audit_id, filters, lang, global_id=global_id, limit=limit, offset=offset)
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


@router.post("/comparisons", response_model=Accepted, status_code=202, dependencies=[require("write")])
def request_comparison(request: Request, body: CompareIn) -> dict:
    authorize(request, ("revision", body.head_revision_id), ("revision", body.base_revision_id))
    db = request.app.state.engine
    browse.revision_summary(db, body.base_revision_id)
    browse.revision_summary(db, body.head_revision_id)
    return {"job_id": request.app.state.enqueue("compare", body.model_dump(), user_id=requester_id(request))}


@router.get(
    "/comparisons/{comparison_id}",
    response_model=ComparisonOut,
    dependencies=[require("read", ("comparison", "comparison_id"))],
)
def get_comparison(db: Db, comparison_id: int) -> dict:
    return browse.comparison(db, comparison_id)


@router.get(
    "/comparisons/{comparison_id}/changes",
    response_model=list[ChangeOut],
    dependencies=[require("read", ("comparison", "comparison_id"))],
)
def list_changes(db: Db, comparison_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.changes(db, comparison_id), limit, offset)


@router.get(
    "/comparisons/{comparison_id}/events",
    response_model=list[FindingEventOut],
    dependencies=[require("read", ("comparison", "comparison_id"))],
)
def list_events(db: Db, comparison_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.located_events(db, comparison_id), limit, offset)


@router.get(
    "/comparisons/{comparison_id}/matches",
    response_model=list[IdentityMatchOut],
    dependencies=[require("read", ("comparison", "comparison_id"))],
)
def list_identity_matches(
    db: Db, comparison_id: int, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    return _page(comparisons.list_matches(db, comparison_id), limit, offset)


@router.post(
    "/comparisons/{comparison_id}/matches/{match_id}",
    response_model=IdentityMatchOut,
    dependencies=[require("write", ("comparison", "comparison_id"))],
)
def decide_identity_match(
    db: Db, comparison_id: int, match_id: int, body: IdentityMatchDecision, user: CurrentUser
) -> dict:
    return comparisons.decide_match(db, comparison_id, match_id, body.decision, user.id if user else None)


@router.get("/copilot", response_model=CopilotStatus, dependencies=[require("authenticated")])
def copilot_status(request: Request) -> dict:
    return copilot.status(request.app.state.settings.copilot_egress)


@router.post(
    "/copilot/query",
    response_model=CopilotAnswer,
    responses={
        403: {"description": "Project role, model egress or request consent forbids this action."},
        404: {"description": "Project or project revision was not found."},
    },
    dependencies=[require("read")],
)
async def copilot_query(request: Request, db: Db, body: CopilotQuery, user: CurrentUser) -> dict:
    role = await run_in_threadpool(authorize, request, ("project", body.project_id))
    cancelled = Event()

    async def watch_disconnect() -> None:
        while not await request.is_disconnected():
            # Middleware can require a checkpoint to forward a disconnect.
            if (await request.receive())["type"] == "http.disconnect":
                break
        cancelled.set()

    token = cancel_event.set(cancelled)
    watcher = create_task(watch_disconnect())
    try:
        answer = await run_in_threadpool(
            copilot.query,
            db,
            body.project_id,
            body.question,
            [(h.question, h.answer) for h in body.history],
            egress=request.app.state.settings.copilot_egress,
            consent=body.consent,
            files_dir=request.app.state.settings.files_dir,
            role=role,
            user=user,
            revision_id=body.revision_id,
            element_global_id=body.element_global_id,
        )
        return answer.as_dict()
    finally:
        cancelled.set()
        cancel_event.reset(token)
        watcher.cancel()
        with suppress(CancelledError):
            await watcher


@router.get("/vocab/packs", response_model=list[VocabPack], dependencies=[require("authenticated")])
def list_vocab_packs(limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(query.list_packs(), limit, offset)


@router.post(
    "/projects/{project_id}/query",
    responses={
        404: {"description": "Vocabulary pack or project revision was not found."},
        409: {"model": QueryRefusal, "description": "The query uses unverified mappings."},
    },
    dependencies=[require("read", ("project", "project_id"))],
)
def project_query(request: Request, db: Db, project_id: int, body: ReadQuery) -> QueryResult:
    authorize(request, ("revision", body.revision_id))
    return query.query(db, project_id, body)
