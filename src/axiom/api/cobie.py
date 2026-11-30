"""COBie handover download for audited revisions."""

from fastapi import APIRouter, Request
from fastapi.responses import Response

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.report.cobie import export_cobie as build_archive
from axiom.services import browse

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get(
    "/revisions/{revision_id}/cobie",
    response_class=Response,
    responses={200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}},
    dependencies=[require("read", ("revision", "revision_id"))],
)
def export_cobie(request: Request, revision_id: int) -> Response:
    """Download the revision's COBie 2.4 tables and completeness summary."""
    state = request.app.state
    if browse.revision_summary(state.engine, revision_id)["latest_audit_id"] is None:
        raise LookupError(f"revision {revision_id} has no audit")
    body, _ = build_archive(browse.revision_file(state.engine, state.settings.files_dir, revision_id))
    return Response(
        body,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="axiom-revision-{revision_id}-cobie.zip"',
            "Cache-Control": "no-store",
        },
    )
