import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.copilot.agent import SYSTEM
from axiom.services import copilot, revisions
from tests.copilot.test_agent import FakeClient, reply, text, tool
from tests.fixtures.factory import stable_guid

V1 = "/api/v1"
QUERY = f"{V1}/copilot/query"
GLOBAL_ID = stable_guid("W1")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(copilot, "available", lambda: True)
    monkeypatch.setattr(copilot, "LIMIT", copilot.Limiter(per_window=10, window_s=60.0))
    fake = FakeClient(reply("end_turn", text("No models yet.")))
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'copilot.db'}", copilot_egress=True)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        yield client


@pytest.fixture
def revision(client: TestClient, ifc_path: Callable[[str], Path]) -> tuple[int, int]:
    project_id = client.post(f"{V1}/projects", json={"name": "Structure"}).json()["id"]
    model_id = client.post(f"{V1}/projects/{project_id}/models", json={"name": "Model"}).json()["id"]
    app = client.app
    ingested = revisions.ingest(
        app.state.engine, model_id, ifc_path("clean"), files_dir=app.state.settings.files_dir
    )
    return project_id, ingested.revision_id


def test_copilot_context_is_in_system_message_and_defaults_tool_revision(
    client: TestClient, revision: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id, revision_id = revision
    question = "q" * 2000
    fake = FakeClient(
        reply("tool_use", tool("element_detail", {"global_id": GLOBAL_ID})),
        reply("end_turn", text(f"W1 [[el:{GLOBAL_ID}]]")),
    )
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    response = client.post(
        QUERY,
        json={
            "project_id": project_id,
            "revision_id": revision_id,
            "element_global_id": GLOBAL_ID,
            "question": question,
            "consent": True,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["citations"][0]["revision_id"] == revision_id
    request = fake.requests[0]
    assert request["messages"] == [{"role": "user", "content": question}]
    context = json.loads(request["system"][1]["text"].removeprefix("Page context: ").split("\n", 1)[0])
    assert context == {"revision_id": revision_id, "element_global_id": GLOBAL_ID}
    detail = next(schema for schema in request["tools"] if schema["name"] == "element_detail")
    assert detail["input_schema"]["required"] == ["global_id"]


def test_copilot_rejects_revision_from_another_project(client: TestClient, revision: tuple[int, int]) -> None:
    other = client.post(f"{V1}/projects", json={"name": "Other"}).json()["id"]
    response = client.post(
        QUERY, json={"project_id": other, "revision_id": revision[1], "question": "Explain", "consent": True}
    )
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("include_revision", [False, True])
def test_copilot_rejects_invalid_element_context(
    client: TestClient, revision: tuple[int, int], include_revision: bool
) -> None:
    project_id, revision_id = revision
    context = (
        {"revision_id": revision_id, "element_global_id": "invalid"}
        if include_revision
        else {"element_global_id": GLOBAL_ID}
    )
    response = client.post(
        QUERY, json={"project_id": project_id, "question": "Explain", "consent": True, **context}
    )
    assert response.status_code == 422, response.text


def test_copilot_without_context_keeps_existing_input(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeClient(reply("end_turn", text("No models yet.")))
    monkeypatch.setattr(copilot, "_client", lambda: fake)
    project_id = client.post(f"{V1}/projects", json={"name": "Structure"}).json()["id"]
    response = client.post(
        QUERY, json={"project_id": project_id, "question": "What is here?", "consent": True}
    )
    assert response.status_code == 200, response.text
    assert response.json()["answer"] == "No models yet."
    request = fake.requests[0]
    assert [block["text"] for block in request["system"]] == [SYSTEM]
    assert request["messages"] == [{"role": "user", "content": "What is here?"}]
    detail = next(schema for schema in request["tools"] if schema["name"] == "element_detail")
    assert detail["input_schema"]["required"] == ["revision_id", "global_id"]
