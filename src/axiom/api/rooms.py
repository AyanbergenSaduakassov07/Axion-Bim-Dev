"""Room programme checks for stored revisions."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, field_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.jobs import isolated
from axiom.rooms import RoomResult, parse_programme
from axiom.schedules import (
    InvalidSchedulePDF,
    InvalidScheduleWorkbook,
    ScheduleKind,
    ScheduleResult,
    parse_schedule,
)
from axiom.services import browse
from axiom.services.uploads import TooLargeError

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)
MAX_PROGRAMME_BYTES = 256 * 1024
MAX_SCHEDULE_XLSX_BYTES = 2 * 1024 * 1024
MAX_SCHEDULE_PDF_BYTES = 5 * 1024 * 1024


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
    return isolated.call("axiom.jobs.tasks:rooms", path, rows)


class ScheduleIn(BaseModel):
    kind: ScheduleKind
    schedule_csv: str = Field(
        max_length=MAX_PROGRAMME_BYTES,
        description=(
            "Delimited schedule text (max 256 KiB in UTF-8). Quantities use ifc_class,type,unit,quantity."
        ),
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
    return _check_revision_schedule(request, revision_id, body.kind, rows)


@router.post(
    "/revisions/{revision_id}/schedule-check/xlsx",
    dependencies=[require("read", ("revision", "revision_id"))],
    responses={400: {"description": "Invalid XLSX workbook."}, 413: {"description": "Upload exceeds 2 MiB."}},
)
def check_schedule_xlsx(
    request: Request,
    revision_id: int,
    kind: Annotated[ScheduleKind, Form()],
    file: Annotated[UploadFile, File(description="XLSX schedule workbook (first worksheet, max 2 MiB).")],
) -> list[ScheduleResult]:
    """Cross-check the first worksheet of an XLSX schedule against the model (G-12)."""
    data = file.file.read(MAX_SCHEDULE_XLSX_BYTES + 1)
    if len(data) > MAX_SCHEDULE_XLSX_BYTES:
        raise TooLargeError("XLSX schedule exceeds 2 MiB")
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    try:
        return isolated.call("axiom.jobs.tasks:xlsx_schedule", path, kind, data)
    except InvalidScheduleWorkbook as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post(
    "/revisions/{revision_id}/schedule-check/pdf",
    dependencies=[require("read", ("revision", "revision_id"))],
    responses={400: {"description": "Invalid PDF."}, 413: {"description": "Upload exceeds 5 MiB."}},
)
def check_schedule_pdf(
    request: Request,
    revision_id: int,
    kind: Annotated[ScheduleKind, Form()],
    file: Annotated[UploadFile, File(description="Vector PDF schedule with a text layer (max 5 MiB).")],
) -> list[ScheduleResult]:
    """Cross-check tables from a PDF schedule against the model (G-12)."""
    data = file.file.read(MAX_SCHEDULE_PDF_BYTES + 1)
    if len(data) > MAX_SCHEDULE_PDF_BYTES:
        raise TooLargeError("PDF schedule exceeds 5 MiB")
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    try:
        return isolated.call("axiom.jobs.tasks:pdf_schedule", path, kind, data)
    except InvalidSchedulePDF as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _check_revision_schedule(
    request: Request, revision_id: int, kind: ScheduleKind, rows: list[dict]
) -> list[ScheduleResult]:
    state = request.app.state
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    return isolated.call("axiom.jobs.tasks:schedule", path, kind, rows)
