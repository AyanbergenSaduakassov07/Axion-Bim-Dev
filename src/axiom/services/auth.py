"""User administration, bearer authentication and security audit logging."""

import unicodedata
from base64 import b64encode
from collections import OrderedDict, deque
from datetime import UTC, datetime, timedelta
from math import ceil
from threading import Lock
from time import monotonic

from sqlalchemy import Connection, Engine

from axiom.auth import (
    SESSION_WINDOW,
    Role,
    User,
    hash_password,
    hash_token,
    new_invite_code,
    new_token,
    validate_password,
    verify_password,
)
from axiom.repo import auth as repo
from axiom.repo.db import write_transaction
from axiom.repo.projects import find_project

_DUMMY_HASH = "scrypt$32768$8$1$" + b64encode(bytes(16)).decode() + "$" + b64encode(bytes(64)).decode()
_FAILURE_WINDOW = 15 * 60


class TeamError(ValueError):
    def __init__(self, status: int, code: str, message: str, *, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


class SignInThrottle:
    def __init__(self) -> None:
        self.lock = Lock()
        self._failures: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def check(self, keys: tuple[tuple[str, str], ...]) -> None:
        now = monotonic()
        cutoff = now - _FAILURE_WINDOW
        while self._failures and next(iter(self._failures.values()))[-1] <= cutoff:
            self._failures.popitem(last=False)
        retry_after = 0
        for key, limit in zip(keys, (5, 50, 20), strict=True):
            failures = self._failures.get(key)
            if not failures:
                continue
            while failures and failures[0] <= cutoff:
                failures.popleft()
            if len(failures) >= limit:
                retry_after = max(retry_after, ceil(failures[0] + _FAILURE_WINDOW - now))
        if retry_after:
            raise TeamError(429, "too_many_attempts", "Too many sign-in attempts", retry_after=retry_after)

    def reserve(self, keys: tuple[tuple[str, str], ...]) -> float:
        """Check the limits and count this attempt as a failure up front, so parallel attempts cannot exceed
        them while the slow password hash runs outside the lock; `release` undoes it on success."""
        with self.lock:
            self.check(keys)
            now = monotonic()
            for key in keys:
                self._failures.setdefault(key, deque()).append(now)
                self._failures.move_to_end(key)
            return now

    def release(self, keys: tuple[tuple[str, str], ...], stamp: float) -> None:
        with self.lock:
            for key in keys:
                failures = self._failures.get(key)
                if failures and stamp in failures:
                    failures.remove(stamp)
                    if not failures:
                        del self._failures[key]  # check() prunes by peeking at non-empty deques


def _valid_name(name: str) -> bool:
    return 1 <= len(name) <= 80 and "\0" not in name and not any("\ud800" <= c <= "\udfff" for c in name)


def create_user(engine: Engine, name: str) -> int:
    if not _valid_name(name):
        raise ValueError("User name must be 1–80 characters and contain no NUL bytes")
    with engine.begin() as conn:
        user_id = repo.create_user(conn, name)
        if user_id is None:
            raise ValueError("User name already exists")
        return user_id


def user_id_for_name(engine: Engine, name: str) -> int | None:
    with engine.connect() as conn:
        return repo.user_id_for_name(conn, name)


def project_id_for_name(engine: Engine, name: str) -> int | None:
    with engine.connect() as conn:
        return find_project(conn, name)


def issue_token(engine: Engine, user_id: int, label: str | None = None, *, max_days: int) -> str:
    token = new_token()
    with engine.begin() as conn:
        repo.insert_token(conn, user_id, hash_token(token), label, max_days=max_days)
    return token


def revoke_token(engine: Engine, token_id: int) -> None:
    with engine.begin() as conn:
        repo.revoke_token(conn, token_id)


def user_for_token(engine: Engine, token: str, max_days: int) -> User | None:
    with engine.begin() as conn:
        return repo.user_for_token(conn, hash_token(token), max_days)


def _invalid_credentials() -> TeamError:
    return TeamError(401, "invalid_credentials", "Invalid name or password")


def _norm(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip().casefold()[:81]


def _keys(name: str, ip: str) -> tuple[tuple[str, str], ...]:
    """Name+IP bounds one attacker against one account; the name-only budget is a higher fence so a
    stranger cannot lock a user out of every IP with a handful of guesses."""
    n = _norm(name)
    return (("name+ip", f"{n}\0{ip}"), ("name", n), ("ip", ip))


def login(engine: Engine, throttle: SignInThrottle, ip: str, name: str, password: str) -> dict:
    keys = _keys(name, ip)
    stamp = throttle.reserve(keys)
    with engine.connect() as conn:
        row = repo.password_user(conn, name) if _valid_name(name) else None
    stored_hash = row.password_hash if row else None
    valid_password = verify_password(password, stored_hash or _DUMMY_HASH)
    if row is not None and stored_hash and valid_password:
        token, now = new_token(), datetime.now(UTC)
        with engine.begin() as conn:
            issued = repo.insert_login_session(conn, row.id, stored_hash, hash_token(token), now)
        if issued:
            throttle.release(keys, stamp)
            return {"token": token, "expires_at": now + SESSION_WINDOW, "user": User(row.id, name)}
    raise _invalid_credentials()


def _hash_new_password(name: str, password: str) -> str:
    try:
        validate_password(name, password)
    except ValueError as error:
        raise TeamError(422, "validation_error", str(error)) from error
    return hash_password(password)


def set_password(engine: Engine, user_id: int, name: str, password: str) -> None:
    password_hash = _hash_new_password(name, password)
    with engine.begin() as conn:
        if not repo.set_password(conn, user_id, password_hash):
            raise LookupError("User not found")


def change_password(
    engine: Engine, user: User, *, throttle: SignInThrottle, ip: str, current: str, new: str, token: str
) -> None:
    keys = _keys(user.name, ip)
    stamp = throttle.reserve(keys)  # a stolen token must not allow unlimited guesses of the current password
    with engine.connect() as conn:
        row = repo.password_user(conn, user.name)
    stored_hash = row.password_hash if row else None
    if not verify_password(current, stored_hash or _DUMMY_HASH) or not stored_hash:
        raise _invalid_credentials()
    throttle.release(keys, stamp)
    replacement = _hash_new_password(user.name, new)
    with engine.begin() as conn:
        if not repo.set_password(
            conn, user.id, replacement, previous_hash=stored_hash, keep_token_sha256=hash_token(token)
        ):
            raise _invalid_credentials()


def logout(engine: Engine, token: str) -> None:
    with engine.begin() as conn:
        repo.revoke_presenting_token(conn, hash_token(token))


def list_tokens(engine: Engine, user_id: int) -> list[dict]:
    with engine.connect() as conn:
        return repo.list_tokens(conn, user_id)


def create_token(engine: Engine, user_id: int, label: str, days: int | None, max_days: int = 90) -> dict:
    """Every API token expires: `days` defaults to, and may not exceed, `max_days` (AXIOM_TOKEN_MAX_DAYS)."""
    if days is not None and days > max_days:
        raise TeamError(422, "validation_error", f"Token lifetime may not exceed {max_days} days")
    token, now = new_token(), datetime.now(UTC)
    expires_at = now + timedelta(days=days or max_days)
    with engine.begin() as conn:
        token_id = repo.insert_token(
            conn, user_id, hash_token(token), label, expires_at=expires_at, created_at=now
        )
    return {"id": token_id, "token": token, "expires_at": expires_at}


def delete_token(engine: Engine, user_id: int, token_id: int) -> None:
    with engine.begin() as conn:
        if not repo.revoke_token(conn, token_id, user_id):
            raise LookupError("Token not found")


def _last_owner() -> TeamError:
    return TeamError(409, "last_owner", "The project must retain an owner")


def list_members(engine: Engine, project_id: int) -> list[dict]:
    with engine.connect() as conn:
        return repo.list_members(conn, project_id)


def set_member(engine: Engine, project_id: int, user_id: int, role: Role) -> dict:
    with write_transaction(engine) as conn:
        if not repo.user_exists(conn, user_id):
            raise LookupError("User not found")
        if not repo.set_member(conn, project_id, user_id, role):
            raise _last_owner()
        if role != "owner":
            repo.delete_invites_by(conn, project_id, user_id, datetime.now(UTC))
        (member,) = repo.list_members(conn, project_id, user_id)
        return member


def remove_member(engine: Engine, project_id: int, user_id: int) -> None:
    with write_transaction(engine) as conn:
        if not repo.remove_member(conn, project_id, user_id):
            raise _last_owner()
        repo.delete_invites_by(conn, project_id, user_id, datetime.now(UTC))


def role_in(engine: Engine, user_id: int, project_id: int) -> Role | None:
    with engine.connect() as conn:
        return repo.role_in(conn, user_id, project_id)


def member_project_ids(engine: Engine, user_id: int) -> list[int]:
    with engine.connect() as conn:
        return repo.member_project_ids(conn, user_id)


def create_invite(engine: Engine, project_id: int, role: Role, created_by: int | None) -> dict:
    code, now = new_invite_code(), datetime.now(UTC)
    expires_at = now + timedelta(days=7)
    with write_transaction(engine) as conn:
        # The route's admin check ran before this transaction; a demotion may have happened since.
        if created_by is not None and repo.role_in(conn, created_by, project_id) != "owner":
            raise TeamError(403, "forbidden", "Only a project owner can create invites")
        invite_id = repo.create_invite(
            conn, project_id, role, hash_token(code), created_by=created_by, now=now, expires_at=expires_at
        )
    return {"id": invite_id, "code": code, "expires_at": expires_at}


def list_invites(engine: Engine, project_id: int) -> list[dict]:
    with engine.connect() as conn:
        return repo.list_invites(conn, project_id, datetime.now(UTC))


def delete_invite(engine: Engine, project_id: int, invite_id: int) -> None:
    with engine.begin() as conn:
        repo.delete_invite(conn, project_id, invite_id, datetime.now(UTC))


def _invite_not_found() -> TeamError:
    return TeamError(404, "invite_not_found", "Invite not found")


def get_invite(engine: Engine, code: str) -> dict:
    with engine.connect() as conn:
        row = repo.get_invite(conn, hash_token(code), datetime.now(UTC))
    if row is None:
        raise _invite_not_found()
    return dict(row._mapping)


def _invited_user(conn: Connection, name: str, password_hash: str) -> User:
    user_id = repo.create_user(conn, name, password_hash)
    if user_id is None:
        raise TeamError(409, "name_taken", "User name already exists")
    return User(user_id, name)


def accept_invite(
    engine: Engine, code: str, *, user: User | None, name: str = "", password: str = ""
) -> dict:
    password_hash = None
    if user is None:
        if not _valid_name(name):
            raise TeamError(
                422, "validation_error", "User name must be 1–80 characters and contain no NUL bytes"
            )
        password_hash = _hash_new_password(name, password)
    now, token = datetime.now(UTC), new_token()
    expires_at = now + SESSION_WINDOW
    with engine.begin() as conn:
        invite = repo.claim_invite(conn, hash_token(code), now)
        if invite is None:
            raise _invite_not_found()
        if user is None:
            assert password_hash is not None
            user = _invited_user(conn, name, password_hash)
        elif not repo.user_exists(conn, user.id, enabled=True):
            raise _invalid_credentials()
        repo.accept_membership(conn, invite.project_id, user.id, invite.role, invite.id)
        repo.insert_token(
            conn, user.id, hash_token(token), None, kind="session", expires_at=expires_at, created_at=now
        )
    return {"token": token, "expires_at": expires_at, "user": user, "project_id": invite.project_id}


def record(
    engine: Engine,
    *,
    user_id: int | None,
    method: str,
    path: str,
    project_id: int | None,
    status: int,
    action: str | None = None,
    detail: str | None = None,
) -> None:
    if path.startswith("/api/v1/invites/"):
        suffix = "/accept" if path.endswith("/accept") else ""
        path = "/api/v1/invites/{code}" + suffix
    with engine.begin() as conn:
        repo.record(
            conn,
            user_id=user_id,
            method=method,
            path=path,
            project_id=project_id,
            status=status,
            action=action,
            detail=detail,
        )


def list_audit_log(engine: Engine, project_id: int | None = None, limit: int = 100) -> list[dict]:
    with engine.connect() as conn:
        return repo.list_audit_log(conn, project_id, limit)


def export_audit_log(
    engine: Engine, project_id: int | None = None, since: datetime | None = None
) -> list[dict]:
    with engine.connect() as conn:
        return repo.export_audit_log(conn, project_id, since)
