import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from starlette import types

from axiom.api import create_app
from axiom.config import Settings
from axiom.copilot import agent
from axiom.copilot.tools import Scope
from axiom.services import copilot
from tests.copilot.test_agent import FakeClient, reply, text, tool

QUERY_PATH = "/api/v1/copilot/query"


@pytest.fixture
def disconnect_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Callable[[], None]]]:
    app = create_app(
        Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", copilot_egress=True),
        run_jobs=False,
    )
    disconnect_requested, disconnect_observed = asyncio.Event(), Event()
    request_receive = Request.receive

    def observe_receive(request: Request) -> types.Receive:
        receive = request_receive.__get__(request)

        async def receive_observed() -> types.Message:
            message = await receive()
            if message["type"] == "http.disconnect":
                # Resume the worker after the route has handled the disconnect.
                asyncio.get_running_loop().call_soon(disconnect_observed.set)
            return message

        return receive_observed if type(request) is Request else receive

    async def app_with_disconnect(scope: types.Scope, receive: types.Receive, send: types.Send) -> None:
        body_received = False

        async def receive_with_disconnect() -> types.Message:
            nonlocal body_received
            if body_received:
                await disconnect_requested.wait()
                return {"type": "http.disconnect"}
            message = await receive()
            body_received = not message.get("more_body", False)
            return message

        await app(scope, receive_with_disconnect if scope.get("path") == QUERY_PATH else receive, send)

    def disconnect() -> None:
        assert client.portal is not None
        client.portal.call(disconnect_requested.set)
        assert disconnect_observed.wait(timeout=2), "the route did not receive the disconnect"

    monkeypatch.setattr(Request, "receive", property(observe_receive))
    with TestClient(app_with_disconnect) as client:
        yield client, disconnect


@pytest.mark.parametrize(
    ("disconnect_during", "tool_count", "expected_tools"),
    [("model", 1, 0), ("tool", 2, 1), ("tool", 1, 1)],
)
def test_copilot_disconnect_stops_followup_work(
    disconnect_client: tuple[TestClient, Callable[[], None]],
    monkeypatch: pytest.MonkeyPatch,
    disconnect_during: str,
    tool_count: int,
    expected_tools: int,
) -> None:
    client, disconnect = disconnect_client

    fake = FakeClient(
        reply("tool_use", *(tool("project_summary", {}, f"t{i}") for i in range(tool_count))),
        reply("end_turn", text("No models.")),
    )

    def model_call(**kwargs: Any) -> SimpleNamespace:
        if disconnect_during == "model" and not fake.requests:
            disconnect()
        return fake.create(**kwargs)

    tools_run = []
    run_tool = agent.run_tool

    def tool_call(scope: Scope, name: str, args: dict) -> Any:
        tools_run.append(name)
        if disconnect_during == "tool" and len(tools_run) == 1:
            disconnect()
        return run_tool(scope, name, args)

    monkeypatch.setattr(fake, "messages", SimpleNamespace(create=model_call))
    monkeypatch.setattr(agent, "run_tool", tool_call)
    monkeypatch.setattr(copilot, "available", lambda: True)
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    monkeypatch.setattr(copilot, "LIMIT", copilot.Limiter(per_window=10, window_s=60.0))

    project_id = client.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    client.post(QUERY_PATH, json={"project_id": project_id, "question": "What is here?", "consent": True})

    assert len(fake.requests) == 1
    assert tools_run == ["project_summary"] * expected_tools
