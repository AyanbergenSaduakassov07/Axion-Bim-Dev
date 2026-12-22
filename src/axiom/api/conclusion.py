"""Advisory expert-conclusion pre-check (Order 225)."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import Response

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.conclusion import Conclusion, render_html, render_markdown
from axiom.services import conclusion

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get("/audits/{audit_id}/conclusion", dependencies=[require("read", ("audit", "audit_id"))])
def audit_conclusion(request: Request, audit_id: int) -> Conclusion:
    """Pre-check report in the shape of an expert conclusion. Advisory; the gate ignores it."""
    return conclusion.for_audit(request.app.state.engine, audit_id)


@router.get(
    "/audits/{audit_id}/conclusion/export",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}, "text/html": {}}}},
    dependencies=[require("read", ("audit", "audit_id"))],
)
def export_conclusion(request: Request, audit_id: int, format: Literal["md", "html"] = "md") -> Response:
    """Download the conclusion as Russian Markdown or HTML."""
    result = conclusion.for_audit(request.app.state.engine, audit_id)
    body, media_type = (
        (render_html(result), "text/html") if format == "html" else (render_markdown(result), "text/markdown")
    )
    return Response(
        body,
        media_type=f"{media_type}; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="axiom-audit-{audit_id}-precheck-note.{format}"',
            "Cache-Control": "no-store",
        },
    )
