"""Model declarations and geometric indicators for a stored revision."""

import ifcopenshell
from fastapi import APIRouter, Request

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.passport import Passport, read_passport
from axiom.services import browse, standards
from axiom.tep import TepItem, measure_tep

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get("/revisions/{revision_id}/passport", dependencies=[require("read", ("revision", "revision_id"))])
def revision_passport(request: Request, revision_id: int) -> Passport:
    """Read the declarations in the revision's IFC."""
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    building_use = standards.building_use_for_revision(state.engine, revision_id)
    return read_passport(ifcopenshell.open(path), building_use=building_use)


@router.get("/revisions/{revision_id}/tep", dependencies=[require("read", ("revision", "revision_id"))])
def revision_tep(request: Request, revision_id: int) -> list[TepItem]:
    """Compare the revision's declarations with Axiom's geometric measurements."""
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    building_use = standards.building_use_for_revision(state.engine, revision_id)
    return measure_tep(ifcopenshell.open(path), building_use=building_use)
