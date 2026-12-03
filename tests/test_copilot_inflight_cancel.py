import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from threading import Event
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest

from axiom.copilot import agent, cancel_event
from axiom.copilot.gemini import GeminiClient
from axiom.copilot.tools import Scope
from axiom.services import copilot
from tests.copilot.test_agent import reply, text, tool


@pytest.fixture
def stopped(monkeypatch: pytest.MonkeyPatch) -> Iterator[Event]:
    for key in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    copilot._client.cache_clear()
    event = Event()
    token = cancel_event.set(event)
    try:
        yield event
    finally:
        cancel_event.reset(token)
        copilot._client.cache_clear()


@pytest.mark.parametrize("provider", ["ANTHROPIC", "OPENROUTER"])
@pytest.mark.parametrize("stop_at", ["chunk", "stall", "never"])
def test_copilot_closes_provider_stream(
    provider: str, stop_at: str, stopped: Event, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{provider}_API_KEY", "test-not-a-key")
    calls: list[dict[str, Any]] = []
    closed: list[bool] = []
    chunks_read: list[str] = []
    replies = iter([reply("tool_use", tool("element_detail", {})), reply("end_turn", text("Beam [[el:e1]]"))])

    def legacy_create(*args: Any, **kwargs: Any) -> SimpleNamespace:
        stopped.set()
        return reply("end_turn", text("Partial answer."))

    @asynccontextmanager
    async def stream(**kwargs: Any) -> AsyncIterator[_Stream]:
        calls.append({**kwargs, "messages": list(kwargs["messages"])})

        async def chunks() -> AsyncIterator[str]:
            chunks_read.append("partial")
            yield "partial"
            if stop_at != "never":
                stopped.set()
            if stop_at == "stall":
                await asyncio.wait_for(asyncio.Event().wait(), timeout=2)
            chunks_read.append("next")
            yield "next"
            assert stop_at == "never", "read past the first available chunk after Stop"

        async def final_message() -> SimpleNamespace:
            assert stop_at == "never", "read a final message after Stop"
            return next(replies)

        try:
            yield _Stream(chunks(), final_message)
        finally:
            closed.append(True)

    @asynccontextmanager
    async def sdk(**options: Any) -> AsyncIterator[SimpleNamespace]:
        if provider == "OPENROUTER":
            assert str(options["base_url"]).rstrip("/") == agent.OPENROUTER_URL
            assert options["auth_token"] == "test-not-a-key"
        else:
            assert options["api_key"] == "test-not-a-key"
        yield SimpleNamespace(messages=SimpleNamespace(stream=stream))

    monkeypatch.setattr(anthropic.resources.Messages, "create", legacy_create)
    monkeypatch.setattr(anthropic, "AsyncAnthropic", sdk)
    monkeypatch.setattr(agent, "run_tool", lambda *_: {"global_id": "e1", "name": "Beam"})

    answer = agent.ask(copilot._client(), Scope(None, 1), "What is here?")

    if stop_at == "never":
        assert answer == agent.Answer(
            "Beam [[el:e1]]",
            (agent.Citation("element", "e1", "Beam", None),),
            ({"name": "element_detail", "input": {}},),
            (),
            "end_turn",
        )
        assert len(calls) == len(closed) == 2
        assert calls[1]["messages"][-1]["content"][0]["tool_use_id"] == "t1"
    else:
        assert answer == agent.Answer("", (), (), (), "cancelled")
        assert len(calls) == len(closed) == 1
        assert chunks_read == (["partial"] if stop_at == "stall" else ["partial", "next"])


class _Stream:
    def __init__(
        self, chunks: AsyncIterator[str], final_message: Callable[[], Awaitable[SimpleNamespace]]
    ) -> None:
        self.get_final_message = final_message
        self.chunks = chunks

    def __aiter__(self) -> AsyncIterator[str]:
        return self.chunks


@pytest.mark.parametrize("stop_during_body", [True, False])
def test_copilot_gemini_cancels_the_http_request(
    stop_during_body: bool, stopped: Event, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-key")
    payload = {"candidates": [{"content": {"parts": [{"text": "Complete answer."}]}, "finishReason": "STOP"}]}
    sent: list[dict[str, Any]] = []
    closed: list[bool] = []

    def legacy_post(*args: Any, **kwargs: Any) -> dict[str, Any]:
        if stop_during_body:
            stopped.set()
        return payload

    class Body(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b"{"
            if stop_during_body:
                stopped.set()
                await asyncio.wait_for(asyncio.Event().wait(), timeout=2)
            yield json.dumps(payload).encode()[1:]

        async def aclose(self) -> None:
            closed.append(True)

    async def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith(":generateContent")
        assert request.headers["x-goog-api-key"] == "test-not-a-key"
        sent.append(json.loads(request.content))
        return httpx.Response(200, stream=Body())

    http_client = httpx.AsyncClient
    monkeypatch.setattr(GeminiClient, "post", legacy_post)
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **options: http_client(transport=httpx.MockTransport(handle), **options)
    )

    answer = agent.ask(copilot._client(), Scope(None, 1), "What is here?")

    expected = ("", "cancelled") if stop_during_body else ("Complete answer.", "end_turn")
    assert (answer.answer, answer.stop_reason) == expected
    assert answer.citations == answer.tool_calls == answer.unverified == ()
    assert len(sent) == len(closed) == 1
    assert sent[0]["contents"] == [{"role": "user", "parts": [{"text": "What is here?"}]}]
