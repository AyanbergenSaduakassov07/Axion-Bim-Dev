"""One background thread; each job runs in a child process with memory + wall-clock limits (D-06, D-18).

A child crash (segfault in native IFC code), timeout or exception ends the job in `error` with a
user-safe message; the API process is never affected.
"""

from __future__ import annotations

import errno
import importlib
import logging
import os
import pickle  # noqa: S403 - only between this process and its own job child
import re
import resource
import signal
import subprocess  # noqa: S404
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path

from sqlalchemy import Engine

from axiom.config import Settings
from axiom.jobs import progress
from axiom.jobs.contracts import ERROR_CODES
from axiom.repo import jobs as job_repo
from axiom.repo.db import get_engine
from axiom.services import jobs

log = logging.getLogger(__name__)
GENERIC_ERROR = "processing failed; see the server log for details"
DISK_ERROR = "there is not enough disk space to process this file"
# parsers of untrusted files get no credentials: only these variables reach the child, minus any secrets
CHILD_NAME = re.compile(
    r"(AXIOM_|LC_|PROJ_|PYTHON|OMP_)\w*|PATH|HOME|USER|LANG|LANGUAGE|TZ|TMPDIR|TEMP|TMP|SYSTEMROOT"
    r"|(LD|DYLD)_LIBRARY_PATH|SSL_CERT_(FILE|DIR)|VIRTUAL_ENV",
    re.IGNORECASE,
)
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|WEBHOOK|AXIOM_DB_URL", re.IGNORECASE)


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
        # imported here: uploads pulls in the rule packs (1 s+), which the job child must not pay for
        from axiom.services import uploads  # noqa: PLC0415

        n = jobs.fail_orphans(self.engine)
        if n:
            log.warning("marked %d orphaned running job(s) as error", n)
        with self.engine.connect() as conn:
            payloads = job_repo.interrupted_pipeline_payloads(conn)
        for sha in {payload.get("file_sha256") for payload in payloads} - {None}:
            uploads.discard_unused_blob(self.engine, self.settings, sha)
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
            from axiom.services import uploads  # noqa: PLC0415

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
    """(result, error, code) of one job run in `python -m axiom.jobs.child`.

    Never fork here: libraries loaded in this process (PROJ) run fork handlers that segfault the child
    on macOS. subprocess uses posix_spawn, which runs none, only while close_fds is False.
    """
    try:
        return _run_child(target, payload, settings, job_id)
    except OSError as exc:
        log.exception("job child I/O failed")
        message, _, code = _unknown_failure(exc)
        return None, message, code


def _run_child(
    target: str, payload: dict, settings: Settings, job_id: int | None
) -> tuple[dict | None, str | None, str | None]:
    with tempfile.TemporaryDirectory(prefix="axiom-job-") as scratch:
        out = Path(scratch) / "result.pickle"  # a file: native prints cannot corrupt it
        with subprocess.Popen(  # noqa: S603
            [sys.executable, "-X", "faulthandler", "-m", "axiom.jobs.child", str(out), str(os.getpid())],
            stdin=subprocess.PIPE,
            env=_child_env(settings.db_url),
            close_fds=False,
        ) as proc:
            try:
                proc.communicate(
                    pickle.dumps((target, payload, settings, job_id)), timeout=settings.job_timeout_s
                )
            except subprocess.TimeoutExpired:
                return None, f"exceeded the time limit of {settings.job_timeout_s:g} s", "timeout"
            finally:
                if proc.poll() is None:
                    _kill_group(proc)
        if proc.returncode != 0 or not out.is_file():
            log.error("job child exited with code %s", proc.returncode)
            crashed = "the processing worker crashed (the file may be malformed or too large)"
            return None, crashed, "worker_crashed"
        status, value, evidence, code = pickle.loads(out.read_bytes())  # noqa: S301
    return (value, None, None) if status == "ok" else (evidence, value, code)


def _child_env(db_url: str) -> dict[str, str]:
    """The allowed variables of this environment. The database URL travels inside the pickled settings."""
    libpq = db_url.startswith("postgres")  # libpq reads PG*, including PGPASSWORD and PGSSLKEY
    env = {
        k: v
        for k, v in os.environ.items()
        if (libpq and k.startswith("PG")) or (CHILD_NAME.fullmatch(k) and not SECRET_NAME.search(k))
    }
    return {**env, "PYTHONPATH": os.pathsep.join(sys.path)}


def _kill_group(proc: subprocess.Popen) -> None:
    """Kill the job child and the workers it started (isolated clash pairs share its process group)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (AttributeError, ProcessLookupError, PermissionError):  # no killpg, or the group is gone
        proc.kill()


def _child(
    target: str, payload: dict, settings: Settings, job_id: int | None = None
) -> tuple[str, object, dict | None, str | None]:
    """Runs in the job child: (status, result or message, evidence, code)."""
    logging.basicConfig(level=logging.INFO)
    if hasattr(os, "setpgrp"):
        os.setpgrp()  # lead a process group so a timeout also kills the clash workers
    _limit_memory(settings.job_mem_mb)
    if job_id is not None:
        progress.install(partial(_store_progress, get_engine(settings.db_url), job_id))
    try:
        module, func = target.split(":")
        result = getattr(importlib.import_module(module), func)(payload, settings)
        return "ok", result, None, None
    except JobFailed as e:
        return "error", str(e), e.evidence, e.code
    except ValueError as e:  # our services raise ValueError with user-facing messages
        log.warning("job rejected: %s", e)
        return "error", str(e), None, "invalid_input"
    except MemoryError:
        return "error", "exceeded the memory limit", None, "out_of_memory"
    except Exception as e:
        log.exception("job failed")
        return "error", *_unknown_failure(e)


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
