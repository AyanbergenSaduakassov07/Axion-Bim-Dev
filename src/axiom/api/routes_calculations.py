"""REST routes for the project calculation register."""

from datetime import datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, File, HTTPException, Path, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, require
from axiom.api.routes import Db, may_approve
from axiom.services import calculations

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)

PROJECT = ("project", "project_id")
COLLECTION = "/projects/{project_id}/calculations"
ITEM = COLLECTION + "/{id}"
ProjectId = Annotated[int, Path(ge=1, lt=2**63)]
CalculationId = Annotated[int, Path(alias="id", ge=1, lt=2**63)]
Discipline = Literal["structural", "geotechnical", "mep", "civil", "other"]
ReviewStatus = Literal["draft", "checked", "approved"]
GlobalId = Annotated[str, Field(min_length=22, max_length=22)]
NonBlank = Annotated[str, Field(min_length=1)]


class RegisterModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CalculationResult(RegisterModel):
    name: NonBlank
    value: int | FiniteFloat | str
    unit: str


class CalculationIn(RegisterModel):
    title: NonBlank
    discipline: Discipline
    method: NonBlank
    clause: str = ""
    element_global_ids: list[GlobalId] = Field(default_factory=list)
    results_json: list[CalculationResult] = Field(default_factory=list)


class CalculationPatch(RegisterModel):
    title: NonBlank | None = None
    discipline: Discipline | None = None
    method: NonBlank | None = None
    clause: str | None = None
    element_global_ids: list[GlobalId] | None = None
    results_json: list[CalculationResult] | None = None
    status: ReviewStatus | None = None

    @model_validator(mode="after")
    def validate_patch(self) -> Self:
        fields = self.model_fields_set
        if any(getattr(self, field) is None for field in fields):
            raise ValueError("calculation fields cannot be null")
        if "status" in fields and len(fields) > 1:
            raise ValueError("submit review transitions separately from edits")
        return self


class CalculationFileOut(BaseModel):
    id: int
    calculation_id: int
    filename: str
    sha256: str
    size_bytes: int
    created_at: datetime


class CalculationOut(CalculationIn):
    id: int
    project_id: int
    clause_source: Literal["engineer_entered", "pending_source"]
    status: ReviewStatus
    created_by: int | None
    checked_by: int | None
    approved_by: int | None
    created_at: datetime
    updated_at: datetime
    checked_at: datetime | None
    approved_at: datetime | None
    files: list[CalculationFileOut]


@router.get(COLLECTION, response_model=list[CalculationOut], dependencies=[require("read", PROJECT)])
def list_calculations(db: Db, project_id: ProjectId) -> list[dict]:
    return calculations.list_calculations(db, project_id)


@router.post(
    COLLECTION, response_model=CalculationOut, status_code=201, dependencies=[require("write", PROJECT)]
)
def create_calculation(db: Db, project_id: ProjectId, body: CalculationIn, user: CurrentUser) -> dict:
    return calculations.create(db, project_id, user.id if user else None, body.model_dump())


@router.get(ITEM, response_model=CalculationOut, dependencies=[require("read", PROJECT)])
def get_calculation(db: Db, project_id: ProjectId, calculation_id: CalculationId) -> dict:
    return calculations.get(db, project_id, calculation_id)


@router.patch(
    ITEM,
    response_model=CalculationOut,
    dependencies=[require("write", PROJECT)],
    responses={409: {"description": "The requested review transition is not allowed."}},
)
def update_calculation(
    request: Request,
    db: Db,
    project_id: ProjectId,
    calculation_id: CalculationId,
    *,
    body: CalculationPatch,
    user: CurrentUser,
) -> dict:
    try:
        return calculations.update(
            db,
            project_id,
            calculation_id,
            user.id if user else None,
            body.model_dump(exclude_unset=True),
            may_approve=may_approve(request),
        )
    except calculations.ReviewForbidden as exc:
        raise HTTPException(403, str(exc)) from exc
    except calculations.ReviewConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete(ITEM, status_code=204, dependencies=[require("write", PROJECT)])
def delete_calculation(
    request: Request, db: Db, project_id: ProjectId, calculation_id: CalculationId
) -> None:
    try:
        calculations.remove(db, project_id, calculation_id, may_approve=may_approve(request))
    except calculations.ReviewForbidden as exc:
        raise HTTPException(403, str(exc)) from exc


@router.post(
    ITEM + "/files",
    response_model=CalculationFileOut,
    status_code=201,
    dependencies=[require("write", PROJECT)],
    responses={413: {"description": "The file exceeds the attachment size limit."}},
)
def upload_calculation_file(
    request: Request,
    db: Db,
    project_id: ProjectId,
    calculation_id: CalculationId,
    *,
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
) -> dict:
    try:
        return calculations.attach(
            db,
            request.app.state.settings,
            project_id,
            calculation_id,
            user.id if user else None,
            src=file.file,
            filename=file.filename or "",
            may_approve=may_approve(request),
        )
    except calculations.ReviewForbidden as exc:
        raise HTTPException(403, str(exc)) from exc


@router.get(
    "/revisions/{revision_id}/elements/{global_id}/calculations",
    response_model=list[CalculationOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_element_calculations(db: Db, revision_id: int, global_id: str) -> list[dict]:
    return calculations.for_element(db, revision_id, global_id)
