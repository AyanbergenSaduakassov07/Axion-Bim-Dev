"""FastAPI app factory. Routes call services only; IFC work runs in the job runner (D-06, D-18)."""

from __future__ import annotations

import logging
import shutil
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from axiom import __version__
from axiom.api.analysis import router as analysis_router
from axiom.api.auth import current_user, download_project_id, requester_id, require
from axiom.api.bcf import router as bcf_router
from axiom.api.clash import router as clash_router
from axiom.api.cobie import router as cobie_router
from axiom.api.conclusion import router as conclusion_router
from axiom.api.delivery_plan import router as delivery_plan_router
from axiom.api.edits import router as edits_router
from axiom.api.itz import router as itz_router
from axiom.api.passport import router as passport_router
from axiom.api.precheck import router as precheck_router
from axiom.api.rooms import router as rooms_router
from axiom.api.routes import router
from axiom.api.routes_calculations import router as calculations_router
from axiom.api.routes_inspect import router as inspect_router
from axiom.api.routes_pages import router as pages_router
from axiom.api.team import request_ip
from axiom.api.team import router as team_router
from axiom.config import DEFAULT_HOSTS, Settings, load_settings
from axiom.edit.writer import PreconditionError, UnsupportedEdit
from axiom.jobs import Runner, isolated
from axiom.jobs.cancellation import JobAlreadyStarted, JobNotFound, cancel
from axiom.jobs.contracts import JobOut
from axiom.jobs.isolated import RETRY_AFTER_S, IsolatedError
from axiom.jobs.messages import LIMIT_MESSAGES
from axiom.query import QueryError, QueryRefused
from axiom.repo.auth import backfill_token_expiry
from axiom.repo.db import get_engine, migrate
from axiom.repo.edits import UnknownEdit
from axiom.repo.revisions import AmbiguousGlobalId
from axiom.services import auth, jobs
from axiom.services.analysis import NotABeam
from axiom.services.certificates import ConceptNotCertifiable, GateUndecided
from axiom.services.concepts import ConceptConflict
from axiom.services.copilot import CopilotBusyError, CopilotForbiddenError, CopilotUnavailableError
from axiom.services.edits import EditConflict
from axiom.services.jobs import JobLimitError
from axiom.services.store_check import check_store
from axiom.services.uploads import (
    InsufficientDiskError,
    InvalidUpload,
    QuotaExceededError,
    TooLargeError,
    UploadRevisionNotFound,
)

log = logging.getLogger(__name__)
ANONYMOUS_AUDIT_LIMIT = 20  # audit rows without a signed-in user, per client IP and window
ANONYMOUS_AUDIT_CEILING = 200  # and for all IPs together
ANONYMOUS_AUDIT_WINDOW_S = 60.0
ISOLATED_STATUS = {"internal_error": 500, "busy": 503, "timeout": 504, "insufficient_disk_space": 507}


