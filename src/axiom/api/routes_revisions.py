"""API routes for revisions."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response

from axiom.api.auth import (
    AUTH_RESPONSES,
    BearerRoute,
    authorize,
    requester_id,
    require,
)
from axiom.api.route_dependencies import MAX_PAGE, Db, PageLimit, PageOffset, _page
from axiom.api.schemas import (
    Accepted,
    AuditOut,
    ComparisonOut,
    ElementPage,
    QuantitiesOut,
    RevisionSummary,
    SpatialTree,
)
from axiom.extract.snapshot import Element
from axiom.jobs.cancellation import JobNotFound
from axiom.jobs.contracts import JobOut
from axiom.quantities import GROUPS, QuantityDelta, QuantityRow
from axiom.quantities.export import to_csv, to_xlsx
from axiom.report import XLSX_MEDIA_TYPE
from axiom.services import (
    browse,
    jobs,
    quantities,
    uploads,
)

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get("/jobs/{job_id}", response_model=JobOut, dependencies=[require("read", ("job", "job_id"))])
def get_job(db: Db, job_id: int) -> dict:
    job = jobs.get_job(db, job_id)
    if job is None:
        raise JobNotFound(f"job {job_id} not found")
    return job


@router.get(
    "/revisions/{revision_id}",
    response_model=RevisionSummary,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def revision_summary(db: Db, revision_id: int) -> dict:
    return browse.revision_summary(db, revision_id)


@router.get(
    "/revisions/{revision_id}/file",
    response_class=FileResponse,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def revision_file(request: Request, revision_id: int) -> FileResponse:
    s = request.app.state
    path = browse.revision_file(s.engine, s.settings.files_dir, revision_id)
    cache_control = "no-store" if s.settings.auth else "private, max-age=31536000, immutable"
    return FileResponse(
        path,
        media_type="application/x-step",
        filename=f"revision-{revision_id}.ifc",
        headers={"cache-control": cache_control},
    )


@router.get(
    "/revisions/{revision_id}/tree",
    response_model=SpatialTree,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def spatial_tree(db: Db, revision_id: int) -> dict:
    """Spatial structure + every element's container, for the explorer tree (no IFC processing)."""
    return browse.spatial_tree(db, revision_id)


@router.get(
    "/revisions/{revision_id}/elements",
    response_model=ElementPage,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_elements(
    db: Db,
    revision_id: int,
    *,
    ifc_class: str | None = None,
    storey: str | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    filters = {"ifc_class": ifc_class, "storey": storey, "search": search}
    return browse.elements_page(db, revision_id, filters, limit, offset)


@router.get(
    "/revisions/{revision_id}/elements/{global_id}",
    response_model=Element,
    dependencies=[require("read", ("revision", "revision_id"))],
)
def get_element(db: Db, revision_id: int, global_id: str) -> Element:
    return browse.get_element(db, revision_id, global_id)


@router.get(
    "/revisions/{revision_id}/audits",
    response_model=list[AuditOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_audits(db: Db, revision_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.list_audits(db, revision_id), limit, offset)


@router.post(
    "/revisions/{revision_id}/audits",
    response_model=Accepted,
    status_code=202,
    dependencies=[require("write", ("revision", "revision_id"))],
)
def reaudit_revision(request: Request, revision_id: int) -> dict:
    """Audit the stored revision again, e.g. after a standards pack changed. Poll the job for the result."""
    s = request.app.state
    job_id = uploads.reaudit(
        s.engine, revision_id, kinds=s.kinds, user_id=requester_id(request), settings=s.settings
    )
    s.wake()
    return {"job_id": job_id}


QUANTITY_EXPORT_CONTENT = {
    "text/csv": {},
    XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}},
}
PropertyName = Annotated[str | None, Query(pattern=r"\S", description="Required when by=property.")]


def _quantity_rows(
    request: Request,
    db: Db,
    revision_id: int,
    by: str,
    against: int | None,
    *,
    pset: str | None,
    prop: str | None,
) -> tuple[tuple[QuantityRow, ...], tuple[QuantityDelta, ...]]:
    if by not in GROUPS:
        raise ValueError(f"unknown grouping {by!r}; use one of {', '.join(GROUPS)}")
    if by == "property" and (pset is None or prop is None):
        raise HTTPException(422, "pset and prop are required when by=property")
    if against is not None:
        authorize(request, ("revision", against))
    browse.revision_summary(db, revision_id)  # 404 for an unknown revision
    files = request.app.state.settings.files_dir
    rows = quantities.report(db, revision_id, by, files_dir=files, pset=pset, prop=prop)
    deltas = (
        quantities.delta(db, against, revision_id, by, files_dir=files, pset=pset, prop=prop)
        if against is not None
        else ()
    )
    return rows, deltas


def _quantity_download(
    rows: tuple[QuantityRow, ...],
    deltas: tuple[QuantityDelta, ...],
    revision_id: int,
    by: str,
    fmt: Literal["csv", "xlsx"],
) -> Response:
    body, media_type = (
        (to_xlsx(rows, deltas), XLSX_MEDIA_TYPE)
        if fmt == "xlsx"
        else (to_csv(rows, deltas), "text/csv; charset=utf-8")
    )
    name = f"axiom-quantities-r{revision_id}-by-{by}.{fmt}"
    return Response(
        body, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@router.get(
    "/revisions/{revision_id}/quantities",
    response_model=QuantitiesOut,
    responses={200: {"content": QUANTITY_EXPORT_CONTENT}},
    dependencies=[require("read", ("revision", "revision_id"))],
)
def get_quantities(
    request: Request,
    db: Db,
    revision_id: int,
    *,
    by: str = "class",
    against: int | None = None,
    pset: PropertyName = None,
    prop: PropertyName = None,
    fmt: Annotated[Literal["json", "csv", "xlsx"], Query(alias="format")] = "json",
) -> QuantitiesOut | Response:
    """Qto totals (method=qto), plus geometry volumes cached by a geometry audit (method=geometry)."""
    rows, deltas = _quantity_rows(request, db, revision_id, by, against, pset=pset, prop=prop)
    if fmt == "json":
        return QuantitiesOut(rows=rows, delta=deltas)
    return _quantity_download(rows, deltas, revision_id, by, fmt)


@router.get(
    "/revisions/{revision_id}/quantities/export",
    response_class=Response,
    responses={200: {"content": QUANTITY_EXPORT_CONTENT}},
    dependencies=[require("read", ("revision", "revision_id"))],
)
def export_quantities(
    request: Request,
    db: Db,
    revision_id: int,
    *,
    by: str = "class",
    against: int | None = None,
    pset: PropertyName = None,
    prop: PropertyName = None,
    format: Literal["csv", "xlsx"] = "csv",
) -> Response:
    """Download the grouped quantity results, including units and any revision deltas."""
    rows, deltas = _quantity_rows(request, db, revision_id, by, against, pset=pset, prop=prop)
    return _quantity_download(rows, deltas, revision_id, by, format)


@router.get(
    "/revisions/{revision_id}/comparisons",
    response_model=list[ComparisonOut],
    dependencies=[require("read", ("revision", "revision_id"))],
)
def list_comparisons(db: Db, revision_id: int, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    return _page(browse.list_comparisons(db, revision_id), limit, offset)
