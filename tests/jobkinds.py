"""Test-only job kinds, imported by spawned job children (D-18)."""

import errno
import os
import resource
import time

from axiom.config import Settings
from axiom.jobs import progress


def echo(payload: dict, settings) -> dict:
    return {"echo": payload["x"]}


def sleep(payload: dict, settings) -> dict:
    time.sleep(payload["s"])
    return {}


def abort(payload: dict, settings) -> dict:
    os.abort()  # simulates a native crash (segfault in ifcopenshell)


def boom(payload: dict, settings) -> dict:
    raise RuntimeError("/secret/path/internal detail")


def exit_one(payload: dict, settings: Settings) -> dict:
    os._exit(1)


def over_memory(payload: dict, settings: Settings) -> dict:
    if payload.get("simulate"):
        raise MemoryError
    limit = settings.job_mem_mb * 1024**2
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == limit
    bytearray(limit + 1)
    return {}


def disk_full(payload: dict, settings: Settings) -> dict:
    raise OSError(errno.ENOSPC, "No space left on device", "/secret/path")


def half_then_fail(payload: dict, settings: Settings) -> dict:
    progress.report(1, 2)
    raise ValueError("stopped after half")


TEST_KINDS = {
    k: f"tests.jobkinds:{k}"
    for k in ("echo", "sleep", "abort", "boom", "exit_one", "over_memory", "half_then_fail", "disk_full")
}
