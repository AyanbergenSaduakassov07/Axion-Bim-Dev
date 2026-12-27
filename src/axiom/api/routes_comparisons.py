"""API routes for comparisons."""

from __future__ import annotations

from fastapi import APIRouter, Request

from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    CurrentUser,
    authorize,
    requester_id,
    require,
)
from axiom.api.route_dependencies import Db, PageLimit, PageOffset, _page
from axiom.api.schemas import (
    Accepted,
    ChangeOut,
    CompareIn,
    ComparisonOut,
    FindingEventOut,
    IdentityMatchDecision,
    IdentityMatchOut,
)
from axiom.services import (
    browse,
    comparisons,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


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
