"""Stop aborts a real in-flight HTTP request: real Anthropic SDK / httpx against a local stalling server."""

import json
import socket
import threading
import time
from collections.abc import Iterator
from threading import Event

import pytest

from axiom.copilot import cancel_event, gemini
from axiom.services import copilot

ABORT_WITHIN_S = 2.0
SSE_START = {
    "type": "message_start",
    "message": {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "m",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 0},
    },
}


class StallingServer:
    """Answers one request with `head` (headers, maybe one chunk), then waits for the client to hang up."""

    def __init__(self, head: bytes) -> None:
        self.head = head
        self.sent = Event()
        self.closed = Event()
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        conn, _ = self.sock.accept()
        with conn:
            conn.recv(65536)
            conn.sendall(self.head)
            self.sent.set()
            conn.settimeout(10)
            try:
                while conn.recv(4096):
                    pass
            except OSError:
                pass
            self.closed.set()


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


def _run_and_stop(server: StallingServer, stopped: Event) -> object:
    result: list[object] = []
    ctx_event = stopped

    def call() -> None:
        token = cancel_event.set(ctx_event)  # ContextVars do not cross into a new thread
        try:
            result.append(
                copilot._client().messages.create(
                    model="m", max_tokens=16, messages=[{"role": "user", "content": "hi"}]
                )
            )
        finally:
            cancel_event.reset(token)

    worker = threading.Thread(target=call, daemon=True)
    worker.start()
    assert server.sent.wait(5), "request never reached the server"
    started = time.monotonic()
    stopped.set()
    worker.join(ABORT_WITHIN_S)
    assert not worker.is_alive(), "create() kept waiting after Stop"
    assert server.closed.wait(ABORT_WITHIN_S), "HTTP connection stayed open after Stop"
    assert time.monotonic() - started < ABORT_WITHIN_S
    return result[0]


def test_anthropic_sdk_stream_is_aborted(stopped: Event, monkeypatch: pytest.MonkeyPatch) -> None:
    event = f"event: message_start\ndata: {json.dumps(SSE_START)}\n\n".encode()
    head = (
        b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n"
        + f"{len(event):x}\r\n".encode()
        + event
        + b"\r\n"
    )
    server = StallingServer(head)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.port}")
    assert _run_and_stop(server, stopped) is None


def test_gemini_request_is_aborted_before_body(stopped: Event, monkeypatch: pytest.MonkeyPatch) -> None:
    server = StallingServer(
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 999\r\n\r\n"
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-key")
    monkeypatch.setattr(gemini, "API", f"http://127.0.0.1:{server.port}/{{model}}")
    assert _run_and_stop(server, stopped) is None
