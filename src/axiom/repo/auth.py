"""Credential, membership and audit log storage."""

from typing import cast

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.sqlite import insert as upsert

from axiom.auth import Role, User
from axiom.repo.tables import api_tokens, audit_log, project_members, users


def create_user(conn: Connection, name: str) -> int | None:
    stmt = upsert(users).values(name=name).on_conflict_do_nothing(index_elements=[users.c.name])
    return conn.execute(stmt.returning(users.c.id)).scalar_one_or_none()


def user_id_for_name(conn: Connection, name: str) -> int | None:
    return conn.execute(select(users.c.id).where(users.c.name == name)).scalar_one_or_none()


def insert_token(conn: Connection, user_id: int, token_sha256: str, label: str | None) -> None:
    conn.execute(api_tokens.insert().values(user_id=user_id, token_sha256=token_sha256, label=label))


def revoke_token(conn: Connection, token_id: int) -> None:
    tokens = api_tokens.c
    conn.execute(
        api_tokens.update()
        .where(tokens.id == token_id, tokens.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


def user_for_token(conn: Connection, token_sha256: str) -> User | None:
    tokens = api_tokens.c
    enabled_user = select(users.c.id).where(users.c.id == tokens.user_id, users.c.disabled_at.is_(None))
    # Check validity and touch the token in one statement so a concurrent revoke cannot race the check.
    stmt = (
        api_tokens.update()
        .where(tokens.token_sha256 == token_sha256, tokens.revoked_at.is_(None), enabled_user.exists())
        .values(last_used_at=func.now())
        .returning(tokens.user_id)
    )
    user_id = conn.execute(stmt).scalar_one_or_none()
    if user_id is None:
        return None
    row = conn.execute(select(users.c.id, users.c.name).where(users.c.id == user_id)).one()
    return User(id=row.id, name=row.name)


def set_member(conn: Connection, project_id: int, user_id: int, role: Role) -> None:
    members = project_members.c
    stmt = upsert(project_members).values(project_id=project_id, user_id=user_id, role=role)
    conn.execute(
        stmt.on_conflict_do_update(index_elements=[members.project_id, members.user_id], set_={"role": role})
    )


def remove_member(conn: Connection, project_id: int, user_id: int) -> None:
    members = project_members.c
    conn.execute(project_members.delete().where(members.project_id == project_id, members.user_id == user_id))


def role_in(conn: Connection, user_id: int, project_id: int) -> Role | None:
    members = project_members.c
    stmt = select(members.role).where(members.user_id == user_id, members.project_id == project_id)
    return cast("Role | None", conn.execute(stmt).scalar_one_or_none())


def member_project_ids(conn: Connection, user_id: int) -> list[int]:
    members = project_members.c
    stmt = select(members.project_id).where(members.user_id == user_id).order_by(members.project_id)
    return list(conn.execute(stmt).scalars())


def record(
    conn: Connection,
    *,
    user_id: int | None,
    method: str,
    path: str,
    project_id: int | None,
    status: int,
    action: str | None = None,
    detail: str | None = None,
) -> None:
    conn.execute(
        audit_log.insert().values(
            user_id=user_id,
            method=method,
            path=path,
            project_id=project_id,
            status=status,
            action=action,
            detail=detail,
        )
    )


def list_audit_log(conn: Connection, project_id: int | None = None, limit: int = 100) -> list[dict]:
    stmt = select(audit_log).order_by(audit_log.c.id.desc()).limit(limit)
    if project_id is not None:
        stmt = stmt.where(audit_log.c.project_id == project_id)
    return [dict(row) for row in conn.execute(stmt).mappings()]
