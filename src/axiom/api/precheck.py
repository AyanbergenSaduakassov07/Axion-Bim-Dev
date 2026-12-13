"""Advisory evidence for pre-submission review."""

from fastapi import APIRouter, Request

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, require
from axiom.i18n import Lang
from axiom.services import precheck

router = APIRouter(route_class=BearerRoute, responses=AUTH_RESPONSES)


@router.get("/audits/{audit_id}/precheck", dependencies=[require("read", ("audit", "audit_id"))])
def audit_precheck(request: Request, audit_id: int, lang: Lang = "en") -> precheck.PreCheck:
    """Four advisory checks for Gosexpertiza pre-submission review."""
    return precheck.for_api(request.app.state.engine, audit_id, lang)
