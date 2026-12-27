"""API routes for projects."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, Request

from axiom import concept_intake
from axiom.api import auth as api_auth
from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    CurrentUser,
    create_project_for_user,
    require,
    visible_projects,
)
from axiom.api.route_dependencies import Db, PageLimit, PageOffset, _page
from axiom.api.routes_audits import router as audits_router
from axiom.api.routes_comparisons import router as comparisons_router
from axiom.api.routes_intake import router as intake_router
from axiom.api.routes_queries import router as queries_router
from axiom.api.routes_revisions import router as revisions_router
from axiom.api.schemas import (
    SECTION_CODES,
    CertificateIn,
    CertificateOut,
    ConceptAccepted,
    ConceptBriefDraftIn,
    ConceptBriefDraftOut,
    ConceptBriefIn,
    Coordination,
    Dashboard,
    GatePolicyIO,
    IdentityKey,
    IssueEvent,
    IssueOut,
    IssuesUpdated,
    IssueUpdate,
    ModelIn,
    ModelOut,
    ModelSectionIn,
    NameIn,
    ProjectRoleOut,
    RequiredSectionsIn,
    RequiredSectionsOut,
    RevisionOut,
    Stage,
    StageIn,
)
from axiom.auth import allows
from axiom.concept import ConceptBriefV1
from axiom.score.gate import GatePolicy
from axiom.services import auth as accounts
from axiom.services import (
    browse,
    certificates,
    concepts,
    coordination,
    dashboard,
    gate,
    issues,
    projects,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


def may_approve(request: Request) -> bool:
    """Whether the caller of a `write` route also holds `approve` on the project it resolved to."""
    user_id = api_auth.requester_id(request)
    if user_id is None:
        return True  # sign-in is off
    role = accounts.role_in(request.app.state.engine, user_id, request.state.project_id)
    return allows(role, "approve")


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
def draft_concept_brief(
    request: Request, db: Db, project_id: int, body: ConceptBriefDraftIn, user: CurrentUser
) -> dict:
    """Extract a concept brief draft from user-provided text."""
    return concept_intake.draft(
        db,
        project_id,
        body.prompt,
        egress=request.app.state.settings.copilot_egress,
        consent=body.consent,
        user_id=user.id if user else None,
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
def update_issues(request: Request, db: Db, model_id: int, body: IssueUpdate, user: CurrentUser) -> dict:
    author = user.name if user else body.author
    try:
        updated = issues.update(
            db, model_id, body.identity_keys, body.changes(), author=author, may_waive=may_approve(request)
        )
    except issues.WaiverForbidden as e:
        raise HTTPException(403, str(e)) from e
    return {"updated": updated}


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


router.include_router(intake_router)
router.include_router(revisions_router)
router.include_router(audits_router)
router.include_router(comparisons_router)
router.include_router(queries_router)
