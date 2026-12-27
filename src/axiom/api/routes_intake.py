"""API routes for intake."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile

from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    authorize,
    requester_id,
    require,
)
from axiom.api.route_dependencies import Db, PageLimit, PageOffset, _page
from axiom.api.schemas import (
    Accepted,
    DefaultIn,
    IdsDiff,
    IdsEntry,
    IdsOut,
    LoinOut,
    NameIn,
    PackOut,
    RevisionOut,
    StandardsIn,
    StandardsOut,
    UploadStage,
)
from axiom.services import (
    browse,
    ids_library,
    standards,
    uploads,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get(
    "/models/{model_id}/revisions",
    response_model=list[RevisionOut],
    dependencies=[require("read", ("model", "model_id"))],
)
def list_revisions(db: Db, model_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return [
        {**r, "blocked": None if r["decision"] is None else r["decision"] == "rejected"}
        for r in _page(browse.list_revisions(db, model_id), limit, offset)
    ]


@router.post(
    "/models/{model_id}/revisions",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("model", "model_id"))],
)
def upload_revision(
    request: Request,
    model_id: int,
    *,
    file: Annotated[UploadFile, File()],
    stage: Annotated[UploadStage, Form()],
    suitability: Annotated[str | None, Form(max_length=64)] = None,
    revision_code: Annotated[str | None, Form(max_length=64)] = None,
    ids_hash: Annotated[str | None, Form()] = None,
    geometry: Annotated[bool, Form()] = False,
) -> dict:
    s = request.app.state
    job_id = uploads.accept_revision(
        s.engine, s.settings, model_id, file.file, file.filename or "",
        stage=stage, suitability=suitability, revision_code=revision_code,
        ids_hash=ids_hash, geometry=geometry, kinds=s.kinds, user_id=requester_id(request),
    )  # fmt: skip
    s.wake()
    return {"job_id": job_id}


@router.get(
    "/projects/{project_id}/ids",
    response_model=list[IdsEntry],
    dependencies=[require("read", ("project", "project_id"))],
)
def list_project_ids(db: Db, project_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(ids_library.list_entries(db, project_id), limit, offset)


@router.post(
    "/projects/{project_id}/ids",
    response_model=IdsEntry,
    status_code=201,
    dependencies=[require("write", ("project", "project_id"))],
)
def add_project_ids(
    request: Request,
    db: Db,
    project_id: int,
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form(max_length=200)] = "",
) -> dict:
    settings = request.app.state.settings
    return ids_library.add(db, settings, project_id, file.file, filename=file.filename or "", name=name)


@router.put(
    "/projects/{project_id}/ids/{entry_id}/default",
    response_model=list[IdsEntry],
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def set_default_ids(db: Db, project_id: int, entry_id: int, body: DefaultIn) -> list[dict]:
    return ids_library.set_default(db, project_id, entry_id, body.is_default)


@router.get(
    "/projects/{project_id}/ids/{entry_id}/diff",
    response_model=IdsDiff,
    dependencies=[require("read", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def diff_project_ids(request: Request, db: Db, project_id: int, entry_id: int, against: int) -> dict:
    """Specifications added, removed or changed going from library entry `against` to `entry_id`."""
    authorize(request, ("ids_entry", against))
    return ids_library.diff(db, request.app.state.settings, project_id, entry_id, against)


@router.patch(
    "/projects/{project_id}/ids/{entry_id}",
    response_model=IdsEntry,
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def rename_project_ids(db: Db, project_id: int, entry_id: int, body: NameIn) -> dict:
    return ids_library.rename(db, project_id, entry_id, body.name)


@router.delete(
    "/projects/{project_id}/ids/{entry_id}",
    status_code=204,
    dependencies=[require("write", ("project", "project_id"), ("ids_entry", "entry_id"))],
)
def delete_project_ids(db: Db, project_id: int, entry_id: int) -> None:
    ids_library.remove(db, project_id, entry_id)


@router.get("/standards/packs", response_model=list[PackOut], dependencies=[require("authenticated")])
def list_standards_packs(limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(standards.catalog(), limit, offset)


@router.get(
    "/standards/packs/{pack_id}/loin", response_model=LoinOut, dependencies=[require("authenticated")]
)
def get_pack_loin(pack_id: str) -> dict:
    return standards.loin(pack_id)


@router.get(
    "/projects/{project_id}/standards",
    response_model=StandardsOut,
    dependencies=[require("read", ("project", "project_id"))],
)
def get_project_standards(db: Db, project_id: int) -> dict:
    return standards.get_selection(db, project_id)


@router.put(
    "/projects/{project_id}/standards",
    response_model=StandardsOut,
    dependencies=[require("write", ("project", "project_id"))],
)
def set_project_standards(db: Db, project_id: int, body: StandardsIn) -> dict:
    fields = body.model_fields_set
    return standards.set_selection(
        db,
        project_id,
        body.jurisdiction,
        body.object_type,
        building_use_update={"building_use": body.building_use} if "building_use" in fields else None,
        update_packs=fields != {"building_use"},
    )


@router.post("/ids", response_model=IdsOut, status_code=201, dependencies=[require("authenticated")])
def upload_ids(request: Request, file: Annotated[UploadFile, File()]) -> dict:
    return {"ids_hash": uploads.accept_ids(request.app.state.settings, file.file, file.filename or "")}
