"""Stateless project delivery-plan check."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.delivery_plan import PlanResult
from axiom.services import browse

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
MAX_PLAN_BYTES = 256 * 1024


class DeliveryPlanIn(BaseModel):
    plan_csv: str = Field(max_length=MAX_PLAN_BYTES, description="TIDP/MIDP CSV (max 256 KiB in UTF-8).")

    @field_validator("plan_csv")
    @classmethod
    def check_size(cls, text: str) -> str:
        if len(text.encode("utf-8")) > MAX_PLAN_BYTES:
            raise ValueError("plan_csv exceeds 256 KiB")
        return text


@router.post(
    "/projects/{project_id}/delivery-plan-check", dependencies=[require("read", ("project", "project_id"))]
)
def check_delivery_plan(request: Request, project_id: int, body: DeliveryPlanIn) -> list[PlanResult]:
    """Compare a TIDP/MIDP CSV with the project's latest model revisions."""
    try:
        return browse.delivery_plan_check(request.app.state.engine, project_id, body.plan_csv)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
