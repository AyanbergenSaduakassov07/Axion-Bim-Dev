"""Wire types for job status and failures."""

from datetime import datetime
from typing import Any, Literal, get_args

from pydantic import BaseModel

JobStatus = Literal["queued", "running", "done", "error", "cancelled"]
JobErrorCode = Literal[
    "unreadable_ifc",
    "unsupported_schema",
    "timeout",
    "out_of_memory",
    "worker_crashed",
    "insufficient_disk_space",
    "invalid_input",
    "interrupted",
    "internal_error",
]
ERROR_CODES = frozenset(get_args(JobErrorCode))


class JobOut(BaseModel):
    id: int
    kind: str
    status: JobStatus
    progress: float
    result: dict[str, Any] | None
    error_message: str | None
    error_code: JobErrorCode | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
