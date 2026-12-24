"""Cancel work that the job runner has yet to claim."""

from sqlalchemy import Engine

from axiom.config import Settings
from axiom.repo import jobs as repo
from axiom.services import uploads


class JobNotFound(LookupError):
    pass


class JobAlreadyStarted(Exception):
    pass


def cancel(engine: Engine, settings: Settings, job_id: int, user_id: int | None) -> dict:
    if not 0 < job_id < 2**63:
        raise JobNotFound("job not found")
    with engine.begin() as conn:
        row = repo.cancel_queued(conn, job_id, user_id)
        if row is None:
            row = repo.get_job(conn, job_id)
            if row is None or (user_id is not None and row.user_id != user_id):
                raise JobNotFound("job not found")
            if row.status != "cancelled":
                raise JobAlreadyStarted("only queued jobs can be cancelled")
    if row.kind == "pipeline" and (sha := row.payload_json.get("file_sha256")):
        uploads.discard_unused_blob(engine, settings, sha)
    return dict(row._mapping, result=row.result_json)
