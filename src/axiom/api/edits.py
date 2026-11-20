"""REST routes for controlled IFC edit actions."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Request
from pydantic import BaseModel, ConfigDict

from axiom.api.routes import Db
from axiom.edit.operations import Operation
from axiom.extract.snapshot import Scalar
from axiom.services import edits

router = APIRouter()


class EditPreviewOut(BaseModel):
    step_id: int
    global_id: str
    path: str
    before: Scalar
    after: Scalar


class EditActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    model_id: int
    state: Literal["proposed", "approved", "applied", "rejected", "stale", "failed"]
    base_revision_id: int
    result_revision_id: int | None
    preview: EditPreviewOut
    preview_digest: str
    proposed_by: str
    undo_of: int | None
    error_code: str | None
    created_at: datetime
    approved_at: datetime | None
    applied_at: datetime | None


class ApproveIn(BaseModel):
    preview_digest: str


@router.post("/models/{model_id}/edits", response_model=EditActionOut, status_code=201)
def propose_edit(request: Request, db: Db, model_id: int, body: Annotated[Operation, Body()]) -> edits.Action:
    return edits.propose(db, request.app.state.settings.files_dir, model_id, body, proposed_by="user")


@router.get("/models/{model_id}/edits", response_model=list[EditActionOut])
def list_edit_actions(db: Db, model_id: int) -> list[edits.Action]:
    return edits.list_actions(db, model_id)


@router.get("/edits/{action_id}", response_model=EditActionOut)
def get_edit_action(db: Db, action_id: int) -> edits.Action:
    return edits.get(db, action_id)


@router.post("/edits/{action_id}/approve", response_model=EditActionOut)
def approve_edit(db: Db, action_id: int, body: ApproveIn) -> edits.Action:
    return edits.approve(db, action_id, preview_digest=body.preview_digest)


@router.post("/edits/{action_id}/apply", response_model=EditActionOut)
def apply_edit(request: Request, db: Db, action_id: int) -> edits.Action:
    return edits.apply(db, request.app.state.settings.files_dir, action_id)


@router.post("/edits/{action_id}/reject", response_model=EditActionOut)
def reject_edit(db: Db, action_id: int) -> edits.Action:
    return edits.reject(db, action_id)


@router.post("/edits/{action_id}/undo", response_model=EditActionOut, status_code=201)
def undo_edit(db: Db, action_id: int) -> edits.Action:
    return edits.undo(db, action_id, proposed_by="user")
