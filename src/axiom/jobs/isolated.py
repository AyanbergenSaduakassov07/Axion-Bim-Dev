"""Synchronous reads of untrusted files in the job child, cached by their arguments.

The arguments carry the content-addressed path (files/<sha256>.ifc) or the uploaded bytes, so the cache key
changes exactly when the input does.
"""

from __future__ import annotations

import hashlib
import importlib
import pickle  # noqa: S403 - our own values, round-tripped in process
from collections import OrderedDict
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Any

from axiom.config import Settings
from axiom.jobs import runner

TIMEOUT_S = 120.0  # a request is waiting, so shorter than the background job limit
MAX_CHILDREN = 2
CACHE_BYTES = 64 * 1024 * 1024
_SETTINGS = Settings(Path("."), "sqlite://", job_timeout_s=TIMEOUT_S)  # the tasks read no database
_slots = BoundedSemaphore(MAX_CHILDREN)
_lock = Lock()
_cache: OrderedDict[str, bytes] = OrderedDict()


class IsolatedError(Exception):
    """The child crashed, ran out of time or memory, or failed unexpectedly."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def call(target: str, *args: object) -> Any:  # noqa: ANN401
    """Run `module:function(*args)` in the child. Its LookupError and ValueError are raised here."""
    key = hashlib.sha256(pickle.dumps((target, args))).hexdigest()
    with _lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
    if hit is not None:
        return pickle.loads(hit)  # noqa: S301
    with _slots:
        result, error, code = runner._run(f"{__name__}:_task", {"call": target, "args": args}, _SETTINGS)
    if error is not None:
        raise IsolatedError(error, code or "internal_error")
    ok, value = result
    if not ok:
        raise value
    _remember(key, pickle.dumps(value))
    return value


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
