"""Room programme checks for stored revisions."""

import ifcopenshell
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.rooms import RoomResult, check_programme, parse_programme
from axiom.schedules import ScheduleKind, ScheduleResult, check_schedule, parse_schedule
from axiom.services import browse

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
MAX_PROGRAMME_BYTES = 256 * 1024


class RoomsIn(BaseModel):
    programme_csv: str = Field(
        max_length=MAX_PROGRAMME_BYTES, description="Room programme CSV (max 256 KiB in UTF-8)."
    )

    @field_validator("programme_csv")
    @classmethod
    def check_size(cls, text: str) -> str:
        if len(text.encode("utf-8")) > MAX_PROGRAMME_BYTES:
            raise ValueError("programme_csv exceeds 256 KiB")
        return text


@router.post("/revisions/{revision_id}/rooms", dependencies=[require("read", ("revision", "revision_id"))])
def check_rooms(request: Request, revision_id: int, body: RoomsIn) -> list[RoomResult]:
    """Check a room programme against the revision's IFC spaces."""
    try:
        rows = parse_programme(body.programme_csv)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    return check_programme(ifcopenshell.open(path), rows)


class ScheduleIn(BaseModel):
    kind: ScheduleKind
    schedule_csv: str = Field(
        max_length=MAX_PROGRAMME_BYTES,
        description="Schedule CSV (max 256 KiB in UTF-8). Quantities use ifc_class,type,unit,quantity.",
    )

    @field_validator("schedule_csv")
    @classmethod
    def check_size(cls, text: str) -> str:
        if len(text.encode("utf-8")) > MAX_PROGRAMME_BYTES:
            raise ValueError("schedule_csv exceeds 256 KiB")
        return text


@router.post(
    "/revisions/{revision_id}/schedule-check", dependencies=[require("read", ("revision", "revision_id"))]
)
def check_schedule_rows(request: Request, revision_id: int, body: ScheduleIn) -> list[ScheduleResult]:
    """Cross-check rooms, door and window counts, or quantities against the model (G-12)."""
    try:
        rows = parse_schedule(body.kind, body.schedule_csv)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    return check_schedule(ifcopenshell.open(path), body.kind, rows)
