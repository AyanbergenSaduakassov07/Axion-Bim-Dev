"""REST routes for hard-clash runs (P18 §5)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.api.routes import MAX_PAGE, Accepted, Db
from axiom.repo.scope import project_of
from axiom.services import clash

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


class ClashRunIn(BaseModel):
    tolerance_m: float = Field(clash.DEFAULT_TOLERANCE_M, ge=0, le=clash.MAX_TOLERANCE_M)


class ClashRunOut(BaseModel):
    id: int
    project_id: int
    created_at: datetime
    tolerance_m: float
    status: Literal["done", "not_evaluated", "error"]
    reason: str | None
    revision_ids: list[int]
    engine: str
    duration_s: float
    result_count: int


class ClashResultOut(BaseModel):
    id: int
    a_revision_id: int
    a_model: str
    a_global_id: str
    a_ifc_class: str
    b_revision_id: int
    b_model: str
    b_global_id: str
    b_ifc_class: str
    depth_m: float
    x: float
    y: float
    z: float


class ClashResultPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ClashResultOut]


@router.post(
    "/projects/{project_id}/clash-runs",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("project", "project_id"))],
)
def request_clash_run(request: Request, db: Db, project_id: int, body: ClashRunIn) -> dict:
    project_of(db, "project", project_id)  # 404 also when auth is off
    payload = {"project_id": project_id, "tolerance_m": body.tolerance_m}
    return {"job_id": request.app.state.enqueue("clash", payload)}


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
) -> dict:
    return clash.results(db, run_id, offset=offset, limit=limit)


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
