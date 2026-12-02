from axiom.copilot import agent
from axiom.copilot.gemini import GeminiClient

TOOLS = [
    {
        "name": "list_projects",
        "description": "d",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    }
]


def test_provider_order_prefers_anthropic_then_openrouter_then_gemini(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert not agent.has_credentials()
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-key")
    assert agent.has_credentials() and agent.model_name().startswith("gemini")
    assert isinstance(agent.client_from_env(), GeminiClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")
    assert not isinstance(agent.client_from_env(), GeminiClient)


def test_tool_round_trip_translates_both_directions(monkeypatch):
    sent: list[dict] = []
    replies = iter(
        [
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "functionCall": {"name": "list_projects", "args": {}},
                                    "thoughtSignature": "sig",
                                }
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
            {
                "candidates": [
                    {"content": {"parts": [{"text": "There is one project."}]}, "finishReason": "STOP"}
                ]
            },
        ]
    )
    client = GeminiClient("test-not-a-key")
    monkeypatch.setattr(client, "post", lambda model, body: (sent.append(body), next(replies))[1])

    first = client.messages.create(
        model="m",
        max_tokens=100,
        system=[{"type": "text", "text": "sys"}],
        tools=TOOLS,
        messages=[{"role": "user", "content": "hi"}],
    )
    assert first.stop_reason == "tool_use" and first.content[0].name == "list_projects"
    assert "additionalProperties" not in sent[0]["tools"][0]["functionDeclarations"][0]["parameters"]
    assert sent[0]["systemInstruction"]["parts"][0]["text"] == "sys"

    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": first.content},
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": first.content[0].id, "content": "[]"}],
        },
    ]
    final = client.messages.create(model="m", max_tokens=100, tools=TOOLS, messages=history)
    model_turn, tool_turn = sent[1]["contents"][1], sent[1]["contents"][2]
    assert model_turn == {
        "role": "model",
        "parts": [{"functionCall": {"name": "list_projects", "args": {}}, "thoughtSignature": "sig"}],
    }
    assert tool_turn["parts"][0]["functionResponse"]["name"] == "list_projects"
    assert (final.stop_reason, final.content[0].text) == ("end_turn", "There is one project.")
