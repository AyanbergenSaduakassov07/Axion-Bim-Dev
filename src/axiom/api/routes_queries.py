"""API routes for queries."""

from __future__ import annotations

from asyncio import CancelledError, create_task
from contextlib import suppress
from threading import Event

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    CurrentUser,
    authorize,
    require,
)
from axiom.api.route_dependencies import Db, PageLimit, PageOffset, _page
from axiom.api.schemas import (
    CopilotAnswer,
    CopilotQuery,
    CopilotStatus,
    QueryRefusal,
    VocabPack,
)
from axiom.copilot import cancel_event
from axiom.query import QueryResult, ReadQuery
from axiom.services import (
    copilot,
    query,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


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
