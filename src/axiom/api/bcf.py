"""REST route: import a BCF 2.1 / 3.0 zip into a model's issues (P23 T12)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, require
from axiom.api.routes import Db, may_approve
from axiom.report.bcf_import import MAX_UPLOAD_BYTES
from axiom.services import bcf_import, issues
from axiom.services.uploads import TooLargeError

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


class BcfUnmatched(BaseModel):
    topic: str
    ifc_guid: str


class BcfUnknownStatus(BaseModel):
    topic: str
    status: str


class BcfImported(BaseModel):
    version: str
    topics: int
    created: int
    updated: int
    comments_added: int
    unmatched_elements: list[BcfUnmatched]
    unknown_status: list[BcfUnknownStatus]


@router.post(
    "/models/{model_id}/issues/bcf",
    response_model=BcfImported,
    dependencies=[require("write", ("model", "model_id"))],
)
def import_bcf(
    request: Request,
    db: Db,
    user: CurrentUser,
    model_id: int,
    file: Annotated[UploadFile, File()],
    *,
    author: Annotated[str | None, Form(max_length=120)] = None,
) -> dict:
    """Topics become issues, comments history; a topic Axiom exported updates its issue. Nothing dropped."""
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise TooLargeError("BCF file too large")
    try:
        return bcf_import.import_bcf(
            db,
            model_id,
            data,
            user.name if user else author or None,
            may_waive=may_approve(request),
            mark_imported=user is not None,
        )
    except issues.WaiverForbidden as e:
        raise HTTPException(403, str(e)) from e
