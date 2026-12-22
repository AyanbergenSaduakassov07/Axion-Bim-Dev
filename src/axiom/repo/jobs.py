"""Job queue rows (D-06)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Connection, Row, func, insert, select, update

from axiom.repo.tables import jobs

MAX_RUNNING_PROGRESS = 0.99


def insert_job(conn: Connection, kind: str, payload: dict, user_id: int | None = None) -> int:
    row = {"kind": kind, "payload_json": payload, "status": "queued", "progress": 0.0, "user_id": user_id}
    return conn.execute(insert(jobs).returning(jobs.c.id), row).scalar_one()


def get_job(conn: Connection, job_id: int) -> Row | None:
    return conn.execute(select(jobs).where(jobs.c.id == job_id)).first()


def claim_next(conn: Connection) -> Row | None:
    """Oldest queued job -> running. The status guard keeps a second claimer from taking it too."""
    job_id = conn.execute(
        select(jobs.c.id).where(jobs.c.status == "queued").order_by(jobs.c.id).limit(1)
    ).scalar()
    if job_id is None:
        return None
    claimed = conn.execute(
        update(jobs)
        .where(jobs.c.id == job_id, jobs.c.status == "queued")
        .values(status="running", started_at=datetime.now(UTC))
    )
    return get_job(conn, job_id) if claimed.rowcount == 1 else None


def set_progress(conn: Connection, job_id: int, fraction: float) -> None:
    """Below 1.0 until `finish`: done is the only state that reads as complete."""
    value = min(max(fraction, 0.0), MAX_RUNNING_PROGRESS)
    conn.execute(update(jobs).where(jobs.c.id == job_id, jobs.c.status == "running").values(progress=value))


def finish(conn: Connection, job_id: int, *, result: dict | None, error: str | None) -> None:
    values = {"status": "error" if error else "done", "result_json": result, "error_message": error}
    if not error:
        values["progress"] = 1.0
    conn.execute(update(jobs).where(jobs.c.id == job_id).values(finished_at=datetime.now(UTC), **values))


def fail_running(conn: Connection, message: str) -> int:
    q = update(jobs).where(jobs.c.status == "running")
    return conn.execute(
        q.values(status="error", error_message=message, finished_at=datetime.now(UTC))
    ).rowcount


def active_count(conn: Connection, user_id: int) -> int:
    q = select(func.count()).where(jobs.c.user_id == user_id, jobs.c.status.in_(("queued", "running")))
    return conn.execute(q).scalar_one()


def pipeline_count_since(conn: Connection, user_id: int, since: datetime) -> int:
    q = select(func.count()).where(
        jobs.c.user_id == user_id, jobs.c.kind == "pipeline", jobs.c.created_at >= since
    )
    return conn.execute(q).scalar_one()


def queued(conn: Connection, kind: str, user_id: int | None) -> list[Row]:
    same_user = jobs.c.user_id == user_id if user_id is not None else jobs.c.user_id.is_(None)
    return list(conn.execute(select(jobs).where(jobs.c.status == "queued", jobs.c.kind == kind, same_user)))


def active_pipeline_payloads(conn: Connection) -> list[dict]:
    """Payloads of pipeline jobs still to run (their stored upload is not yet a revision)."""
    q = select(jobs.c.payload_json).where(jobs.c.kind == "pipeline", jobs.c.status.in_(("queued", "running")))
    return [p for p in conn.execute(q).scalars() if isinstance(p, dict)]


def delete_where(conn: Connection, job_ids: list[int]) -> None:
    if job_ids:
        conn.execute(jobs.delete().where(jobs.c.id.in_(job_ids), jobs.c.status != "running"))


def all_jobs(conn: Connection) -> list[Row]:
    return list(conn.execute(select(jobs.c.id, jobs.c.kind, jobs.c.payload_json, jobs.c.status)))
