"""Bearer authentication and project authorization for the API."""

from collections.abc import Awaitable, Callable
from contextlib import aclosing
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.params import Depends as Dependency
from fastapi.responses import Response
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.formparsers import MultiPartException, MultiPartParser, parse_options_header

from axiom.auth import Action, Role, User, allows
from axiom.jobs import isolated
from axiom.repo import auth as auth_repo
from axiom.repo import projects as project_repo
from axiom.repo.scope import ScopeKind, project_of
from axiom.services import auth, browse, projects

_bearer = HTTPBearer(auto_error=False)
RouteAction = Action | Literal["authenticated"]
AUTH_RESPONSES = {
    401: {
        "description": "A valid bearer token is required.",
        "headers": {"WWW-Authenticate": {"schema": {"type": "string", "example": "Bearer"}}},
    },
    403: {"description": "The project role does not allow this action."},
}


async def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> User | None:
    if not request.app.state.settings.auth:
        return None
    if hasattr(request.state, "user"):
        return request.state.user
    if credentials is None:
        credentials = await _bearer(request)
    if credentials is not None:
        user = await run_in_threadpool(
            auth.user_for_token,
            request.app.state.engine,
            credentials.credentials,
            request.app.state.settings.token_max_days,
        )
        if user is not None:
            request.state.user = user
            request.state.bearer_token = credentials.credentials
            return user
    raise HTTPException(401, "valid bearer token required", headers={"WWW-Authenticate": "Bearer"})


class _SpoolParser(MultiPartParser):
    directory: Path

    def on_headers_finished(self) -> None:
        super().on_headers_finished()
        upload = self._current_part.file
        if upload is not None:
            # Starlette creates the default spool here, before writing any part bytes.
            self._files_to_close_on_error.pop().close()
            spool = SpooledTemporaryFile(max_size=self.spool_max_size, dir=self.directory)  # noqa: SIM115
            self._files_to_close_on_error.append(spool)
            upload.file = spool


class BearerRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            # FastAPI parses request bodies before solving dependencies.
            user = await current_user(request)
            token = isolated.requester.set(user.id if user is not None else None)
            try:
                media_type, _ = parse_options_header(request.headers.get("content-type"))
                if media_type != b"multipart/form-data":
                    return await handler(request)
                try:
                    async with aclosing(request.stream()) as stream:
                        parser = _SpoolParser(request.headers, stream)
                        parser.directory = request.app.state.settings.spool_dir
                        request._form = await parser.parse()
                except MultiPartException as exc:
                    raise HTTPException(400, exc.message) from exc
                try:
                    return await handler(request)
                finally:
                    await request.close()
            finally:
                isolated.requester.reset(token)

        return handle


def requester_id(request: Request) -> int | None:
    """Id of the signed-in user making this request (None when sign-in is off)."""
    user = getattr(request.state, "user", None)
    return user.id if user is not None else None


CurrentUser = Annotated[User | None, Depends(current_user)]


def require(action: RouteAction, *path_resources: tuple[ScopeKind, str]) -> Dependency:
    def check_access(request: Request, user: CurrentUser) -> None:
        request.state.action = action
        if not path_resources:
            return
        if user is None:
            request.state.audit_resources = path_resources
            return
        try:
            resources = tuple((kind, int(request.path_params[param])) for kind, param in path_resources)
        except ValueError as e:
            raise HTTPException(422, "invalid resource ID") from e
        authorize(request, *resources)

    return Depends(check_access)


def download_project_id(request: Request) -> int | None:
    project_id = getattr(request.state, "project_id", None)
    resources = getattr(request.state, "audit_resources", ())
    if project_id is None and resources:
        kind, param = resources[0]
        try:
            return project_of(request.app.state.engine, kind, int(request.path_params[param]))
        except (LookupError, ValueError):
            return None
    return project_id


def authorize(request: Request, *resources: tuple[ScopeKind, int]) -> Role:
    """Check typed resource references from the path, query or request body."""
    user = getattr(request.state, "user", None)
    if user is None:
        return "owner"
    engine = request.app.state.engine
    project_id = getattr(request.state, "project_id", None)
    for kind, resource_id in resources:
        owner_id = project_of(engine, kind, resource_id)
        if project_id is not None and owner_id != project_id:
            raise LookupError("resource not found")
        project_id = owner_id
        request.state.project_id = project_id
    role = auth.role_in(engine, user.id, project_id)
    if role is None:
        raise LookupError("resource not found")
    if not allows(role, request.state.action):
        raise HTTPException(403, "project role does not allow this action")
    return role


def visible_projects(request: Request, user: User | None) -> list[dict]:
    engine = request.app.state.engine
    rows = browse.list_projects(engine)
    if user is None:
        return [{**row, "role": "owner"} for row in rows]
    visible_ids = set(auth.member_project_ids(engine, user.id))
    return [
        {**row, "role": auth.role_in(engine, user.id, row["id"])} for row in rows if row["id"] in visible_ids
    ]


def create_project_for_user(request: Request, name: str, user: User | None) -> dict:
    engine = request.app.state.engine
    if user is None:
        project_id = projects.create_project(engine, name)
    else:
        with engine.begin() as conn:
            project_id = project_repo.insert_project(conn, name)
            auth_repo.set_member(conn, project_id, user.id, "owner")
    request.state.project_id = project_id
    return next({**row, "role": "owner"} for row in browse.list_projects(engine) if row["id"] == project_id)
