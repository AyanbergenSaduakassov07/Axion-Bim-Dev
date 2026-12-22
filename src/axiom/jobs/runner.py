"""One background thread; each job runs in a spawned child with memory + wall-clock limits (D-06, D-18).

A child crash (segfault in native IFC code), timeout or exception ends the job in `error` with a
user-safe message; the API process is never affected.
"""

from __future__ import annotations

import errno
import importlib
import logging
import multiprocessing as mp
import os
import resource
import signal
import threading
from functools import partial
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess

from sqlalchemy import Engine

from axiom.config import Settings
from axiom.jobs import progress
from axiom.repo.db import get_engine
from axiom.services import jobs, uploads

log = logging.getLogger(__name__)
GENERIC_ERROR = "processing failed; see the server log for details"
DISK_ERROR = "there is not enough disk space to process this file"
# Stable machine codes for `jobs.error_code`; clients branch on these, never on the message text.
ERROR_CODES = frozenset(
    {
        "unreadable_ifc",
        "unsupported_schema",
        "timeout",
        "out_of_memory",
        "worker_crashed",
        "insufficient_disk_space",
        "invalid_input",
        "interrupted",
        "internal_error",
    }
)


class JobFailed(Exception):
    """A failed job that still has evidence to keep: stored as the job result next to the message."""

    def __init__(self, message: str, evidence: dict, code: str = "internal_error") -> None:
        super().__init__(message)
        assert code in ERROR_CODES, code
        self.evidence, self.code = evidence, code


class Runner:
    def __init__(self, engine: Engine, settings: Settings, kinds: dict[str, str] = jobs.KINDS) -> None:
        self.engine, self.settings, self.kinds = engine, settings, kinds
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None

    def recover(self) -> int:
        """Jobs left `running` by a dead process can never finish: mark them failed."""
        n = jobs.fail_orphans(self.engine)
        if n:
            log.warning("marked %d orphaned running job(s) as error", n)
        return n

    def run_once(self) -> bool:
        job = jobs.claim_next(self.engine)
        if job is None:
            return False
        result, error, code = _run(self.kinds[job.kind], job.payload_json, self.settings, job.id)
        if error:
            log.error("job %s (%s) failed [%s]: %s", job.id, job.kind, code, error)
        jobs.finish(self.engine, job.id, result=result, error=error, error_code=code)
        sha = job.payload_json.get("file_sha256") if isinstance(job.payload_json, dict) else None
        if error and job.kind == "pipeline" and sha:  # a failed upload keeps no orphan blob
            uploads.discard_unused_blob(self.engine, self.settings, sha)
        return True

    def start(self, poll_s: float = 1.0) -> None:
        self.recover()
        self._thread = threading.Thread(target=self._loop, args=(poll_s,), name="axiom-jobs", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=self.settings.job_timeout_s + 5)

    def _loop(self, poll_s: float) -> None:
        while not self._stop.is_set():
            try:
                if self.run_once():
                    continue
            except Exception:  # a DB hiccup must not kill the runner thread
                log.exception("job runner iteration failed")
            self._wake.wait(poll_s)
            self._wake.clear()


def _execute(
    target: str, payload: dict, settings: Settings, job_id: int | None = None
) -> tuple[dict | None, str | None]:
    result, error, _ = _run(target, payload, settings, job_id)
    return result, error


def _run(
    target: str, payload: dict, settings: Settings, job_id: int | None = None
) -> tuple[dict | None, str | None, str | None]:
    ctx = mp.get_context("spawn")  # fork is unsafe with threads and native libraries
    recv, send = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_child, args=(target, payload, settings, send, job_id), daemon=True)
    proc.start()
    send.close()
    try:
        # poll() also returns on EOF, so a crashed child is noticed at once, not at the timeout
        if not recv.poll(settings.job_timeout_s):
            _kill_group(proc)
            return None, f"exceeded the time limit of {settings.job_timeout_s:g} s", "timeout"
        try:
            status, value, evidence, code = recv.recv()
        except EOFError:
            proc.join(5)
            log.error("job child exited with code %s", proc.exitcode)
            crashed = "the processing worker crashed (the file may be malformed or too large)"
            return None, crashed, "worker_crashed"
        return (value, None, None) if status == "ok" else (evidence, value, code)
    finally:
        proc.join(5)
        if proc.is_alive():
            _kill_group(proc)
        recv.close()


def _kill_group(proc: BaseProcess) -> None:
    """Kill the job child and the workers it started (isolated clash pairs share its process group)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (AttributeError, ProcessLookupError, PermissionError):  # no killpg, or the group is gone
        proc.kill()


def _child(
    target: str, payload: dict, settings: Settings, conn: Connection, job_id: int | None = None
) -> None:
    logging.basicConfig(level=logging.INFO)
    if hasattr(os, "setpgrp"):
        os.setpgrp()  # lead a process group so a timeout also kills the clash workers
    _limit_memory(settings.job_mem_mb)
    if job_id is not None:
        progress.install(partial(_store_progress, get_engine(settings.db_url), job_id))
    try:
        module, func = target.split(":")
        result = getattr(importlib.import_module(module), func)(payload, settings)
        conn.send(("ok", result, None, None))
    except JobFailed as e:
        conn.send(("error", str(e), e.evidence, e.code))
    except ValueError as e:  # our services raise ValueError with user-facing messages
        log.warning("job rejected: %s", e)
        conn.send(("error", str(e), None, "invalid_input"))
    except MemoryError:
        conn.send(("error", "exceeded the memory limit", None, "out_of_memory"))
    except Exception as e:
        log.exception("job failed")
        conn.send(("error", *_unknown_failure(e)))
    finally:
        conn.close()


def _unknown_failure(e: Exception) -> tuple[str, None, str]:
    """(message, evidence, code) for an exception no handler claimed; never carries its text."""
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        return DISK_ERROR, None, "insufficient_disk_space"
    return GENERIC_ERROR, None, "internal_error"


def _store_progress(engine: Engine, job_id: int, fraction: float) -> None:
    try:
        jobs.set_progress(engine, job_id, fraction)
    except Exception:  # progress is advisory: a locked DB must not fail the job
        log.warning("job %s: progress update failed", job_id, exc_info=True)


def _limit_memory(mb: int) -> None:
    try:
        limit = mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except (ValueError, OSError) as e:  # macOS does not support RLIMIT_AS; the timeout still applies
        log.debug("memory limit not applied: %s", e)
