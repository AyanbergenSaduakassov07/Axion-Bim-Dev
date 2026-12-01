"""Read-only IFC inspection and domain routes."""

from fastapi import APIRouter, Request, Response

from axiom import structural
from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.api.routes import Db
from axiom.inspect import Borehole, System
from axiom.services import inspect

router = APIRouter(
    prefix="/revisions/{revision_id}",
    route_class=BearerRoute,
    dependencies=[require("read", ("revision", "revision_id"))],
    responses=AUTH_RESPONSES | {404: {"description": "Revision or IFC element not found."}},
)


@router.get("/elements/{global_id}/inspect")
def inspect_element(
    request: Request, response: Response, db: Db, revision_id: int, global_id: str
) -> structural.StructuralInspection:
    """Read direct IFC attributes and relationships for a GlobalId."""
    response.headers["Cache-Control"] = "no-store"
    return structural.inspect_revision_element(
        db, request.app.state.settings.files_dir, revision_id, global_id
    )


@router.get("/systems")
def list_systems(request: Request, response: Response, db: Db, revision_id: int) -> list[System]:
    """List IFC systems and their members."""
    response.headers["Cache-Control"] = "no-store"
    return inspect.list_systems(db, request.app.state.settings.files_dir, revision_id)


@router.get("/geotechnics")
def list_geotechnics(request: Request, response: Response, db: Db, revision_id: int) -> list[Borehole]:
    """List IFC4X3 boreholes and strata with explicit levels in IFC source units."""
    response.headers["Cache-Control"] = "no-store"
    return inspect.list_geotechnics(db, request.app.state.settings.files_dir, revision_id)


@router.get("/structural")
def read_structural(request: Request, response: Response, db: Db, revision_id: int) -> structural.Analysis:
    """Read structural analysis values in their IFC source units."""
    response.headers["Cache-Control"] = "no-store"
    return structural.read_revision(db, request.app.state.settings.files_dir, revision_id)
