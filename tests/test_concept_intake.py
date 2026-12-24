import logging
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.copilot import agent
from axiom.services import auth, copilot
from tests.copilot.test_agent import FakeClient, reply, text, tool

PROJECTS = "/api/v1/projects"
PROMPT = "Private Shed: 12 by 8 m, walls 3.5 m high and 250 мм thick, slab 18 см."
DEFAULTS = {
    "name": "Concept",
    "length_m": 8.0,
    "width_m": 6.0,
    "wall_height_m": 3.0,
    "wall_thickness_m": 0.2,
    "slab_thickness_m": 0.15,
}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")
    monkeypatch.setenv("AXIOM_COPILOT_MODEL", "test-model")
    monkeypatch.setattr(copilot, "LIMIT", copilot.Limiter(per_window=10, window_s=60.0))
    client = FakeClient()

    def configure(**options: object) -> FakeClient:
        assert options == {"max_retries": 0, "open_telemetry": False}
        return client

    monkeypatch.setattr(client, "with_options", configure, raising=False)
    monkeypatch.setattr(agent, "client_from_env", lambda: client)
    return client


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", copilot_egress=True)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        yield client


def _draft_url(client: TestClient, name: str = "Private project") -> str:
    response = client.post(PROJECTS, json={"name": name})
    assert response.status_code == 201, response.text
    return f"{PROJECTS}/{response.json()['id']}/concept-brief-drafts"


def test_full_brief_sends_only_trimmed_prompt_and_never_logs_it(
    client: TestClient, fake: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    proposed = {
        "name": "Private Shed",
        "length_m": 12,
        "width_m": 8,
        "wall_height_m": 3.5,
        "wall_thickness_m": 0.25,
        "slab_thickness_m": 0.18,
    }
    fake.responses.append(reply("tool_use", tool("propose_brief", proposed)))
    url = _draft_url(client)
    with caplog.at_level(logging.DEBUG):
        response = client.post(url, json={"prompt": f"  {PROMPT}  ", "consent": True})

    assert response.status_code == 200, response.text
    assert response.json() == {
        "brief": proposed,
        "source": dict.fromkeys(proposed, "prompt"),
        "errors": {},
        "unsupported": [],
        "model": "test-model",
    }
    (request,) = fake.requests
    assert request["model"] == "test-model"
    assert request["messages"] == [{"role": "user", "content": PROMPT}]
    assert request["tool_choice"] == {"type": "tool", "name": "propose_brief"}
    assert request["max_tokens"] <= 1024
    (schema,) = request["tools"]
    assert schema["name"] == "propose_brief"
    assert set(schema["input_schema"]["properties"]) == {*DEFAULTS, "unsupported"}
    assert not schema["input_schema"].get("required")
    assert "Private project" not in repr(request)
    assert PROMPT not in caplog.text
    assert "Private Shed" not in caplog.text
    assert client.get(url.removesuffix("concept-brief-drafts") + "models").json() == []


@pytest.mark.parametrize(
    ("proposed", "accepted", "error_fields"),
    [
        ({"length_m": 12}, {"length_m": 12}, set()),
        (
            {
                "name": " ",
                "length_m": 101,
                "width_m": "8",
                "wall_height_m": float("nan"),
                "wall_thickness_m": True,
                "slab_thickness_m": float("inf"),
            },
            {},
            set(DEFAULTS) - {"name"},  # a blank name means "not given", not an error
        ),
        ({"length_m": 2, "wall_thickness_m": 1}, {"length_m": 2}, {"wall_thickness_m"}),
        ({"width_m": 2, "wall_thickness_m": 1}, {"width_m": 2}, {"wall_thickness_m"}),
    ],
    ids=["partial", "invalid-fields", "interior-length", "interior-width"],
)
def test_defaults_and_field_errors(
    client: TestClient, fake: FakeClient, proposed: dict, accepted: dict, error_fields: set[str]
) -> None:
    fake.responses.append(reply("tool_use", tool("propose_brief", proposed)))
    response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 200, response.text
    out = response.json()
    assert out["brief"] == DEFAULTS | accepted
    assert out["source"] == {field: "prompt" if field in accepted else "default" for field in DEFAULTS}
    assert out["errors"].keys() == error_fields
    if error_fields == {"wall_thickness_m"}:
        assert "positive interior" in out["errors"]["wall_thickness_m"]


def test_unsupported_features_pass_through(client: TestClient, fake: FakeClient) -> None:
    features = ["roof", "терезелер"]
    fake.responses.append(reply("tool_use", tool("propose_brief", {"unsupported": features})))
    response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 200, response.text
    assert response.json()["unsupported"] == features


@pytest.mark.parametrize(
    "provider_reply",
    [
        reply("end_turn", text(PROMPT)),
        SimpleNamespace(error="malformed provider reply"),
        SimpleNamespace(content=[None]),
    ],
    ids=["text-only", "missing-content", "malformed-block"],
)
def test_reply_without_usable_tool_is_unavailable(
    client: TestClient, fake: FakeClient, provider_reply: SimpleNamespace
) -> None:
    fake.responses.append(provider_reply)
    response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "copilot_unavailable"
    assert PROMPT not in response.text
    assert len(fake.requests) == 1


def test_provider_error_stays_private_with_sdk_debug_logging(
    client: TestClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    requests = []

    def fail(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(500, json={"error": {"message": PROMPT}})

    with anthropic.Anthropic(
        api_key="test-not-a-key", http_client=httpx2.Client(transport=httpx2.MockTransport(fail))
    ) as sdk:
        monkeypatch.setattr(agent, "client_from_env", lambda: sdk)
        with caplog.at_level(logging.DEBUG):
            response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "copilot_unavailable"
    assert len(requests) == 1
    assert PROMPT not in response.text
    assert PROMPT not in caplog.text


@pytest.mark.parametrize(
    ("egress", "consent", "message"),
    [
        (False, True, "model egress disabled on this server"),
        (True, False, "model egress consent required for this request"),
    ],
)
def test_egress_and_consent_gates(
    tmp_path: Path, fake: FakeClient, egress: bool, consent: bool, message: str
) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", copilot_egress=egress)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": consent})
    assert response.status_code == 403
    assert response.json()["error"] == {"code": "copilot_forbidden", "message": message}
    assert not fake.requests


@pytest.mark.parametrize(
    "body",
    [
        {"prompt": PROMPT},
        {"prompt": PROMPT, "consent": "true"},
        {"prompt": PROMPT, "consent": True, "extra": 1},
        {"prompt": 12, "consent": True},
        {"prompt": "  ", "consent": True},
        {"prompt": "x" * 501, "consent": True},
    ],
)
def test_rejects_invalid_requests(client: TestClient, fake: FakeClient, body: dict) -> None:
    response = client.post(_draft_url(client), json=body)
    assert response.status_code == 422
    assert not fake.requests


def test_editor_can_draft_and_viewer_cannot(tmp_path: Path, fake: FakeClient) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True, copilot_egress=True)
    fake.responses.append(reply("tool_use", tool("propose_brief", {})))
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        owner = auth.create_user(engine, "owner")
        client.headers["Authorization"] = f"Bearer {auth.issue_token(engine, owner, max_days=90)}"
        url = _draft_url(client)
        project_id = auth.project_id_for_name(engine, "Private project")
        assert project_id is not None
        viewer = auth.create_user(engine, "viewer")
        editor = auth.create_user(engine, "editor")
        auth.set_member(engine, project_id, viewer, "viewer")
        auth.set_member(engine, project_id, editor, "editor")
        body = {"prompt": PROMPT, "consent": True}
        viewer_headers = {"Authorization": f"Bearer {auth.issue_token(engine, viewer, max_days=90)}"}
        editor_headers = {"Authorization": f"Bearer {auth.issue_token(engine, editor, max_days=90)}"}
        assert client.post(url, json=body, headers=viewer_headers).status_code == 403
        assert not fake.requests
        assert client.post(url, json=body, headers=editor_headers).status_code == 200


