"""Generate an Annex Д/Е draft IDS in a project's existing library."""

from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.api.schemas import IdsEntry
from axiom.itz import ItzLabels, build_itz, itz_to_ids, load_catalogue
from axiom.services import ids_library

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


class ItzOption(BaseModel):
    id: str
    label: ItzLabels


class ItzCatalogueOut(BaseModel):
    stages: list[ItzOption]
    sections: list[ItzOption]
    object_types: list[ItzOption]


class ItzIn(BaseModel):
    stage: str = Field(max_length=16)
    sections: list[Annotated[str, Field(max_length=16)]] = Field(min_length=1, max_length=16)
    object_type: str = Field(max_length=32)
    name: str | None = Field(default=None, max_length=200)


class ItzSummary(BaseModel):
    spec_count_by_section: dict[str, int]
    sources: tuple[str, ...]


class ItzOut(BaseModel):
    entry: IdsEntry
    summary: ItzSummary


@router.get("/itz/catalogue", dependencies=[require("authenticated")], response_model_exclude_none=True)
def get_itz_catalogue() -> ItzCatalogueOut:
    catalogue = load_catalogue()
    return ItzCatalogueOut(
        stages=[ItzOption(id=key, label=label) for key, label in catalogue.stages.items()],
        sections=[ItzOption(id=key, label=label) for key, label in catalogue.sections.items()],
        object_types=[ItzOption(id=key, label=label) for key, label in catalogue.object_types.items()],
    )


@router.post(
    "/projects/{project_id}/itz",
    status_code=201,
    dependencies=[require("write", ("project", "project_id"))],
)
def create_project_itz(request: Request, project_id: int, body: ItzIn) -> ItzOut:
    try:
        spec = build_itz(body.stage, body.sections, body.object_type)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    state = request.app.state
    entry = ids_library.add(
        state.engine,
        state.settings,
        project_id,
        BytesIO(itz_to_ids(spec)),
        filename=f"ИТЗ {spec.stage} (draft).ids",
        name=body.name or "",
    )
    return ItzOut(
        entry=IdsEntry.model_validate(entry),
        summary=ItzSummary(spec_count_by_section=spec.section_counts, sources=spec.sources),
    )
