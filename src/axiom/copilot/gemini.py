"""Gemini behind the Anthropic Messages interface the copilot loop already speaks.

Messages calls return .content blocks (text / tool_use) and .stop_reason. The API key goes in
the x-goog-api-key header so it stays out of URL logs.
"""

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

import anthropic
import httpx

log = logging.getLogger(__name__)
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.5-flash"
_DROP_SCHEMA_KEYS = {"additionalProperties", "strict", "$schema"}  # not in Gemini's OpenAPI subset


class GeminiError(anthropic.AnthropicError):
    """Raised for HTTP or payload failures so existing `except anthropic.AnthropicError` paths apply."""


@dataclass
class Block:
    type: str  # "text" | "tool_use"
    text: str = ""
    id: str = ""
    name: str = ""
    input: dict[str, Any] = field(default_factory=dict)
    part: dict[str, Any] = field(default_factory=dict)  # raw Gemini part, echoed back (thought signatures)


@dataclass
class Response:
    content: list[Block]
    stop_reason: str


def _schema(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _schema(v) for k, v in node.items() if k not in _DROP_SCHEMA_KEYS}
    if isinstance(node, list):
        return [_schema(v) for v in node]
    return node


def _system_text(system: Any) -> str:
    if isinstance(system, str):
        return system
    return "\n\n".join(b.get("text", "") for b in system or [])


def _parts(content: Any, names: dict[str, str]) -> list[dict[str, Any]]:
    """One Anthropic message content (str, Blocks we returned, or tool_result dicts) → Gemini parts."""
    if isinstance(content, str):
        return [{"text": content}]
    parts = []
    for item in content:
        if isinstance(item, Block):
            if item.type == "tool_use":
                names[item.id] = item.name
            parts.append(item.part or {"text": item.text})
        elif item.get("type") == "tool_result":
            body = {"content": item.get("content", ""), "is_error": bool(item.get("is_error"))}
            name = names.get(item["tool_use_id"], "tool")
            parts.append({"functionResponse": {"name": name, "response": body}})
        elif item.get("type") == "text":
            parts.append({"text": item["text"]})
    return parts


def _contents(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names: dict[str, str] = {}
    return [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": _parts(m["content"], names)}
        for m in messages
    ]


def _response(data: dict[str, Any]) -> Response:
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason")
        return Response([], "refusal" if reason else "end_turn")
    cand = candidates[0]
    blocks = []
    for i, part in enumerate((cand.get("content") or {}).get("parts") or []):
        if call := part.get("functionCall"):
            blocks.append(
                Block(
                    "tool_use",
                    id=f"call_{i}_{call['name']}",
                    name=call["name"],
                    input=call.get("args") or {},
                    part=part,
                )
            )
        elif "text" in part and not part.get("thought"):
            blocks.append(Block("text", text=part["text"], part=part))
    finish = cand.get("finishReason", "STOP")
    if any(b.type == "tool_use" for b in blocks):
        stop = "tool_use"
    elif finish == "MAX_TOKENS":
        stop = "max_tokens"
    elif finish in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}:
        stop = "refusal"
    else:
        stop = "end_turn"
    return Response(blocks, stop)


class _Messages:
    def __init__(self, client: "GeminiClient") -> None:
        self._client = client

    def create(self, *, model: str, **kwargs: Any) -> Response:
        return _response(self._client.post(model, self._body(**kwargs)))

    async def create_async(self, *, model: str, **kwargs: Any) -> Response:
        return _response(await self._client.post_async(model, self._body(**kwargs)))

    @staticmethod
    def _body(
        *,
        max_tokens: int,
        system: Any = None,
        tools: list[dict] | None = None,
        messages: list[dict[str, Any]],
        tool_choice: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "contents": _contents(messages),
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": _system_text(system)}]}
        if tools:
            decls = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": _schema(t["input_schema"]),
                }
                for t in tools
            ]
            body["tools"] = [{"functionDeclarations": decls}]
        if tool_choice and tool_choice.get("type") == "tool":
            body["toolConfig"] = {
                "functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool_choice["name"]]}
            }
        return body


class GeminiClient:
    def __init__(self, api_key: str, timeout: float = 60.0) -> None:
        self._headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
        self._timeout = timeout
        self.messages = _Messages(self)

    def with_options(self, **_: Any) -> "GeminiClient":
        return self  # retries/telemetry options are Anthropic SDK specific; one plain attempt here

    def post(self, model: str, body: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            API.format(model=model),
            data=json.dumps(body).encode(),
            method="POST",
            headers=self._headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:  # noqa: S310 - fixed https host
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            log.warning("gemini HTTP %s: %s", e.code, detail)
            raise GeminiError(f"Gemini API returned HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            raise GeminiError(f"Gemini API request failed: {e}") from e

    async def post_async(self, model: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(API.format(model=model), json=body, headers=self._headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            code = e.response.status_code
            log.warning("gemini HTTP %s: %s", code, e.response.text[:300])
            raise GeminiError(f"Gemini API returned HTTP {code}") from e
        except (httpx.RequestError, json.JSONDecodeError) as e:
            raise GeminiError(f"Gemini API request failed: {e}") from e
