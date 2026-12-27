"""Copilot service with server egress and request consent gates."""

from __future__ import annotations

import asyncio
import functools
import logging
import threading
import time
from collections import deque
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
from sqlalchemy import Engine

from axiom.auth import Role, User
from axiom.copilot import agent, cancel_event
from axiom.copilot.gemini import GeminiClient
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
    """Per user (None: sign-in off): one query in flight and at most `per_window` started per `window_s`;
    all users together stay under the `total_*` ceilings. Each query is a multi-call tool loop, so this
    caps model spend and a runaway client. Process-local: one API worker (D-26)."""

    def __init__(
        self,
        per_window: int,
        window_s: float,
        clock: Callable[[], float] = time.monotonic,
        *,
        total_running: int = 4,
        total_per_window: int | None = None,
    ):
        self._per_window, self._window_s, self._clock = per_window, window_s, clock
        self._total_running = total_running
        self._total_per_window = total_per_window or 3 * per_window
        self._started: deque[tuple[float, int | None]] = deque()
        self._lock = threading.Lock()
        self._running: set[int | None] = set()

    @contextmanager
    def slot(self, user_id: int | None = None) -> Iterator[None]:
        with self._lock:
            now = self._clock()
            while self._started and now - self._started[0][0] >= self._window_s:
                self._started.popleft()
            if user_id in self._running:
                raise CopilotBusyError("another copilot question is still being answered")
            if len(self._running) >= self._total_running:
                raise CopilotBusyError("the copilot is busy with other questions; wait a moment")
            if sum(u == user_id for _, u in self._started) >= self._per_window:
                raise CopilotBusyError(
                    f"copilot limit is {self._per_window} questions per minute; wait a moment"
                )
            if len(self._started) >= self._total_per_window:
                raise CopilotBusyError("the server's copilot limit is reached; wait a moment")
            self._started.append((now, user_id))
            self._running.add(user_id)
        try:
            yield
        finally:
            with self._lock:
                self._running.discard(user_id)


LIMIT = Limiter(per_window=10, window_s=60.0)


def available() -> bool:
    return agent.has_credentials()


def status(egress: bool) -> dict:
    return {"available": egress and available(), "egress_enabled": egress, "model": agent.model_name()}


@functools.cache
def _client() -> Any:
    client = agent.client_from_env()

    def create(**kwargs: Any) -> Any:
        stopped = cancel_event.get()
        if stopped is None:
            return client.messages.create(**kwargs)
        request = (
            client.messages.create_async(**kwargs)
            if isinstance(client, GeminiClient)
            else _stream_message(client, stopped, **kwargs)
        )
        return asyncio.run(_cancel_on_stop(request, stopped))

    return SimpleNamespace(messages=SimpleNamespace(create=create))


async def _stream_message(client: anthropic.Anthropic, stopped: threading.Event, **kwargs: Any) -> Any:
    async with (
        anthropic.AsyncAnthropic(
            api_key=client.api_key,
            auth_token=client.auth_token,
            base_url=client.base_url,
            timeout=client.timeout,
            max_retries=client.max_retries,
        ) as sdk,
        sdk.messages.stream(**kwargs) as stream,
    ):
        async for _ in stream:
            if stopped.is_set():
                return None
        return await stream.get_final_message()


async def _cancel_on_stop(request: Coroutine[Any, Any, Any], stopped: threading.Event) -> Any:
    task = asyncio.create_task(request)
    # Check even when the provider is silent, including before response headers arrive.
    while not stopped.is_set():
        done, _ = await asyncio.wait((task,), timeout=0.05)
        if done and not stopped.is_set():
            return task.result()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return None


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
        with LIMIT.slot(user.id if user else None):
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
