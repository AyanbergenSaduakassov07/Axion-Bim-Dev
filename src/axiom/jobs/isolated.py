"""Synchronous reads of untrusted files in the job child, cached by their arguments.

The arguments carry the content-addressed path (files/<sha256>.ifc) or the uploaded bytes, so the cache key
changes exactly when the input does.
"""

from __future__ import annotations

import hashlib
import importlib
import pickle  # noqa: S403 - our own values, round-tripped in process
from collections import OrderedDict
from dataclasses import replace
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock
from time import monotonic
from typing import Any

from axiom.config import Settings
from axiom.jobs import runner

MAX_CHILDREN = 2
MAX_CALLERS = 10  # running + waiting: far below the 40 threads every sync route shares
WAIT_S = 5.0
RETRY_AFTER_S = 5
FAILURE_TTL_S = 30.0
CACHED_FAILURES = frozenset({"timeout", "worker_crashed", "out_of_memory"})
CACHE_BYTES = 64 * 1024 * 1024
INTERACTIVE_TIMEOUT_S = 120.0  # a user is waiting and holds one of the few slots
_SETTINGS = Settings(Path("."), "sqlite://")  # the tasks read no database
_slots = BoundedSemaphore(MAX_CHILDREN)
_callers = BoundedSemaphore(MAX_CALLERS)
_lock = Lock()
_cache: OrderedDict[str, bytes] = OrderedDict()
_inflight: dict[str, Event] = {}
_failures: dict[str, tuple[float, str, str]] = {}  # key -> (expires, message, code)


class IsolatedError(Exception):
    """The child crashed, ran out of time or memory, failed unexpectedly, or no child slot was free."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def configure(settings: Settings) -> None:
    """Take the app's job limits; the child still gets no database URL."""
    global _SETTINGS  # noqa: PLW0603 - process-wide, set once by create_app
    _SETTINGS = replace(
        settings, db_url="sqlite://", job_timeout_s=min(settings.job_timeout_s, INTERACTIVE_TIMEOUT_S)
    )


def call(target: str, *args: object) -> Any:  # noqa: ANN401
    """Run `module:function(*args)` in the child. Its LookupError and ValueError are raised here."""
    key = hashlib.sha256(pickle.dumps((target, args))).hexdigest()
    hit = _lookup(key)
    if hit is not None:
        return pickle.loads(hit)  # noqa: S301
    if not _callers.acquire(blocking=False):
        raise _busy()
    try:
        return _call_once(key, target, args)
    finally:
        _callers.release()


def _busy() -> IsolatedError:
    return IsolatedError("the server is busy reading other files; retry shortly", "busy")


def _lookup(key: str) -> bytes | None:
    """The cached result; a recent crash or timeout of the same call is raised again."""
    with _lock:
        failed = _failures.get(key)
        if failed is not None and failed[0] > monotonic():
            raise IsolatedError(failed[1], failed[2])
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
        return hit


def _call_once(key: str, target: str, args: tuple) -> Any:  # noqa: ANN401
    """Identical calls in flight share one child; nobody waits longer than WAIT_S to start."""
    deadline = monotonic() + WAIT_S
    while True:
        with _lock:
            other = _inflight.get(key)
            if other is None:
                done = _inflight[key] = Event()
                break
        if not other.wait(max(0.0, deadline - monotonic())):
            raise _busy()
        hit = _lookup(key)
        if hit is not None:
            return pickle.loads(hit)  # noqa: S301
    try:
        hit = _lookup(key)  # the previous leader may have finished just before us
        if hit is not None:
            return pickle.loads(hit)  # noqa: S301
        if not _slots.acquire(timeout=max(0.0, deadline - monotonic())):
            raise _busy()
        try:
            return _run(key, target, args)
        finally:
            _slots.release()
    finally:
        with _lock:
            del _inflight[key]
        done.set()


def _run(key: str, target: str, args: tuple) -> Any:  # noqa: ANN401
    result, error, code = runner._run(f"{__name__}:_task", {"call": target, "args": args}, _SETTINGS)
    if error is not None:
        code = code or "internal_error"
        if code in CACHED_FAILURES:
            _remember_failure(key, error, code)
        raise IsolatedError(error, code)
    ok, value = result
    if not ok:
        raise value
    _remember(key, pickle.dumps(value))
    return value


def _remember_failure(key: str, message: str, code: str) -> None:
    now = monotonic()
    with _lock:
        for old in [k for k, v in _failures.items() if v[0] <= now]:
            del _failures[old]
        _failures[key] = (now + FAILURE_TTL_S, message, code)


def _remember(key: str, blob: bytes) -> None:
    if len(blob) > CACHE_BYTES:
        return
    with _lock:
        _cache[key] = blob
        while sum(map(len, _cache.values())) > CACHE_BYTES:
            _cache.popitem(last=False)


def _task(payload: dict, settings: Settings) -> tuple[bool, Any]:
    module, name = payload["call"].split(":")
    try:
        return True, getattr(importlib.import_module(module), name)(*payload["args"])
    except (LookupError, ValueError) as e:
        if isinstance(e, KeyError | IndexError):  # programming errors stay internal errors
            raise
        return False, e