class AnonymousAuditThrottle:
    """Caps the audit rows anyone can create without a token; the next row says how many were dropped."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self.clock, self.start, self.dropped, self.warned = clock, clock(), 0, False
        self.counts: Counter[str] = Counter()  # at most CEILING keys: only written rows add one

    def admit(self, ip: str) -> tuple[bool, str | None]:
        """(write a row, its detail). Called from the event loop only, so it needs no lock."""
        now = self.clock()
        if now - self.start >= ANONYMOUS_AUDIT_WINDOW_S:
            self.start, self.counts, self.warned = now, Counter(), False
        if self.counts[ip] >= ANONYMOUS_AUDIT_LIMIT or self.counts.total() >= ANONYMOUS_AUDIT_CEILING:
            self.dropped += 1
            if not self.warned:
                log.warning("anonymous audit cap reached (client %s): dropping rows", ip)
                self.warned = True
            return False, None
        self.counts[ip] += 1
        detail = f"{self.dropped} anonymous responses not logged" if self.dropped else None
        self.dropped = 0
        return True, detail


def _throttled(path: str, status: int) -> bool:
    """User-less rows are capped, except successful sign-ins and the failures SignInThrottle bounds."""
    if path == "/api/v1/auth/login":
        return not (status < 400 or status == 401)
    return not (status < 400 and path.startswith("/api/v1/invites/") and path.endswith("/accept"))


def create_app(
    settings: Settings | None = None,
    *,
    kinds: dict[str, str] = jobs.KINDS,
    poll_s: float = 1.0,
    run_jobs: bool = True,
) -> FastAPI:
    settings = settings or load_settings()
    if not settings.auth and set(settings.allowed_hosts).difference(DEFAULT_HOSTS):
        raise ValueError("AXIOM_AUTH must be enabled for non-loopback AXIOM_ALLOWED_HOSTS")
    engine = get_engine(settings.db_url)
    isolated.configure(settings)
    runner = Runner(engine, settings, kinds)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _prepare_upload_dirs(settings)
        migrate(engine)
        with engine.begin() as conn:
            backfill_token_expiry(conn, settings.token_max_days)
        result = check_store(engine, settings.files_dir)
        app.state.store_missing = len(result["missing"])
        if app.state.store_missing:
            log.warning("Store is missing %d IFC file(s)", app.state.store_missing)
        if run_jobs:
            runner.start(poll_s)
        yield
        runner.stop()

    docs_settings = {"redoc_url": None, "swagger_ui_oauth2_redirect_url": None} if settings.auth else {}
    app = FastAPI(title="Axiom BIM", version=__version__, lifespan=lifespan, **docs_settings)
    app.state.engine, app.state.settings, app.state.kinds = engine, settings, kinds
    app.state.sign_in_throttle = auth.SignInThrottle()

    @app.get("/api/v1/livez")
    def livez() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health", dependencies=[Depends(current_user)])
    def health() -> dict[str, str | int]:
        return {"status": "ok", "store_missing": app.state.store_missing, **jobs.failure_counts(engine)}

    def enqueue(kind: str, payload: dict, user_id: int | None = None) -> int:
        job_id = jobs.enqueue(
            engine,
            kind,
            payload,
            kinds=kinds,
            user_id=user_id,
            max_active=settings.max_user_jobs,
            max_per_hour=settings.max_user_uploads_per_hour,
        )
        runner.wake()
        return job_id

    @app.post(
        "/api/v1/jobs/{job_id}/cancel",
        response_model=JobOut,
        dependencies=[require("write", ("job", "job_id"))],
    )
    def cancel_job(request: Request, job_id: int) -> dict:
        return cancel(engine, settings, job_id, requester_id(request))

    app.state.enqueue, app.state.wake = enqueue, runner.wake
    _install_error_handlers(app)
    _install_origin_guard(app, frozenset(settings.allowed_hosts))
    _install_audit_log(app)
    app.include_router(router, prefix="/api/v1")
    app.include_router(precheck_router, prefix="/api/v1")
    app.include_router(conclusion_router, prefix="/api/v1")
    app.include_router(edits_router, prefix="/api/v1")
    app.include_router(bcf_router, prefix="/api/v1")
    app.include_router(clash_router, prefix="/api/v1")
    app.include_router(cobie_router, prefix="/api/v1")
    app.include_router(passport_router, prefix="/api/v1")
    app.include_router(rooms_router, prefix="/api/v1")
    app.include_router(delivery_plan_router, prefix="/api/v1")
    app.include_router(analysis_router, prefix="/api/v1")
    app.include_router(team_router, prefix="/api/v1")
    app.include_router(calculations_router, prefix="/api/v1")
    app.include_router(inspect_router, prefix="/api/v1")
    app.include_router(pages_router, prefix="/api/v1")
    app.include_router(itz_router, prefix="/api/v1")
    return app


def _prepare_upload_dirs(settings: Settings) -> None:
    required = 2 * settings.max_upload_mb * 1024**2
    for directory in (settings.spool_dir, settings.files_dir):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(directory).free < required:
            raise RuntimeError(f"Insufficient disk space for uploads in {directory}; need {required} bytes")


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _hostname(value: str | None, *, url: bool = False) -> str | None:
    """Lower-cased host of a Host header (`h:port`) or an Origin URL; None when absent or malformed."""
    try:
        return urlsplit(value if url else f"//{value}").hostname if value else None
    except ValueError:
        return None


def _install_origin_guard(app: FastAPI, hosts: frozenset[str]) -> None:
    """The Host allowlist stops DNS rebinding and the Origin check stops cross-site writes."""

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if _hostname(request.headers.get("host")) not in hosts:
            return _error(400, "invalid_host", "host not allowed; set AXIOM_ALLOWED_HOSTS")
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin and _hostname(origin, url=True) not in hosts:
            return _error(403, "cross_origin_write", "cross-origin writes are not allowed")
        return await call_next(request)


def _install_audit_log(app: FastAPI) -> None:
    anonymous = AnonymousAuditThrottle()

    @app.middleware("http")
    async def audit(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        status = 500
        download = False
        try:
            response = await call_next(request)
            status = response.status_code
            disposition = response.headers.get("content-disposition", "")
            download = disposition.split(";", 1)[0].strip().lower() == "attachment"
            return response
        finally:
            if download or request.method != "GET" or status in {401, 403}:
                user = getattr(request.state, "user", None)
                write, detail = True, None
                userless = app.state.settings.auth and user is None
                if userless and _throttled(request.url.path, status):
                    write, detail = anonymous.admit(request_ip(request))
                project_id = (
                    await run_in_threadpool(download_project_id, request)
                    if download and write
                    else getattr(request.state, "project_id", None)
                )
                if write:
                    await run_in_threadpool(
                        auth.record,
                        app.state.engine,
                        user_id=user.id if user else None,
                        method=request.method,
                        path=request.url.path,
                        project_id=project_id,
                        status=status,
                        action="download" if download else getattr(request.state, "action", None),
                        detail=detail,
                    )


def _error(status: int, code: str, message: str, **details: object) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **details}}, status_code=status)


def _install_error_handlers(app: FastAPI) -> None:
    """Every error is {error: {code, message}}; messages never carry paths or tracebacks."""

    @app.exception_handler(IsolatedError)
    async def isolated_failed(_: Request, e: IsolatedError) -> JSONResponse:
        response = _error(ISOLATED_STATUS.get(e.code, 422), e.code, str(e))
        if e.code == "busy":
            response.headers["Retry-After"] = str(RETRY_AFTER_S)
        return response

    @app.exception_handler(NotABeam)
    async def not_a_beam(_: Request, e: NotABeam) -> JSONResponse:
        return _error(422, "not_a_beam", str(e))

    @app.exception_handler(AmbiguousGlobalId)
    async def ambiguous_global_id(_: Request, e: AmbiguousGlobalId) -> JSONResponse:
        return _error(409, "ambiguous_global_id", str(e))

    @app.exception_handler(JobAlreadyStarted)
    async def job_started(_: Request, e: JobAlreadyStarted) -> JSONResponse:
        return _error(409, "job_already_started", str(e))

    @app.exception_handler(JobNotFound)
    async def job_not_found(_: Request, e: JobNotFound) -> JSONResponse:
        return _error(404, "not_found", str(e))

    @app.exception_handler(UploadRevisionNotFound)
    async def missing_upload_revision(_: Request, e: UploadRevisionNotFound) -> JSONResponse:
        return _error(404, "not_found", str(e))

    @app.exception_handler(InvalidUpload)
    async def invalid_upload(_: Request, e: InvalidUpload) -> JSONResponse:
        return _error(400, "invalid_request", str(e))

    @app.exception_handler(UnknownEdit)
    async def unknown_edit(_: Request, e: UnknownEdit) -> JSONResponse:
        return _error(404, "not_found", str(e.args[0]) if e.args else "not found")

    @app.exception_handler(LookupError)
    async def not_found(request: Request, e: LookupError) -> JSONResponse:
        # KeyError/IndexError are programming errors; other LookupError subclasses keep the legacy 404.
        if isinstance(e, KeyError | IndexError):
            return await internal(request, e)
        return _error(404, "not_found", str(e.args[0]) if e.args else "not found")

    @app.exception_handler(QuotaExceededError)
    async def quota_exceeded(_: Request, e: QuotaExceededError) -> JSONResponse:
        return _error(413, "quota_exceeded", str(e))

    @app.exception_handler(InsufficientDiskError)
    async def insufficient_disk(_: Request, e: InsufficientDiskError) -> JSONResponse:
        return _error(507, "insufficient_disk_space", str(e))

    @app.exception_handler(TooLargeError)
    async def too_large(_: Request, e: TooLargeError) -> JSONResponse:
        return _error(413, "payload_too_large", str(e))

    @app.exception_handler(CopilotBusyError)
    async def copilot_busy(_: Request, e: CopilotBusyError) -> JSONResponse:
        return _error(429, "copilot_busy", str(e))

    @app.exception_handler(CopilotUnavailableError)
    async def copilot_unavailable(_: Request, e: CopilotUnavailableError) -> JSONResponse:
        return _error(503, "copilot_unavailable", str(e))

    @app.exception_handler(CopilotForbiddenError)
    async def copilot_forbidden(_: Request, e: CopilotForbiddenError) -> JSONResponse:
        return _error(403, "copilot_forbidden", str(e))

    @app.exception_handler(QueryError)
    async def invalid_query(_: Request, e: QueryError) -> JSONResponse:
        return _error(422, "query_error", str(e))

    @app.exception_handler(QueryRefused)
    async def query_refused(_: Request, e: QueryRefused) -> JSONResponse:
        return _error(409, "query_refused", str(e), unverified=e.unverified)

    @app.exception_handler(PreconditionError)
    async def edit_precondition(_: Request, e: PreconditionError) -> JSONResponse:
        return _error(422, "edit_precondition", str(e))

    @app.exception_handler(UnsupportedEdit)
    async def edit_unsupported(_: Request, e: UnsupportedEdit) -> JSONResponse:
        return _error(422, "edit_unsupported", str(e))

    @app.exception_handler(EditConflict)
    async def edit_conflict(_: Request, e: EditConflict) -> JSONResponse:
        return _error(409, e.code, str(e))

    @app.exception_handler(IntegrityError)
    async def integrity_conflict(_: Request, e: IntegrityError) -> JSONResponse:
        log.info("integrity conflict: %s", e.orig)  # SQL stays in the log, not in the response
        return _error(409, "conflict", "a record with this name already exists")

    @app.exception_handler(ConceptConflict)
    async def concept_conflict(_: Request, e: ConceptConflict) -> JSONResponse:
        return _error(409, "concept_conflict", str(e))

    @app.exception_handler(ConceptNotCertifiable)
    async def concept_not_certifiable(_: Request, e: ConceptNotCertifiable) -> JSONResponse:
        return _error(409, "concept_not_certifiable", str(e))

    @app.exception_handler(JobLimitError)
    async def job_limit(_: Request, e: JobLimitError) -> JSONResponse:
        message = " ".join(template.format(limit=e.limit) for template in LIMIT_MESSAGES[e.code])
        return _error(429, e.code, message)

    @app.exception_handler(GateUndecided)
    async def gate_undecided(_: Request, e: GateUndecided) -> JSONResponse:
        return _error(409, "gate_undecided", str(e))

    @app.exception_handler(ValueError)
    async def invalid(_: Request, e: ValueError) -> JSONResponse:
        return _error(400, "invalid_request", str(e))

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, e: RequestValidationError) -> JSONResponse:
        fields = ", ".join(".".join(str(p) for p in err["loc"]) for err in e.errors())
        return _error(422, "validation_error", f"invalid or missing: {fields}")

    @app.exception_handler(HTTPException)
    async def http(_: Request, e: HTTPException) -> JSONResponse:
        code = {401: "unauthenticated", 403: "forbidden"}.get(e.status_code, f"http_{e.status_code}")
        response = _error(e.status_code, code, str(e.detail))
        if e.headers:
            response.headers.update(e.headers)
        return response

    @app.exception_handler(Exception)
    async def internal(_: Request, e: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=e)
        return _error(500, "internal_error", "internal error; see the server log")
