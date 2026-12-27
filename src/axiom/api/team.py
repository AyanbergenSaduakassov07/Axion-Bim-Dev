"""Password sign-in, personal tokens and project team administration."""

from collections.abc import Awaitable, Callable
from ipaddress import ip_address, ip_network
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from axiom.api.auth import AUTH_RESPONSES, BearerRoute, CurrentUser, current_user, require
from axiom.api.routes import Db
from axiom.api.schemas import (
    CredentialsIn,
    InviteAccepted,
    InviteCreated,
    InviteOut,
    InvitePreview,
    MemberRoleIn,
    MeOut,
    PasswordChangeIn,
    PersonalTokenCreated,
    PersonalTokenIn,
    PersonalTokenOut,
    ProjectAuditRow,
    ProjectMemberOut,
    SessionOut,
)
from axiom.repo.scope import project_of
from axiom.services import auth


class TeamRoute(APIRoute):
    auth_only = False

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                if self.auth_only and not request.app.state.settings.auth:
                    raise auth.TeamError(404, "auth_off", "Authentication is disabled")
                response = await handler(request)
            except auth.TeamError as error:
                if request.method == "GET" and request.url.path.startswith("/api/v1/invites/"):
                    # P18 middleware records writes and auth denials, so log missing invite reads here.
                    await run_in_threadpool(
                        auth.record,
                        request.app.state.engine,
                        user_id=None,
                        method="GET",
                        path=request.url.path,
                        project_id=None,
                        status=error.status,
                    )
                headers = {"Retry-After": str(error.retry_after)} if error.retry_after is not None else {}
                if error.status == 401:
                    headers["WWW-Authenticate"] = "Bearer"
                response = JSONResponse(
                    {"error": {"code": error.code, "message": str(error)}}, error.status, headers
                )
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


class AuthOnlyRoute(TeamRoute):
    auth_only = True


class AccountRoute(AuthOnlyRoute, BearerRoute):
    pass


class ProjectRoute(TeamRoute, BearerRoute):
    pass


def client_ip(peer: str, forwarded: str, trusted: tuple[str, ...]) -> str:
    """The peer, or the rightmost X-Forwarded-For hop outside trusted proxies (untrusted peer: ignored)."""
    nets = []
    for entry in trusted:
        try:
            nets.append(ip_network(entry, strict=False))
        except ValueError:
            continue

    def is_trusted(host: str) -> bool:
        try:
            return any(ip_address(host) in net for net in nets)
        except ValueError:
            return False

    if not is_trusted(peer):
        return peer
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    return next((h for h in reversed(hops) if not is_trusted(h)), hops[0] if hops else peer)


def request_ip(request: Request) -> str:
    peer = request.client.host if request.client else ""
    return client_ip(
        peer, request.headers.get("x-forwarded-for", ""), request.app.state.settings.trusted_proxies
    )


def _throttle(request: Request) -> tuple[auth.SignInThrottle, str]:
    return request.app.state.sign_in_throttle, request_ip(request)


public = APIRouter(route_class=AuthOnlyRoute)
account = APIRouter(
    route_class=AccountRoute, responses=AUTH_RESPONSES, dependencies=[require("authenticated")]
)
projects = APIRouter(route_class=ProjectRoute, responses=AUTH_RESPONSES)
_member_read = require("read", ("project", "id"))
_project_admin = require("admin", ("project", "id"))
_id = Annotated[int, Path(ge=1, lt=2**63)]
_missing_invite = {404: {"description": "The invite is unknown, used or expired, or authentication is off."}}
_last_owner = {409: {"description": "The project must retain an owner."}}


def _team_project(request: Request, engine: Db, id: _id) -> int:
    if not request.app.state.settings.auth:
        request.state.project_id = project_of(engine, "project", id)
    return id


TeamProject = Annotated[int, Depends(_team_project)]


@public.post(
    "/auth/login",
    response_model=SessionOut,
    responses={
        401: {"description": "Invalid name or password."},
        404: {"description": "Authentication is disabled."},
        429: {
            "description": "Too many sign-in attempts.",
            "headers": {"Retry-After": {"schema": {"type": "integer"}}},
        },
    },
)
async def login(request: Request, engine: Db, body: CredentialsIn) -> dict:
    result = await run_in_threadpool(auth.login, engine, *_throttle(request), body.name, body.password)
    request.state.user = result["user"]
    return result


@public.get("/invites/{code}", response_model=InvitePreview, responses=_missing_invite)
def get_invite(engine: Db, code: str) -> dict:
    return auth.get_invite(engine, code)


