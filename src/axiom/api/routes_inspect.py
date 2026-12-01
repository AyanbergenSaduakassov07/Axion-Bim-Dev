"""Read-only IFC inspection, domain routes and the project frame aid."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, Response

from axiom import structural
from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.api.routes import Db
from axiom.frame_analysis import WARNING, FrameInputError, FrameResult
from axiom.inspect import Borehole, System
from axiom.services import frame, inspect

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
revision_router = APIRouter(
    prefix="/revisions/{revision_id}",
    route_class=BearerRoute,
    dependencies=[require("read", ("revision", "revision_id"))],
    responses=AUTH_RESPONSES | {404: {"description": "Revision or IFC element not found."}},
)


@revision_router.get("/elements/{global_id}/inspect")
def inspect_element(
    request: Request, response: Response, db: Db, revision_id: int, global_id: str
) -> structural.StructuralInspection:
    """Read direct IFC attributes and relationships for a GlobalId."""
    response.headers["Cache-Control"] = "no-store"
    return structural.inspect_revision_element(
        db, request.app.state.settings.files_dir, revision_id, global_id
    )


@revision_router.get("/systems")
def list_systems(request: Request, response: Response, db: Db, revision_id: int) -> list[System]:
    """List IFC systems and their members."""
    response.headers["Cache-Control"] = "no-store"
    return inspect.list_systems(db, request.app.state.settings.files_dir, revision_id)


@revision_router.get("/geotechnics")
def list_geotechnics(request: Request, response: Response, db: Db, revision_id: int) -> list[Borehole]:
    """List IFC4X3 boreholes and strata with explicit levels in IFC source units."""
    response.headers["Cache-Control"] = "no-store"
    return inspect.list_geotechnics(db, request.app.state.settings.files_dir, revision_id)


@revision_router.get("/structural")
def read_structural(request: Request, response: Response, db: Db, revision_id: int) -> structural.Analysis:
    """Read structural analysis values in their IFC source units."""
    response.headers["Cache-Control"] = "no-store"
    return structural.read_revision(db, request.app.state.settings.files_dir, revision_id)


router.include_router(revision_router)


@router.post(
    "/projects/{project_id}/frame-analysis",
    description=WARNING,
    dependencies=[require("read", ("project", "project_id"))],
    responses={404: {"description": "Project, revision or analysis model not found."}},
)
def run_frame_analysis(
    request: Request,
    response: Response,
    db: Db,
    project_id: Annotated[int, Path(ge=1, lt=2**63)],
    body: frame.FrameFormIn | frame.FrameIfcIn,
) -> FrameResult:
    """Engineering aid, not a code check. Solve one linear-elastic frame without saving it."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return frame.analyze(db, request.app.state.settings.files_dir, project_id, body)
    except FrameInputError as exc:
        raise HTTPException(422, str(exc)) from exc
