"""Copilot service with server egress and request consent gates."""

from __future__ import annotations

import functools
import logging
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import anthropic
from sqlalchemy import Engine

from axiom.auth import Role, User
from axiom.copilot import agent
from axiom.copilot.tools import Scope
from axiom.repo.scope import project_of
from axiom.services import browse

log = logging.getLogger(__name__)


class CopilotUnavailableError(RuntimeError):
    """No key configured, or the model service failed; the API answers 503."""


class CopilotBusyError(RuntimeError):
    """A query is already running, or the per-minute budget is spent; the API answers 429."""


class CopilotForbiddenError(RuntimeError):
    """Model egress is disabled or the request lacks consent."""


class Limiter:
    """One query in flight and at most `per_window` started per `window_s` (each query is a multi-call
    tool loop, so this caps model spend and a runaway client). Process-local: one API worker (D-26)."""

    def __init__(self, per_window: int, window_s: float, clock: Callable[[], float] = time.monotonic):
        self._per_window, self._window_s, self._clock = per_window, window_s, clock
        self._started: deque[float] = deque()
        self._lock = threading.Lock()
        self._running = False

    @contextmanager
    def slot(self) -> Iterator[None]:
        with self._lock:
            now = self._clock()
            while self._started and now - self._started[0] >= self._window_s:
                self._started.popleft()
            if self._running:
                raise CopilotBusyError("another copilot question is still being answered")
            if len(self._started) >= self._per_window:
                raise CopilotBusyError(
                    f"copilot limit is {self._per_window} questions per minute; wait a moment"
                )
            self._started.append(now)
            self._running = True
        try:
            yield
        finally:
            with self._lock:
                self._running = False


LIMIT = Limiter(per_window=10, window_s=60.0)


def available() -> bool:
    return agent.has_credentials()


def status(egress: bool) -> dict:
    return {"available": egress and available(), "egress_enabled": egress, "model": agent.model_name()}


@functools.cache
def _client() -> Any:
    return agent.client_from_env()


def query(
    engine: Engine,
    project_id: int,
    question: str,
    history: list[tuple[str, str]] | None = None,
    *,
    egress: bool,
    consent: bool,
    files_dir: Path | None = None,
    role: Role = "owner",
    user: User | None = None,
    revision_id: int | None = None,
    element_global_id: str | None = None,
) -> agent.Answer:
    if revision_id is not None and project_of(engine, "revision", revision_id) != project_id:
        raise LookupError("resource not found")
    if not egress:
        raise CopilotForbiddenError("model egress disabled on this server")
    if not consent:
        raise CopilotForbiddenError("model egress consent required for this request")
    if not available():
        raise CopilotUnavailableError("copilot is disabled: ANTHROPIC_API_KEY is not set")
    browse.list_models(engine, project_id)  # LookupError -> 404 for an unknown project
    try:
        with LIMIT.slot():
            scope = Scope(
                engine,
                project_id,
                files_dir,
                role=role,
                actor_name=user.name if user else "local",
                revision_id=revision_id,
                element_global_id=element_global_id,
            )
            return agent.ask(_client(), scope, question, history=history or ())
    except anthropic.APIError as e:
        log.exception("copilot model call failed")
        raise CopilotUnavailableError("the model service failed; try again later") from e
