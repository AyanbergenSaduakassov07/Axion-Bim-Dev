"""Credential, membership and audit log storage."""

from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import Connection, Row, func, literal, or_, select
from sqlalchemy.dialects.sqlite import insert as upsert
from sqlalchemy.sql.elements import ColumnElement

from axiom.auth import SESSION_LIFETIME, SESSION_WINDOW, Role, TokenKind, User
from axiom.repo.audit_chain import entry_digest
from axiom.repo.tables import api_tokens, audit_log, invites, project_members, projects, users

_CHAIN_LOCK = 0x61786D6C6F67  # advisory lock key of the audit hash chain ("axmlog")


def create_user(conn: Connection, name: str, password_hash: str | None = None) -> int | None:
    stmt = upsert(users).values(name=name, password_hash=password_hash)
    stmt = stmt.on_conflict_do_nothing(index_elements=[users.c.name])
    return conn.execute(stmt.returning(users.c.id)).scalar_one_or_none()


def user_id_for_name(conn: Connection, name: str) -> int | None:
    return conn.execute(select(users.c.id).where(users.c.name == name)).scalar_one_or_none()


def password_user(conn: Connection, name: str) -> Row | None:
    u = users.c
    return conn.execute(
        select(u.id, u.password_hash).where(u.name == name, u.disabled_at.is_(None))
    ).one_or_none()


def insert_token(
    conn: Connection,
    user_id: int,
    token_sha256: str,
    label: str | None,
    *,
    kind: TokenKind = "api",
    expires_at: datetime | None = None,
    created_at: datetime | None = None,
    max_days: int | None = None,  # required when an api token has no explicit expires_at
) -> int:
    if expires_at is None and kind == "api":
        if max_days is None:
            raise TypeError("insert_token needs max_days for an api token without expires_at")
        created_at = created_at or datetime.now(UTC)
        expires_at = created_at + timedelta(days=max_days)
    stmt = api_tokens.insert().values(
        user_id=user_id, token_sha256=token_sha256, label=label, kind=kind, expires_at=expires_at
    )
    if created_at is not None:
        stmt = stmt.values(created_at=created_at)
    return conn.execute(stmt.returning(api_tokens.c.id)).scalar_one()


