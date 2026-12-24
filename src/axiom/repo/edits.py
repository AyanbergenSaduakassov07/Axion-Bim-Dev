"""Edit action rows (P17). Append-only history: rows change state, never get deleted."""

from __future__ import annotations

from sqlalchemy import Connection, Row, insert, select, update

from axiom.repo.tables import edit_actions, revisions


class UnknownEdit(KeyError):
    """Unknown edit action or model; still a KeyError for service callers, a 404 over HTTP."""


def head_revision(conn: Connection, model_id: int) -> Row | None:
    q = select(revisions).where(revisions.c.model_id == model_id).order_by(revisions.c.seq.desc()).limit(1)
    return conn.execute(q).first()


def insert_action(conn: Connection, row: dict) -> Row:
    action_id = conn.execute(insert(edit_actions).values(**row)).inserted_primary_key[0]
    return get(conn, action_id)


def get(conn: Connection, action_id: int) -> Row:
    """UnknownEdit (a KeyError) for an unknown id."""
    row = conn.execute(select(edit_actions).where(edit_actions.c.id == action_id)).first()
    if row is None:
        raise UnknownEdit(action_id)
    return row


def list_for_model(conn: Connection, model_id: int) -> list[Row]:
    q = select(edit_actions).where(edit_actions.c.model_id == model_id).order_by(edit_actions.c.id)
    return list(conn.execute(q))


def set_fields(conn: Connection, action_id: int, fields: dict, from_states: tuple[str, ...]) -> Row | None:
    """Update only while the action is in one of from_states; None when another call moved it first."""
    q = update(edit_actions).where(edit_actions.c.id == action_id, edit_actions.c.state.in_(from_states))
    return get(conn, action_id) if conn.execute(q.values(**fields)).rowcount else None
