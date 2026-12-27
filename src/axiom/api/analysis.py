"""REST routes for bounded beam analysis runs (P19/R6 C2)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, require
from axiom.api.route_dependencies import Db
from axiom.api.schemas import Accepted
from axiom.report.analysis import to_html
from axiom.services import analysis

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)

# Present values must be valid (422); absent ones reach the worker and become insufficient_data (L20).
Positive = Annotated[float | None, Field(None, gt=0, allow_inf_nan=False)]
NonNegative = Annotated[float | None, Field(None, ge=0, allow_inf_nan=False)]
MAX_LOADS = 20


class LoadIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    udl_n_per_m: NonNegative = Field(None, description="Downward uniform load, N/m.")
    factor: NonNegative = Field(None, description="Load factor for strength (M, V, stresses).")
    sls_factor: NonNegative = Field(
        None, description="Optional SLS factor for deflection. All loads or none; none reuses `factor`."
    )


class AnalysisRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    beam_global_id: str = Field(min_length=22, max_length=22)
    e_pa: Positive = Field(None, description="Young's modulus, Pa.")
    i_m4: Positive = Field(None, description="Second moment of area about the bending axis, m⁴.")
    w_m3: Positive = Field(None, description="Elastic section modulus about the bending axis, m³.")
    fy_pa: Positive = Field(None, description="Yield strength f_y, Pa. Unknown stays pending_source.")
    material_class: Literal["steel", "other"] | None = Field(
        None, description="Declared material. The strength ratio sigma/f_y is computed for steel only."
    )
    support_start: Literal["pin"] | None = None
    support_end: Literal["roller"] | None = None
    idealization_confirmed: bool | None = Field(
        None, description="The IFC axis endpoints are the support centres."
    )
    loads: list[LoadIn] | None = Field(None, max_length=MAX_LOADS)


class BeamGeometryOut(BaseModel):
    start_m: tuple[float, float, float]
    end_m: tuple[float, float, float]
    span_m: float
    source: Literal["axis", "body_extrusion"]


class BeamResultOut(BaseModel):
    w_n_per_m: float
    reaction_start_n: float
    reaction_end_n: float
    max_moment_nm: float
    max_deflection_m: float
    span_m: float
    max_shear_n: float | None = None
    bending_stress_pa: float | None = Field(None, description="sigma = M / W; null when W is unknown.")
    shear_stress_pa: float | None = Field(None, description="Rectangle 1.5V/A, I section V/A_web.")
    bending_utilisation: float | None = Field(None, description="sigma / f_y, no partial factors.")
    deflection_limit_m: float | None = None
    deflection_ratio: float | None = Field(None, description="delta / (L/250).")
    deflection_limit_label: str | None = None
    deflection_limit_source: str | None = None
    label: str | None = None
    assumptions: list[str] = Field(default_factory=list)


class InputSourceOut(BaseModel):
    source: Literal["user", "ifc"]
    evidence: str | None = None
    note: Literal["fillets_ignored"] | None = None


class SelfWeightOut(BaseModel):
    udl_n_per_m: float
    source: InputSourceOut


class AnalysisRunOut(BaseModel):
    id: int
    revision_id: int
    created_at: datetime
    actor: str
    ifc_sha256: str
    beam_global_id: str
    beam_step_id: int | None
    method_version: str
    inputs_json: dict
    input_sources: dict[str, InputSourceOut] = Field(description="Sources by effective input field path.")
    self_weight: SelfWeightOut | None = Field(description="IFC self-weight offered as a separate load.")
    geometry_json: BeamGeometryOut | None
    outcome: Literal["done", "insufficient_data", "rejected"]
    missing_json: list[str]
    reason: str | None
    result_json: BeamResultOut | None
    warning: str


@router.post(
    "/revisions/{revision_id}/analysis-runs",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("revision", "revision_id"))],
    responses={409: {"description": "ambiguous GlobalId"}, 422: {"description": "not an IfcBeam"}},
)
def request_analysis_run(
    request: Request, db: Db, revision_id: int, body: AnalysisRunIn, user: CurrentUser
) -> dict:
    analysis.check_request(db, revision_id, body.beam_global_id)
    payload = {
        "revision_id": revision_id,
        "beam_global_id": body.beam_global_id,
        "inputs": body.model_dump(exclude={"beam_global_id"}),
        "actor": user.name if user else "local",
    }
    return {"job_id": request.app.state.enqueue("analysis", payload, user_id=user.id if user else None)}


@router.get(
    "/revisions/{revision_id}/analysis-runs",
    response_model=list[AnalysisRunOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_analysis_runs(db: Db, revision_id: int) -> list[dict]:
    return analysis.list_runs(db, revision_id)


@router.get(
    "/analysis-runs/{run_id}",
    response_model=AnalysisRunOut,
    dependencies=[require("read", ("analysis_run", "run_id"))],
)
def get_analysis_run(db: Db, run_id: int) -> dict:
    return analysis.get_run(db, run_id)


@router.get(
    "/analysis-runs/{run_id}/report",
    response_class=HTMLResponse,
    dependencies=[require("read", ("analysis_run", "run_id"))],
)
def analysis_report(db: Db, run_id: int) -> HTMLResponse:
    return HTMLResponse(to_html(analysis.get_run(db, run_id)))