def list_tokens(conn: Connection, user_id: int) -> list[dict]:
    tokens = api_tokens.c
    stmt = (
        select(
            tokens.id, tokens.label, tokens.kind, tokens.created_at, tokens.last_used_at, tokens.expires_at
        )
        .where(tokens.user_id == user_id, tokens.revoked_at.is_(None))
        .order_by(tokens.id)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def export_audit_log(
    conn: Connection, project_id: int | None = None, since: datetime | None = None
) -> list[dict]:
    """Every entry, oldest first, for retention outside Axiom (G-52)."""
    stmt = select(audit_log).order_by(audit_log.c.id)
    if project_id is not None:
        stmt = stmt.where(audit_log.c.project_id == project_id)
    if since is not None:
        stmt = stmt.where(audit_log.c.at >= since)
    return [dict(row) for row in conn.execute(stmt).mappings()]


def revoke_matching_tokens(conn: Connection, *conditions: ColumnElement[bool]) -> bool:
    return (
        conn.execute(
            api_tokens.update()
            .where(api_tokens.c.revoked_at.is_(None), *conditions)
            .values(revoked_at=func.now())
        ).rowcount
        > 0
    )


def revoke_token(conn: Connection, token_id: int, user_id: int | None = None) -> bool:
    tokens = api_tokens.c
    conditions = (tokens.id == token_id,)
    if user_id is not None:
        conditions += (tokens.user_id == user_id,)
    return revoke_matching_tokens(conn, *conditions)


def revoke_presenting_token(conn: Connection, token_sha256: str) -> None:
    revoke_matching_tokens(conn, api_tokens.c.token_sha256 == token_sha256)


def set_password(
    conn: Connection,
    user_id: int,
    password_hash: str,
    *,
    previous_hash: str | None = None,
    keep_token_sha256: str | None = None,
) -> bool:
    u, t = users.c, api_tokens.c
    had_password = conn.execute(select(u.password_hash).where(u.id == user_id)).scalar() is not None
    stmt = users.update().where(u.id == user_id).values(password_hash=password_hash)
    if previous_hash is not None:
        stmt = stmt.where(u.password_hash == previous_hash, u.disabled_at.is_(None))
    if not conn.execute(stmt).rowcount:
        return False
    conditions = (t.user_id == user_id,)
    if not had_password:  # first password on an invited account is not a change: keep its API tokens
        conditions += (t.kind == "session",)
    if keep_token_sha256 is not None:
        conditions += (t.token_sha256 != keep_token_sha256,)
    revoke_matching_tokens(conn, *conditions)
    return True


def insert_login_session(
    conn: Connection, user_id: int, password_hash: str, token_sha256: str, now: datetime
) -> bool:
    u, t = users.c, api_tokens.c
    stmt = api_tokens.insert().from_select(
        [t.user_id, t.token_sha256, t.kind, t.created_at, t.expires_at],
        select(
            u.id,
            literal(token_sha256),
            literal("session"),
            literal(now, type_=t.created_at.type),
            literal(now + SESSION_WINDOW, type_=t.expires_at.type),
        ).where(u.id == user_id, u.password_hash == password_hash, u.disabled_at.is_(None)),
    )
    return conn.execute(stmt).rowcount == 1


def backfill_token_expiry(conn: Connection, days: int) -> None:
    """Legacy API tokens get a full grace window from now, never an expiry in the past.

    Session rows are left alone: without an expiry they were never valid.
    """
    t = api_tokens.c
    conn.execute(
        api_tokens.update()
        .where(t.expires_at.is_(None), t.kind == "api")
        .values(expires_at=datetime.now(UTC) + timedelta(days=days))
    )


def user_for_token(conn: Connection, token_sha256: str, max_days: int) -> User | None:
    tokens = api_tokens.c
    now = datetime.now(UTC)
    enabled_user = select(users.c.id).where(users.c.id == tokens.user_id, users.c.disabled_at.is_(None))
    # Check validity and touch the token in one statement so a concurrent revoke cannot race the check.
    stmt = (
        api_tokens.update()
        .where(
            tokens.token_sha256 == token_sha256,
            tokens.revoked_at.is_(None),
            enabled_user.exists(),
            or_(
                tokens.expires_at > now,
                (tokens.kind == "api")
                & tokens.expires_at.is_(None)
                & (tokens.created_at > now - timedelta(days=max_days)),
            ),
            or_(tokens.kind != "session", tokens.created_at > now - SESSION_LIFETIME),
        )
        .values(last_used_at=now)
        .returning(tokens.id, tokens.user_id, tokens.kind, tokens.created_at, tokens.expires_at)
    )
    token = conn.execute(stmt).one_or_none()
    if token is None:
        return None
    if token.kind == "session":
        cap = token.created_at.replace(tzinfo=UTC) + SESSION_LIFETIME
        previous_expiry = token.expires_at.replace(tzinfo=UTC)
        expiry = min(max(previous_expiry, now + SESSION_WINDOW), cap)
        conn.execute(api_tokens.update().where(tokens.id == token.id).values(expires_at=expiry))
    row = conn.execute(select(users.c.id, users.c.name).where(users.c.id == token.user_id)).one()
    return User(id=row.id, name=row.name)


def _can_remove_owner(project_id: int, user_id: int) -> ColumnElement[bool]:
    owner = project_members.alias("remaining_owner").c
    return or_(
        project_members.c.role != "owner",
        select(owner.user_id)
        .where(owner.project_id == project_id, owner.user_id != user_id, owner.role == "owner")
        .exists(),
    )


def set_member(conn: Connection, project_id: int, user_id: int, role: Role) -> bool:
    members = project_members.c
    stmt = upsert(project_members).values(project_id=project_id, user_id=user_id, role=role)
    stmt = stmt.on_conflict_do_update(
        index_elements=[members.project_id, members.user_id],
        set_={"role": role},
        where=None if role == "owner" else _can_remove_owner(project_id, user_id),
    )
    return conn.execute(stmt).rowcount > 0


def remove_member(conn: Connection, project_id: int, user_id: int) -> bool:
    members = project_members.c
    result = conn.execute(
        project_members.delete().where(
            members.project_id == project_id,
            members.user_id == user_id,
            _can_remove_owner(project_id, user_id),
        )
    )
    return result.rowcount > 0 or role_in(conn, user_id, project_id) is None


def list_members(conn: Connection, project_id: int, user_id: int | None = None) -> list[dict]:
    m, u = project_members.c, users.c
    stmt = select(m.user_id, u.name, m.role, m.created_at).join(users).where(m.project_id == project_id)
    if user_id is not None:
        stmt = stmt.where(m.user_id == user_id)
    return [dict(row) for row in conn.execute(stmt.order_by(u.name)).mappings()]


def user_exists(conn: Connection, user_id: int, *, enabled: bool = False) -> bool:
    u = users.c
    stmt = select(u.id).where(u.id == user_id)
    if enabled:
        stmt = stmt.where(u.disabled_at.is_(None))
    return conn.execute(stmt).scalar_one_or_none() is not None


def role_in(conn: Connection, user_id: int, project_id: int) -> Role | None:
    members = project_members.c
    stmt = select(members.role).where(members.user_id == user_id, members.project_id == project_id)
    return cast("Role | None", conn.execute(stmt).scalar_one_or_none())


def member_project_ids(conn: Connection, user_id: int) -> list[int]:
    members = project_members.c
    stmt = select(members.project_id).where(members.user_id == user_id).order_by(members.project_id)
    return list(conn.execute(stmt).scalars())


def create_invite(
    conn: Connection,
    project_id: int,
    role: Role,
    code_sha256: str,
    *,
    created_by: int | None,
    now: datetime,
    expires_at: datetime,
) -> int:
    stmt = invites.insert().values(
        project_id=project_id,
        role=role,
        code_sha256=code_sha256,
        created_by=created_by,
        created_at=now,
        expires_at=expires_at,
    )
    return conn.execute(stmt.returning(invites.c.id)).scalar_one()


def _open_invite(now: datetime) -> tuple[ColumnElement[bool], ...]:
    return (invites.c.used_at.is_(None), invites.c.expires_at > now)


def list_invites(conn: Connection, project_id: int, now: datetime) -> list[dict]:
    i = invites.c
    stmt = select(i.id, i.role, i.created_at, i.expires_at, i.created_by)
    stmt = stmt.where(i.project_id == project_id, *_open_invite(now)).order_by(i.id)
    return [dict(row) for row in conn.execute(stmt).mappings()]


def delete_invite(conn: Connection, project_id: int, invite_id: int, now: datetime) -> None:
    i = invites.c
    conn.execute(invites.delete().where(i.project_id == project_id, i.id == invite_id, *_open_invite(now)))


def delete_invites_by(conn: Connection, project_id: int, user_id: int, now: datetime) -> None:
    i = invites.c
    conn.execute(
        invites.delete().where(i.project_id == project_id, i.created_by == user_id, *_open_invite(now))
    )


def get_invite(conn: Connection, code_sha256: str, now: datetime) -> Row | None:
    i = invites.c
    stmt = (
        select(projects.c.name.label("project_name"), i.role, i.expires_at)
        .join(projects)
        .where(i.code_sha256 == code_sha256, *_open_invite(now))
    )
    return conn.execute(stmt).one_or_none()


def claim_invite(conn: Connection, code_sha256: str, now: datetime) -> Row | None:
    i = invites.c
    stmt = invites.update().where(i.code_sha256 == code_sha256, *_open_invite(now)).values(used_at=now)
    return conn.execute(stmt.returning(i.id, i.project_id, i.role)).one_or_none()


def accept_membership(conn: Connection, project_id: int, user_id: int, role: Role, invite_id: int) -> None:
    m = project_members.c
    stmt = upsert(project_members).values(project_id=project_id, user_id=user_id, role=role)
    conn.execute(stmt.on_conflict_do_nothing(index_elements=[m.project_id, m.user_id]))
    conn.execute(invites.update().where(invites.c.id == invite_id).values(used_by=user_id))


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
    # One appender at a time, or two entries chain to the same predecessor. SQLite: the first write locks.
    if conn.dialect.name == "postgresql":
        conn.execute(select(func.pg_advisory_xact_lock(_CHAIN_LOCK)))
    entry = (
        conn.execute(
            audit_log.insert()
            .values(
                user_id=user_id,
                method=method,
                path=path,
                project_id=project_id,
                status=status,
                action=action,
                detail=detail,
            )
            .returning(*audit_log.c)
        )
        .mappings()
        .one()
    )
    previous = conn.scalar(
        select(audit_log.c.entry_hash)
        .where(audit_log.c.id < entry["id"])
        .order_by(audit_log.c.id.desc())
        .limit(1)
    )
    conn.execute(
        audit_log.update()
        .where(audit_log.c.id == entry["id"])
        .values(previous_hash=previous, entry_hash=entry_digest(entry, previous))
    )


def list_audit_log(conn: Connection, project_id: int | None = None, limit: int = 100) -> list[dict]:
    stmt = select(audit_log).order_by(audit_log.c.id.desc()).limit(limit)
    if project_id is not None:
        stmt = stmt.where(audit_log.c.project_id == project_id)
    return [dict(row) for row in conn.execute(stmt).mappings()]
