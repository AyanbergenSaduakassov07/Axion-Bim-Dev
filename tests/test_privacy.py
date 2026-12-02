import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import load_settings
from axiom.copilot import agent, tools
from axiom.extract.snapshot import Element, PropertyValue
from axiom.findings import Finding
from axiom.services import copilot
from axiom.vocab import FieldPath, get_pack
from tests.copilot.test_agent import FakeClient, reply, text, tool

V1 = "/api/v1"


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AXIOM_DB_URL", f"sqlite:///{tmp_path / 'privacy.db'}")
    monkeypatch.setattr(copilot, "LIMIT", copilot.Limiter(per_window=10, window_s=60))
    return TestClient(create_app(load_settings(), run_jobs=False))


def test_egress_off_by_default_even_with_key_and_consent(tmp_path, monkeypatch):
    monkeypatch.delenv("AXIOM_COPILOT_EGRESS", raising=False)
    fake = FakeClient()
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    with _client(tmp_path, monkeypatch) as client:
        status = client.get(f"{V1}/copilot").json()
        assert not status["egress_enabled"] and not status["available"]
        body = {"project_id": 1, "question": "q", "consent": True}
        response = client.post(f"{V1}/copilot/query", json=body)
        assert response.status_code == 403
        assert response.json()["error"]["message"] == "model egress disabled on this server"
        assert fake.requests == []


@pytest.mark.parametrize("enabled", ["on", "1", "true"])
def test_consent_is_required_for_each_request(tmp_path, monkeypatch, enabled):
    monkeypatch.setenv("AXIOM_COPILOT_EGRESS", enabled)
    fake = FakeClient(reply("end_turn", text("ok")))
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    with _client(tmp_path, monkeypatch) as client:
        status = client.get(f"{V1}/copilot").json()
        assert status["egress_enabled"] and status["available"]
        pid = client.post(f"{V1}/projects", json={"name": "Demo"}).json()["id"]
        body = {"project_id": pid, "question": "q"}
        assert client.post(f"{V1}/copilot/query", json=body).status_code == 403
        assert client.post(f"{V1}/copilot/query", json=body | {"consent": True}).status_code == 200
        assert client.post(f"{V1}/copilot/query", json=body | {"consent": False}).status_code == 403
        assert len(fake.requests) == 1


def test_element_and_finding_tool_results_redact_ifc_text_before_egress(monkeypatch):
    secret = "confidential-ifc-text"
    element = Element.model_construct(
        global_id="model-id",
        name="C1",
        ifc_class="IfcColumn",
        storey_global_id="storey-id",
        description=secret,
        properties=(PropertyValue(pset="Pset_Custom", name="Note", value=secret),),
    )
    finding = Finding.model_construct(
        identity_key="finding-id",
        rule_id="IDS:CHECK",
        rule_version="1",
        status="fail",
        severity="high",
        global_id="model-id",
        element_name="C1",
        ifc_class="IfcColumn",
        expected=secret,
        actual=secret,
        message=secret,
        evidence={"description": secret},
    )
    monkeypatch.setattr(tools, "_require_revision", lambda *_: {"latest_audit_id": 1})
    monkeypatch.setattr(tools.browse, "get_element", lambda *_: element)
    monkeypatch.setattr(tools.browse, "findings", lambda *_, **__: [finding])
    fake = FakeClient(
        reply(
            "tool_use",
            tool("element_detail", {"revision_id": 1, "global_id": "model-id"}, "detail"),
            tool("finding_detail", {"revision_id": 1, "identity_key": "finding-id"}, "finding"),
        ),
        reply("end_turn", text("ok")),
    )
    agent.ask(fake, tools.Scope(None, 1), "q")
    detail, finding_out = [block["content"] for block in fake.requests[1]["messages"][-1]["content"]]
    assert secret not in detail and secret not in finding_out
    assert json.loads(detail)["data"] == {
        "global_id": "model-id",
        "name": "C1",
        "ifc_class": "IfcColumn",
        "storey_global_id": "storey-id",
    }
    assert json.loads(finding_out)["data"]["identity_key"] == "finding-id"


@pytest.mark.parametrize(
    "references",
    [
        {"select": ["description"]},
        {"where": [{"field": "description", "op": "contains", "value": "sample"}]},
        {"aggregate": {"fn": "count", "field": "description"}},
    ],
)
def test_typed_query_blocks_descriptions_even_through_filters_and_aggregates(monkeypatch, references):
    pack = get_pack("synthetic-structural@1.0.0")
    field = replace(
        pack.field("name"), id="description", path=FieldPath(kind="attribute", name="description")
    )
    monkeypatch.setattr(tools, "get_pack", lambda _: replace(pack, fields=(*pack.fields, field)))
    args = {"pack": pack.ref, "revision_id": 1, "term": "column"} | references
    with pytest.raises(tools.ToolError, match="IFC descriptions are unavailable"):
        tools.run_tool(tools.Scope(None, 1), "typed_query", args)


def test_tool_result_and_question_caps_apply_across_rounds_and_citation_retry(monkeypatch):
    def run(_scope, name, _args):
        if name == "bad":
            raise tools.ToolError("Z" * 100_000)
        return {"items": [{"name": "Ж" * 12_000}, {"global_id": "hidden-id"}]}

    monkeypatch.setattr(agent, "run_tool", run)
    fake = FakeClient(
        reply("tool_use", tool("big", {}, "t1"), tool("bad", {}, "t2")),
        reply("end_turn", text("[[el:hidden-id]]")),
        reply("tool_use", tool("big", {}, "t3"), tool("big", {}, "t4"), tool("bad", {}, "t5")),
        reply("end_turn", text("[[el:hidden-id]]")),
    )
    outcome = agent.ask(fake, tools.Scope(None, 1), "q")
    results = [
        block
        for message in fake.requests[-1]["messages"]
        if isinstance(message["content"], list)
        for block in message["content"]
        if isinstance(block, dict) and block["type"] == "tool_result"
    ]
    contents = [r["content"] for r in results]
    assert len(contents) == 5
    assert all(len(s) <= tools.MAX_TOOL_RESULT_CHARS for s in contents)
    assert sum(map(len, contents)) == agent.MAX_TOOL_CHARS_PER_QUESTION
    assert tools.TRUNCATED in contents[0] and tools.TRUNCATED in contents[1] and results[1]["is_error"]
    assert outcome.unverified == ("hidden-id",)
