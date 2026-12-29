"""Synchronous reads of untrusted files in the job child, cached by their arguments.

The arguments carry the content-addressed path (files/<sha256>.ifc) or the uploaded bytes, so the cache key
changes exactly when the input does.
"""

from __future__ import annotations

import hashlib
import importlib
import pickle  # noqa: S403 - our own values, round-tripped in process
from collections import OrderedDict
from contextvars import ContextVar, Token
from dataclasses import replace
from pathlib import Path
from threading import Condition, Event, Lock
from time import monotonic
from typing import Any

from axiom.config import Settings
from axiom.jobs import runner

MAX_CHILDREN = 3
USER_CHILDREN = 2
USER_CALLERS = 4
MAX_CALLERS = 10  # running + waiting: far below the 40 threads every sync route shares
WAIT_S = 5.0
RETRY_AFTER_S = 5
FAILURE_TTL_S = 30.0
CACHED_FAILURES = frozenset({"timeout", "worker_crashed", "out_of_memory"})
CACHE_BYTES = 64 * 1024 * 1024
INTERACTIVE_TIMEOUT_S = 120.0  # a user is waiting and holds one of the few slots
class _Requester:
    """Context-local signed-in user id, wrapped so FastAPI can inspect `.get`."""

    def __init__(self) -> None:
        self._var: ContextVar[int | None] = ContextVar("isolated_requester", default=None)

    def get(self) -> int | None:
        return self._var.get()

    def set(self, value: int | None) -> Token[int | None]:
        return self._var.set(value)

    def reset(self, token: Token[int | None]) -> None:
        self._var.reset(token)


requester = _Requester()
_SETTINGS = Settings(Path("."), "sqlite://")  # the tasks read no database
_lock = Lock()
_cond = Condition(_lock)
_active_children = 0
_active_callers = 0
_user_children: dict[int, int] = {}
_user_callers: dict[int, int] = {}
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


def run(target: str, payload: dict, settings: Settings) -> tuple[Any, str | None, str | None]:
    """Run a job target in a child process with caller/slot caps and interactive timeout cap."""
    user = requester.get()
    if not _acquire_caller(user):
        raise _busy()
    try:
        if not _acquire_slot(user, monotonic() + WAIT_S):
            raise _busy()
        try:
            capped = replace(settings, job_timeout_s=min(settings.job_timeout_s, INTERACTIVE_TIMEOUT_S))
            return runner._run(target, payload, capped)
        finally:
            _release_slot(user)
    finally:
        _release_caller(user)


def _acquire_caller(user: int | None) -> bool:
    global _active_callers  # noqa: PLW0603
    with _lock:
        if _active_callers >= MAX_CALLERS:
            return False
        if user is not None and _user_callers.get(user, 0) >= USER_CALLERS:
            return False
        _active_callers += 1
        if user is not None:
            _user_callers[user] = _user_callers.get(user, 0) + 1
        return True


def _release_caller(user: int | None) -> None:
    global _active_callers  # noqa: PLW0603
    with _lock:
        _active_callers -= 1
        if user is not None:
            left = _user_callers[user] - 1
            if left:
                _user_callers[user] = left
            else:
                del _user_callers[user]


def _acquire_slot(user: int | None, deadline: float) -> bool:
    global _active_children  # noqa: PLW0603
    with _cond:
        while True:
            global_ok = _active_children < MAX_CHILDREN
            user_ok = user is None or _user_children.get(user, 0) < USER_CHILDREN
            if global_ok and user_ok:
                _active_children += 1
                if user is not None:
                    _user_children[user] = _user_children.get(user, 0) + 1
                return True
            remaining = deadline - monotonic()
            if remaining <= 0:
                return False
            _cond.wait(remaining)


def _release_slot_locked(user: int | None) -> None:
    global _active_children  # noqa: PLW0603
    _active_children -= 1
    if user is not None:
        left = _user_children[user] - 1
        if left:
            _user_children[user] = left
        else:
            del _user_children[user]


def _release_slot(user: int | None) -> None:
    with _cond:
        _release_slot_locked(user)
        _cond.notify_all()


def call(target: str, *args: object) -> Any:  # noqa: ANN401
    """Run `module:function(*args)` in the child. Its LookupError and ValueError are raised here."""
    key = hashlib.sha256(pickle.dumps((target, args))).hexdigest()
    hit = _lookup(key)
    if hit is not None:
        return pickle.loads(hit)  # noqa: S301
    user = requester.get()
    if not _acquire_caller(user):
        raise _busy()
    try:
        return _call_once(key, target, args, user)
    finally:
        _release_caller(user)


def _busy() -> IsolatedError:
    return IsolatedError("the server is busy reading other files; retry shortly", "busy")


def _lookup_locked(key: str) -> bytes | None:
    failed = _failures.get(key)
    if failed is not None and failed[0] > monotonic():
        raise IsolatedError(failed[1], failed[2])
    hit = _cache.get(key)
    if hit is not None:
        _cache.move_to_end(key)
    return hit


def _lookup(key: str) -> bytes | None:
    """The cached result; a recent crash or timeout of the same call is raised again."""
    with _lock:
        return _lookup_locked(key)


def _call_once(key: str, target: str, args: tuple, user: int | None) -> Any:  # noqa: ANN401
    """Identical calls in flight share one child; a throttled caller never blocks another user's slot."""
    global _active_children  # noqa: PLW0603
    deadline = monotonic() + WAIT_S
    while True:
        event: Event | None = None
        acquired = False
        with _cond:
            while True:
                hit = _lookup_locked(key)
                if hit is not None:
                    return pickle.loads(hit)  # noqa: S301
                if key in _inflight:
                    event = _inflight[key]
                    break
                global_ok = _active_children < MAX_CHILDREN
                user_ok = user is None or _user_children.get(user, 0) < USER_CHILDREN
                if global_ok and user_ok:
                    _active_children += 1
                    if user is not None:
                        _user_children[user] = _user_children.get(user, 0) + 1
                    event = _inflight[key] = Event()
                    acquired = True
                    break
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise _busy()
                _cond.wait(remaining)
        if acquired:
            try:
                return _run(key, target, args)
            finally:
                with _cond:
                    del _inflight[key]
                    _release_slot_locked(user)
                    _cond.notify_all()
                event.set()
        if not event.wait(max(0.0, deadline - monotonic())):
            raise _busy()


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