def test_missing_credentials_is_unavailable(
    client: TestClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "copilot_unavailable"
    assert not fake.requests


def test_busy_copilot_blocks_draft(client: TestClient, fake: FakeClient) -> None:
    with copilot.LIMIT.slot():
        response = client.post(_draft_url(client), json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "copilot_busy"
    assert not fake.requests


def test_unknown_project_rejects_before_model_call(client: TestClient, fake: FakeClient) -> None:
    response = client.post(f"{PROJECTS}/999/concept-brief-drafts", json={"prompt": PROMPT, "consent": True})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert not fake.requests


def test_blank_or_null_fields_count_as_omitted(client: TestClient, fake: FakeClient) -> None:
    proposed = {"name": " ", "length_m": 12, "width_m": None}
    fake.responses.append(reply("tool_use", tool("propose_brief", proposed)))
    response = client.post(_draft_url(client), json={"prompt": "a 12 m shed", "consent": True})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["errors"] == {}
    assert body["brief"] == DEFAULTS | {"length_m": 12}
    assert body["source"] == {field: "prompt" if field == "length_m" else "default" for field in DEFAULTS}


def test_fully_parsed_prompt_never_calls_the_model_or_needs_egress(tmp_path: Path, fake: FakeClient) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", copilot_egress=False)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        response = client.post(
            _draft_url(client), json={"prompt": "12 x 8 m, walls 3 m high", "consent": False}
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["model"] == "local parser"
    assert body["brief"] == DEFAULTS | {"length_m": 12, "width_m": 8, "wall_height_m": 3}
    assert body["source"]["wall_thickness_m"] == "default"
    assert not fake.requests


def test_parser_values_still_go_through_validation(client: TestClient, fake: FakeClient) -> None:
    response = client.post(_draft_url(client), json={"prompt": "200 x 8 m", "consent": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body["errors"]) == {"length_m"}
    assert body["brief"]["length_m"] == DEFAULTS["length_m"]
    assert not fake.requests
