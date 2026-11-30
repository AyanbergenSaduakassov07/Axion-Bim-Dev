"""COBie handover download for audited revisions."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import Response

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.report.cobie import export_cobie as build_export
from axiom.services import browse

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MEDIA_TYPE = "application/zip"


@router.get(
    "/revisions/{revision_id}/cobie",
    response_class=Response,
    responses={
        200: {
            "content": {
                media_type: {"schema": {"type": "string", "format": "binary"}}
                for media_type in (CSV_MEDIA_TYPE, XLSX_MEDIA_TYPE)
            }
        }
    },
    dependencies=[require("read", ("revision", "revision_id"))],
)
def export_cobie(request: Request, revision_id: int, format: Literal["csv", "xlsx"] = "csv") -> Response:
    """Download the revision's COBie 2.4 tables and completeness summary."""
    state = request.app.state
    if browse.revision_summary(state.engine, revision_id)["latest_audit_id"] is None:
        raise LookupError(f"revision {revision_id} has no audit")
    path = browse.revision_file(state.engine, state.settings.files_dir, revision_id)
    body, _ = build_export(path, format=format)
    media_type, extension = (XLSX_MEDIA_TYPE, "xlsx") if format == "xlsx" else (CSV_MEDIA_TYPE, "zip")
    return Response(
        body,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="axiom-revision-{revision_id}-cobie.{extension}"',
            "Cache-Control": "no-store",
        },
    )