@public.post(
    "/invites/{code}/accept",
    response_model=InviteAccepted,
    responses={**_missing_invite, 401: AUTH_RESPONSES[401], 409: {"description": "The name is taken."}},
)
async def accept_invite(request: Request, engine: Db, code: str, body: CredentialsIn | None = None) -> dict:
    await run_in_threadpool(auth.get_invite, engine, code)
    if body is None:
        user = await current_user(request)
        result = await run_in_threadpool(auth.accept_invite, engine, code, user=user)
    else:
        result = await run_in_threadpool(
            auth.accept_invite, engine, code, user=None, name=body.name, password=body.password
        )
    request.state.project_id = result["project_id"]
    request.state.user = result["user"]
    return result


@account.post("/auth/logout", status_code=204)
def logout(request: Request, engine: Db) -> None:
    auth.logout(engine, request.state.bearer_token)


@projects.get("/me", response_model=MeOut, dependencies=[require("authenticated")])
def get_me(user: CurrentUser) -> MeOut:
    if user is None:
        return MeOut(id=None, name="local", auth="off")
    return MeOut(id=user.id, name=user.name, auth="on")


@account.put("/me/password", status_code=204)
def change_password(request: Request, engine: Db, user: CurrentUser, body: PasswordChangeIn) -> None:
    assert user is not None
    throttle, ip = _throttle(request)
    auth.change_password(
        engine,
        user,
        throttle=throttle,
        ip=ip,
        current=body.current,
        new=body.new,
        token=request.state.bearer_token,
    )


PageLimit = Annotated[int | None, Query(ge=1, le=1000)]
PageOffset = Annotated[int, Query(ge=0, le=2**63 - 1001)]


@account.get("/me/tokens", response_model=list[PersonalTokenOut])
def list_tokens(engine: Db, user: CurrentUser, limit: PageLimit = None, offset: PageOffset = 0) -> list[dict]:
    assert user is not None
    return auth.list_tokens(engine, user.id)[offset : None if limit is None else offset + limit]


@account.post("/me/tokens", response_model=PersonalTokenCreated, status_code=201)
def create_token(request: Request, engine: Db, user: CurrentUser, body: PersonalTokenIn) -> dict:
    assert user is not None
    max_days = request.app.state.settings.token_max_days
    return auth.create_token(engine, user.id, body.label, body.days, max_days)


@account.delete("/me/tokens/{id}", status_code=204)
def delete_token(engine: Db, user: CurrentUser, id: _id) -> None:
    assert user is not None
    auth.delete_token(engine, user.id, id)


@projects.get("/projects/{id}/members", response_model=list[ProjectMemberOut], dependencies=[_member_read])
def list_members(
    engine: Db, project_id: TeamProject, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    return auth.list_members(engine, project_id)[offset : None if limit is None else offset + limit]


@projects.put(
    "/projects/{id}/members/{user_id}",
    response_model=ProjectMemberOut,
    dependencies=[_project_admin],
    responses=_last_owner,
)
def put_member(
    engine: Db, project_id: TeamProject, user_id: _id, body: MemberRoleIn, user: CurrentUser
) -> dict:
    # Signed in, this only changes a member's role; strangers join by invite, so ids reveal no names.
    if user is not None and auth.role_in(engine, user_id, project_id) is None:
        raise LookupError("User not found")
    return auth.set_member(engine, project_id, user_id, body.role)


@projects.delete(
    "/projects/{id}/members/{user_id}",
    status_code=204,
    dependencies=[_project_admin],
    responses=_last_owner,
)
def delete_member(engine: Db, project_id: TeamProject, user_id: _id) -> None:
    auth.remove_member(engine, project_id, user_id)


@projects.post(
    "/projects/{id}/invites",
    response_model=InviteCreated,
    status_code=201,
    dependencies=[_project_admin],
)
def create_invite(engine: Db, project_id: TeamProject, user: CurrentUser, body: MemberRoleIn) -> dict:
    return auth.create_invite(engine, project_id, body.role, user.id if user else None)


@projects.get("/projects/{id}/invites", response_model=list[InviteOut], dependencies=[_project_admin])
def list_invites(
    engine: Db, project_id: TeamProject, limit: PageLimit = None, offset: PageOffset = 0
) -> list[dict]:
    return auth.list_invites(engine, project_id)[offset : None if limit is None else offset + limit]


@projects.delete("/projects/{id}/invites/{invite_id}", status_code=204, dependencies=[_project_admin])
def delete_invite(engine: Db, project_id: TeamProject, invite_id: _id) -> None:
    auth.delete_invite(engine, project_id, invite_id)


@projects.get("/projects/{id}/audit-log", response_model=list[ProjectAuditRow], dependencies=[_project_admin])
def project_audit_log(
    engine: Db, project_id: TeamProject, limit: PageLimit = 100, offset: PageOffset = 0
) -> list[dict]:
    return auth.list_audit_log(engine, project_id, limit + offset)[offset:]


router = APIRouter()
router.include_router(public)
router.include_router(account)
router.include_router(projects)
