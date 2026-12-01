"""REST routes for project pages (P24/T9)."""

from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, model_validator

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, require
from axiom.api.routes import Db
from axiom.services import pages

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)

PROJECT = ("project", "project_id")
COLLECTION = "/projects/{project_id}/pages"
ITEM = COLLECTION + "/{id}"
ProjectId = Annotated[int, Path(ge=1, lt=2**63)]
PageId = Annotated[int, Path(alias="id", ge=1, lt=2**63)]
Title = Annotated[str, Field(min_length=1, max_length=200)]
Body = Annotated[str, Field(max_length=200_000)]


class PageModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class PageIn(PageModel):
    title: Title
    body: Body = ""
    parent_id: int | None = None


class PagePatch(PageModel):
    title: Title | None = None
    body: Body | None = None
    parent_id: int | None = None

    @model_validator(mode="after")
    def no_null_text(self) -> Self:
        if any(getattr(self, f) is None for f in self.model_fields_set & {"title", "body"}):
            raise ValueError("title and body cannot be null")
        return self


class PageOut(BaseModel):
    id: int
    project_id: int
    parent_id: int | None
    title: str
    body: str
    created_by: int | None
    updated_by: int | None
    created_at: datetime
    updated_at: datetime


def _bad_parent(exc: ValueError) -> HTTPException:
    return HTTPException(422, str(exc))


@router.get(COLLECTION, response_model=list[PageOut], dependencies=[require("read", PROJECT)])
def list_pages(db: Db, project_id: ProjectId) -> list[dict]:
    return pages.list_pages(db, project_id)


@router.post(COLLECTION, response_model=PageOut, status_code=201, dependencies=[require("write", PROJECT)])
def create_page(db: Db, project_id: ProjectId, body: PageIn, user: CurrentUser) -> dict:
    try:
        return pages.create(db, project_id, user.id if user else None, body.model_dump())
    except ValueError as exc:
        raise _bad_parent(exc) from exc


@router.get(ITEM, response_model=PageOut, dependencies=[require("read", PROJECT)])
def get_page(db: Db, project_id: ProjectId, page_id: PageId) -> dict:
    return pages.get(db, project_id, page_id)


@router.patch(ITEM, response_model=PageOut, dependencies=[require("write", PROJECT)])
def update_page(db: Db, project_id: ProjectId, page_id: PageId, body: PagePatch, user: CurrentUser) -> dict:
    try:
        return pages.update(
            db, project_id, page_id, user.id if user else None, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise _bad_parent(exc) from exc


@router.delete(ITEM, status_code=204, dependencies=[require("write", PROJECT)])
def delete_page(db: Db, project_id: ProjectId, page_id: PageId) -> None:
    pages.remove(db, project_id, page_id)
