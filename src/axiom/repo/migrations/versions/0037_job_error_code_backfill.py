"""Backfill jobs.error_code for failed jobs written before 0036, from the exact legacy messages only."""

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

# (message prefix, code); anything not listed stays NULL: a code is never guessed.
_PREFIXES = (
    ("exceeded the time limit of ", "timeout"),
    ("the processing worker crashed", "worker_crashed"),
    ("exceeded the memory limit", "out_of_memory"),
    ("there is not enough disk space to process this file", "insufficient_disk_space"),
    ("interrupted: the server restarted while this job was running", "interrupted"),
)
_UNREADABLE = " is not a readable IFC file: "  # extractor ValueError, prefixed by the file name

_jobs = sa.table(
    "jobs",
    sa.column("id", sa.Integer),
    sa.column("status", sa.String),
    sa.column("error_message", sa.Text),
    sa.column("error_code", sa.String),
    sa.column("result_json", sa.JSON),
)


def _code(message: str, result: object) -> str | None:
    for prefix, code in _PREFIXES:
        if message.startswith(prefix):
            return code
    if _UNREADABLE in message:
        conformance = result.get("conformance") if isinstance(result, dict) else None
        unsupported = isinstance(conformance, dict) and conformance.get("status") == "unsupported"
        return "unsupported_schema" if unsupported else "unreadable_ifc"
    return None


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.select(_jobs.c.id, _jobs.c.error_message, _jobs.c.result_json).where(
            _jobs.c.status == "error", _jobs.c.error_code.is_(None), _jobs.c.error_message.is_not(None)
        )
    ).all()
    for job_id, message, result in rows:
        if code := _code(message, result):
            conn.execute(_jobs.update().where(_jobs.c.id == job_id).values(error_code=code))


def downgrade() -> None:
    # No-op: backfilled rows are indistinguishable from rows coded by the runner, so none are cleared.
    pass
