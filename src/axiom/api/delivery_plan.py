"""Stateless project delivery-plan check."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.delivery_plan import PlanResult
from axiom.services import browse

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
MAX_PLAN_BYTES = 256 * 1024


class DeliveryPlanIn(BaseModel):
    plan_csv: str = Field(max_length=MAX_PLAN_BYTES, description="TIDP/MIDP CSV (max 256 KiB in UTF-8).")
    suitability_order: list[Annotated[str, Field(max_length=16)]] = Field(
        default=[], max_length=64, description="The BEP's suitability codes, lowest first (optional)."
    )

    @field_validator("plan_csv")
    @classmethod
    def check_size(cls, text: str) -> str:
        if len(text.encode("utf-8")) > MAX_PLAN_BYTES:
            raise ValueError("plan_csv exceeds 256 KiB")
        return text

    @field_validator("suitability_order")
    @classmethod
    def check_order(cls, codes: list[str]) -> list[str]:
        codes = [code.strip() for code in codes]
        if any(not code for code in codes):
            raise ValueError("suitability_order has an empty code")
        if len({code.casefold() for code in codes}) != len(codes):
            raise ValueError("suitability_order repeats a code")
        return codes


@router.post(
    "/projects/{project_id}/delivery-plan-check", dependencies=[require("read", ("project", "project_id"))]
)
def check_delivery_plan(request: Request, project_id: int, body: DeliveryPlanIn) -> list[PlanResult]:
    """Compare a TIDP/MIDP CSV with the project's latest model revisions."""
    try:
        return browse.delivery_plan_check(
            request.app.state.engine, project_id, body.plan_csv, tuple(body.suitability_order)
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
