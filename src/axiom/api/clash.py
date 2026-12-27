"""REST routes for clash runs (P18 §5 and P18b C1)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, requester_id, require
from axiom.api.route_dependencies import MAX_PAGE, Db
from axiom.api.schemas import Accepted, IssueState
from axiom.clash import MAX_CLEARANCE_M, check_clearance
from axiom.repo.scope import project_of
from axiom.services import clash

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


IfcClass = Annotated[str, StringConstraints(pattern=r"^Ifc[A-Za-z0-9]+$", max_length=64)]


class ClashIgnoreRule(BaseModel):
    a_class: str
    b_class: str


class ClashPairSetting(BaseModel):
    a_model_id: int
    b_model_id: int
    tolerance_m: float = Field(description="Hard-clash tolerance in metres. Ignored in zones mode.")
    clearance_m: float | None = None
    responsible: str | None = Field(None, max_length=80)
    insulation: bool | None = Field(None, description="false skips recorded insulation in hard mode.")
    zone_names: list[str] | None = Field(
        None,
        description="IfcSpace Name or LongName globs for a zones pair. Omit to inherit the run globs.",
    )


class ClashRunIn(BaseModel):
    tolerance_m: float = Field(clash.DEFAULT_TOLERANCE_M, ge=0, le=clash.MAX_TOLERANCE_M)
    mode: clash.ClashMode = "hard"
    clearance_m: float | None = Field(
        None,
        validate_default=True,
        description=f"Required in clearance mode, in (0, {MAX_CLEARANCE_M}] metres.",
    )
    model_pairs: list[tuple[int, int]] | None = Field(
        None, description="In zones mode, each pair lists the zone model first and the element model second."
    )
    pair_settings: list[ClashPairSetting] | None = Field(
        None,
        description="Overrides for unordered hard/clearance pairs and directed zones pairs.",
    )
    ignore_rules: list[ClashIgnoreRule] | None = None
    a_classes: list[IfcClass] | None = Field(
        None, max_length=50, description="IFC classes for side A; omit for every class."
    )
    b_classes: list[IfcClass] | None = Field(None, max_length=50, description="IFC classes for side B.")
    zone_names: list[str] | None = Field(
        None, description="IfcSpace Name or LongName globs in zones mode. Omit for all spaces with a Body."
    )

    @field_validator("clearance_m", mode="wrap")
    @classmethod
    def validate_clearance(
        cls, value: object, handler: ValidatorFunctionWrapHandler, info: ValidationInfo
    ) -> float | None:
        if info.data.get("mode") == "clearance":
            return check_clearance(handler(value))
        return None

    @model_validator(mode="after")
    def zones_need_pairs(self) -> ClashRunIn:
        # Default pairs are (low id, high id), so they cannot designate the first model by role.
        if self.mode == "zones" and not self.model_pairs:
            raise ValueError("zones mode needs model_pairs: [zone model, element model]")
        if self.mode == "openings" and not self.model_pairs:
            raise ValueError("openings mode needs model_pairs: [filling model, element model]")
        return self


class SkippedClashShape(BaseModel):
    revision_id: int
    global_id: str
    ifc_class: str
    reason: str


class ClashRunOut(BaseModel):
    id: int
    project_id: int
    created_at: datetime
    tolerance_m: float
    mode: clash.ClashMode
    clearance_m: float | None
    zone_names: list[str] | None = None
    status: Literal["done", "not_evaluated", "error"]
    reason: str | None
    revision_ids: list[int]
    model_pairs: list[tuple[int, int]] = Field(
        description="Evaluated model pairs. In zones mode, the zone model is first."
    )
    pair_settings: list[ClashPairSetting] | None = None
    ignore_rules: list[ClashIgnoreRule]
    a_classes: list[str] = []
    b_classes: list[str] = []
    ignored_count: int
    skipped_count: int
    skipped: list[SkippedClashShape]
    engine: str
    duration_s: float
    result_count: int


class ClashIdentity(BaseModel):
    clash_key: str
    a_global_id: str
    a_ifc_class: str
    b_global_id: str
    b_ifc_class: str


class ClashResultOut(ClashIdentity):
    id: int
    a_revision_id: int
    a_model: str
    a_storey: str | None
    a_system: str | None
    a_element_name: str | None = None
    b_revision_id: int
    b_model: str
    b_storey: str | None
    b_system: str | None
    b_element_name: str | None = None
    status: clash.ClashStatus
    issue_key: str | None = None
    issue_state: IssueState | None = None
    issue_assignee: str | None = None
    issue_due_date: date | None = None
    kind: Literal["hard", "soft"] = "hard"
    reason: str | None = None
    depth_m: float
    inflated_by_m: float = 0.0
    insulation: Literal["applied", "unknown", "none", "off"] = "none"
    distance_m: float | None
    x: float
    y: float
    z: float


class ClashResultPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ClashResultOut]


class ClashStatusCounts(BaseModel):
    new: int
    active: int
    approved: int


class ClashGroup(BaseModel):
    key: str
    label: str
    count: int
    max_depth_m: float
    statuses: ClashStatusCounts


class ClashGroupPage(BaseModel):
    by: clash.GroupBy
    total_groups: int
    items: list[ClashGroup]


class ClashComparison(BaseModel):
    run_id: int
    against_run_id: int | None
    new: int
    active: int
    resolved: int
    resolved_items: list[ClashIdentity]


class ClashStatusIn(BaseModel):
    clash_key: str
    status: Literal["approved"] | None


@router.post(
    "/projects/{project_id}/clash-runs",
    response_model=Accepted,
    status_code=202,
    responses={400: {"description": "Invalid zone name globs."}},
    dependencies=[require("write", ("project", "project_id"))],
)
def request_clash_run(request: Request, db: Db, project_id: int, body: ClashRunIn) -> dict:
    project_of(db, "project", project_id)  # 404 also when auth is off
    payload = {"project_id": project_id, **body.model_dump(mode="json")}
    try:
        if body.model_pairs is not None:
            clash.validate_model_pairs(db, project_id, body.model_pairs, mode=body.mode)
        if body.mode == "zones":
            clash.validate_zone_names(body.zone_names)
        clash.validate_pair_settings(
            db, project_id, payload["pair_settings"], mode=body.mode, model_pairs=body.model_pairs
        )
    except clash.InvalidZoneNames as e:
        raise HTTPException(400, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"job_id": request.app.state.enqueue("clash", payload, user_id=requester_id(request))}


@router.get(
    "/projects/{project_id}/clash-runs",
    response_model=list[ClashRunOut],
    dependencies=[require("read", ("project", "project_id"))],
)
def list_clash_runs(db: Db, project_id: int) -> list[dict]:
    project_of(db, "project", project_id)
    return clash.list_runs(db, project_id)


@router.get(
    "/clash-runs/{run_id}",
    response_model=ClashRunOut,
    dependencies=[require("read", ("clash_run", "run_id"))],
)
def get_clash_run(db: Db, run_id: int) -> dict:
    return clash.get_run(db, run_id)


@router.get(
    "/clash-runs/{run_id}/results",
    response_model=ClashResultPage,
    dependencies=[require("read", ("clash_run", "run_id"))],
)
def list_clash_results(
    db: Db,
    run_id: int,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    *,
    status: clash.ClashStatus | None = None,
    group_by: clash.GroupBy | None = None,
    group: str | None = None,
) -> dict:
    return clash.results(
        db, run_id, offset=offset, limit=limit, status=status, group_by=group_by, group=group
    )


@router.get(
    "/clash-runs/{run_id}/groups",
    response_model=ClashGroupPage,
    dependencies=[require("read", ("clash_run", "run_id"))],
)
def list_clash_groups(
    db: Db,
    run_id: int,
    by: clash.GroupBy,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
) -> dict:
    return clash.groups(db, run_id, by, offset=offset, limit=limit)


@router.get(
    "/clash-runs/{run_id}/compare",
    response_model=ClashComparison,
    dependencies=[require("read", ("clash_run", "run_id"))],
)
def compare_clash_runs(db: Db, run_id: int, against: int | None = None) -> dict:
    try:
        return clash.compare(db, run_id, against)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.put(
    "/projects/{project_id}/clash-status",
    status_code=204,
    dependencies=[require("write", ("project", "project_id"))],
)
def set_clash_status(db: Db, project_id: int, body: ClashStatusIn, user: CurrentUser) -> Response:
    project_of(db, "project", project_id)
    clash.set_status(db, project_id, body.clash_key, body.status, user.id if user else None)
    return Response(status_code=204)


class ClashIssuesIn(BaseModel):
    """Name the clashes by key, or by one group of the run (`group_by` and `group` as in the results)."""

    clash_keys: list[str] | None = Field(None, min_length=1, max_length=clash.MAX_ISSUES)
    group_by: clash.GroupBy | None = None
    group: str | None = None
    assignee: str | None = Field(None, max_length=120)
    due_date: date | None = None
    author: str | None = Field(None, max_length=120)


class ClashIssuesOut(BaseModel):
    issues: int


@router.post(
    "/clash-runs/{run_id}/issues",
    response_model=ClashIssuesOut,
    dependencies=[require("write", ("clash_run", "run_id"))],
)
def clash_to_issues(db: Db, run_id: int, body: ClashIssuesIn, user: CurrentUser) -> dict:
    """Track clashes in the issues workflow; each issue sits on the A model of its clash."""
    fields = body.model_dump() | ({"author": user.name} if user else {})
    try:
        return {"issues": clash.to_issues(db, run_id, **fields)}
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get(
    "/clash-runs/{run_id}/bcf",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}}},
    dependencies=[require("read", ("clash_run", "run_id"))],
)
def export_clash_bcf(db: Db, run_id: int) -> Response:
    return Response(
        clash.bcf(db, run_id),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="axiom-clash-{run_id}.bcf"'},
    )
