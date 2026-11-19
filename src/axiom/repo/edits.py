"""Edit action rows (P17). Append-only history: rows change state, never get deleted."""

from __future__ import annotations

from sqlalchemy import Connection, Row, insert, select, update

from axiom.repo.tables import edit_actions, revisions


def head_revision(conn: Connection, model_id: int) -> Row | None:
    q = select(revisions).where(revisions.c.model_id == model_id).order_by(revisions.c.seq.desc()).limit(1)
    return conn.execute(q).first()


def insert_action(conn: Connection, row: dict) -> Row:
    action_id = conn.execute(insert(edit_actions).values(**row)).inserted_primary_key[0]
    return get(conn, action_id)


def get(conn: Connection, action_id: int) -> Row:
    """KeyError for an unknown id."""
    row = conn.execute(select(edit_actions).where(edit_actions.c.id == action_id)).first()
    if row is None:
        raise KeyError(action_id)
    return row


def list_for_model(conn: Connection, model_id: int) -> list[Row]:
    q = select(edit_actions).where(edit_actions.c.model_id == model_id).order_by(edit_actions.c.id)
    return list(conn.execute(q))


def set_fields(conn: Connection, action_id: int, fields: dict) -> Row:
    conn.execute(update(edit_actions).where(edit_actions.c.id == action_id).values(**fields))
    return get(conn, action_id)
