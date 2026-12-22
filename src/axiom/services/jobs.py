"""Job queue service: enqueue, inspect, and the runner's claim/finish steps (D-06, D-18)."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from sqlalchemy import Engine, Row, and_, func, or_, select, update
from sqlalchemy.sql.elements import ColumnElement

from axiom.repo import jobs as repo
from axiom.repo.tables import jobs as job_rows

log = logging.getLogger(__name__)
WEBHOOK_TIMEOUT_S = 2

# kind -> "module:function" run in the job child; only these targets can ever be imported there
KINDS = {
    "pipeline": "axiom.jobs.kinds:pipeline",
    "compare": "axiom.jobs.kinds:compare",
    "clash": "axiom.jobs.kinds:clash_check",
    "analysis": "axiom.jobs.kinds:beam_analysis",
}


class JobLimitError(Exception):
    """429: a user is over their queue or upload-rate cap. `code` is the machine-readable reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


VOLATILE_PAYLOAD_KEYS = ("orig_name", "bytes")  # differ between otherwise identical uploads


def check_capacity(
    engine: Engine, user_id: int | None, *, max_active: int = 0, max_per_hour: int = 0, kind: str = ""
) -> None:
    if user_id is None:
        return
    with engine.connect() as conn:
        if max_active > 0 and repo.active_count(conn, user_id) >= max_active:
            raise JobLimitError(
                "queue_full",
                f"You already have {max_active} jobs queued or running; wait for one to finish. "
                f"У вас уже {max_active} задач в очереди; дождитесь завершения. "
                f"Кезекте {max_active} тапсырма бар; біреуі аяқталғанша күтіңіз.",
            )
        since = datetime.now(UTC) - timedelta(hours=1)
        recent = repo.pipeline_count_since(conn, user_id, since) if kind == "pipeline" else 0
        if max_per_hour > 0 and recent >= max_per_hour:
            raise JobLimitError(
                "upload_rate_limited",
                f"Upload limit of {max_per_hour} per hour reached; try again later. "
                f"Лимит загрузок {max_per_hour} в час исчерпан; повторите позже. "
                f"Сағатына {max_per_hour} жүктеу шегі таусылды; кейінірек қайталаңыз.",
            )


def _same(payload: dict, other: object) -> bool:
    if not isinstance(other, dict):
        return False
    strip = lambda p: {k: v for k, v in p.items() if k not in VOLATILE_PAYLOAD_KEYS}  # noqa: E731
    return strip(payload) == strip(other)


def enqueue(
    engine: Engine,
    kind: str,
    payload: dict,
    *,
    kinds: dict[str, str] = KINDS,
    user_id: int | None = None,
    max_active: int = 0,
    max_per_hour: int = 0,
) -> int:
    """Queue a job. An identical job of the same user still waiting is reused, not queued twice."""
    if kind not in kinds:
        raise ValueError(f"unknown job kind {kind!r}")
    with engine.begin() as conn:
        for row in repo.queued(conn, kind, user_id):
            if _same(payload, row.payload_json):
                return row.id
    check_capacity(engine, user_id, max_active=max_active, max_per_hour=max_per_hour, kind=kind)
    with engine.begin() as conn:
        return repo.insert_job(conn, kind, payload, user_id)


def get_job(engine: Engine, job_id: int) -> dict | None:
    with engine.connect() as conn:
        row = repo.get_job(conn, job_id)
    if row is None:
        return None
    return {
        "id": row.id,
        "kind": row.kind,
        "status": row.status,
        "progress": row.progress,
        "result": row.result_json,
        "error_message": row.error_message,
        "error_code": row.error_code,
        "created_at": row.created_at,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
    }


def claim_next(engine: Engine) -> Row | None:
    with engine.begin() as conn:
        return repo.claim_next(conn)


def set_progress(engine: Engine, job_id: int, fraction: float) -> None:
    with engine.begin() as conn:
        repo.set_progress(conn, job_id, fraction)


def failure_counts(engine: Engine) -> dict[str, int]:
    timeout = or_(
        job_rows.c.error_code == "timeout",
        and_(
            job_rows.c.error_code.is_(None),
            job_rows.c.error_message.startswith("exceeded the time limit of "),
        ),
    )
    statement = select(func.count(), func.count().filter(timeout)).where(job_rows.c.status == "error")
    with engine.connect() as conn:
        errors, timeouts = conn.execute(statement).one()
    return {"job_errors": errors, "job_timeouts": timeouts}


def finish(
    engine: Engine,
    job_id: int,
    *,
    result: dict | None = None,
    error: str | None = None,
    error_code: str | None = None,
) -> None:
    if error:
        _fail_jobs(engine, job_rows.c.id == job_id, error, result=result, code=error_code or "internal_error")
        return
    with engine.begin() as conn:
        repo.finish(conn, job_id, result=result, error=error)


def fail_orphans(engine: Engine) -> int:
    return _fail_jobs(
        engine,
        job_rows.c.status == "running",
        "interrupted: the server restarted while this job was running",
        code="interrupted",
    )


def _fail_jobs(
    engine: Engine, match: ColumnElement[bool], error: str, *, code: str, result: dict | None = None
) -> int:
    values = {"status": "error", "error_message": error, "error_code": code, "finished_at": datetime.now(UTC)}
    if result is not None:
        values["result_json"] = result
    statement = update(job_rows).where(match, job_rows.c.status != "error").values(**values)
    url = os.getenv("AXIOM_ALERT_WEBHOOK", "").strip()
    with engine.begin() as conn:
        if not url:
            return conn.execute(statement).rowcount
        failed_ids = conn.execute(statement.returning(job_rows.c.id)).scalars().all()
    for job_id in failed_ids:
        try:
            _send_error_webhook(url, job_id)
        except Exception as exc:  # Delivery is best-effort and the URL may contain credentials.
            log.warning("Job %s error webhook failed (%s)", job_id, type(exc).__name__)
    return len(failed_ids)


def _send_error_webhook(url: str, job_id: int) -> None:
    target = urlsplit(url)
    if target.scheme not in {"http", "https"} or not target.hostname:
        raise ValueError("Expected an HTTP(S) webhook URL")
    body = json.dumps({"job_id": job_id, "status": "error"}).encode("utf-8")
    request = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=WEBHOOK_TIMEOUT_S):  # noqa: S310 - URL comes from operator env
        pass
