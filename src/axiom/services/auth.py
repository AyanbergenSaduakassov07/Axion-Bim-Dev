"""User administration, bearer authentication and security audit logging."""

from sqlalchemy import Engine

from axiom.auth import Role, User, hash_token, new_token
from axiom.repo import auth as repo
from axiom.repo.projects import find_project


def create_user(engine: Engine, name: str) -> int:
    if not 1 <= len(name) <= 80 or "\0" in name:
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


def issue_token(engine: Engine, user_id: int, label: str | None = None) -> str:
    token = new_token()
    with engine.begin() as conn:
        repo.insert_token(conn, user_id, hash_token(token), label)
    return token


def revoke_token(engine: Engine, token_id: int) -> None:
    with engine.begin() as conn:
        repo.revoke_token(conn, token_id)


def user_for_token(engine: Engine, token: str) -> User | None:
    with engine.begin() as conn:
        return repo.user_for_token(conn, hash_token(token))


def set_member(engine: Engine, project_id: int, user_id: int, role: Role) -> None:
    with engine.begin() as conn:
        repo.set_member(conn, project_id, user_id, role)


def remove_member(engine: Engine, project_id: int, user_id: int) -> None:
    with engine.begin() as conn:
        repo.remove_member(conn, project_id, user_id)


def role_in(engine: Engine, user_id: int, project_id: int) -> Role | None:
    with engine.connect() as conn:
        return repo.role_in(conn, user_id, project_id)


def member_project_ids(engine: Engine, user_id: int) -> list[int]:
    with engine.connect() as conn:
        return repo.member_project_ids(conn, user_id)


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
