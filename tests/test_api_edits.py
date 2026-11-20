from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_api import V1, _model, _upload
from tests.test_api import client as shared_client

client = shared_client


@pytest.fixture
def edit_target(client: TestClient, ifc_path: Callable[[str], Path]) -> tuple[int, dict]:
    model_id = _model(client)
    job = _upload(client, model_id, ifc_path("rev2"))
    assert job["status"] == "done", job
    revision_id = job["result"]["revision_id"]
    page = client.get(f"{V1}/revisions/{revision_id}/elements", params={"search": "W5"}).json()
    wall = next(element for element in page["items"] if element["name"] == "W5")
    return model_id, {
        "kind": "set_property",
        "step_id": wall["step_id"],
        "global_id": wall["global_id"],
        "pset": "Pset_WallCommon",
        "name": "FireRating",
        "expected": "REI90",
        "value": "REI120",
    }


def _propose(client: TestClient, target: tuple[int, dict]) -> dict:
    model_id, operation = target
    response = client.post(f"{V1}/models/{model_id}/edits", json=operation)
    assert response.status_code == 201, response.text
    return response.json()


def _approve(client: TestClient, action: dict) -> None:
    response = client.post(
        f"{V1}/edits/{action['id']}/approve", json={"preview_digest": action["preview_digest"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "approved"
    assert response.json()["approved_by"] == "local"


def test_propose_edit(client: TestClient, edit_target: tuple[int, dict]) -> None:
    model_id, operation = edit_target
    model_url = f"{V1}/models/{model_id}"
    before = client.get(f"{model_url}/revisions").json()

    action = _propose(client, edit_target)
    action_url = f"{V1}/edits/{action['id']}"
    assert set(action) == {
        "id",
        "model_id",
        "state",
        "base_revision_id",
        "result_revision_id",
        "preview",
        "preview_digest",
        "proposed_by",
        "approved_by",
        "undo_of",
        "error_code",
        "created_at",
        "approved_at",
        "applied_at",
    }
    assert action["state"] == "proposed" and action["proposed_by"] == "local"
    assert action["approved_by"] is None
    assert action["model_id"] == model_id and action["base_revision_id"] == before[0]["id"]
    assert action["preview"] == {
        "step_id": operation["step_id"],
        "global_id": operation["global_id"],
        "path": "property:Pset_WallCommon.FireRating",
        "before": "REI90",
        "after": "REI120",
    }
    assert client.get(f"{model_url}/edits").json() == [action]
    assert client.get(action_url).json() == action


def test_approve_apply_and_undo_edit(client: TestClient, edit_target: tuple[int, dict]) -> None:
    model_id, _ = edit_target
    revisions_url = f"{V1}/models/{model_id}/revisions"
    before = client.get(revisions_url).json()
    action = _propose(client, edit_target)
    action_url = f"{V1}/edits/{action['id']}"

    response = client.post(f"{action_url}/approve", json={"preview_digest": "0" * 64})
    assert response.status_code == 409 and response.json()["error"]["code"] == "digest_mismatch"
    _approve(client, action)

    response = client.post(f"{action_url}/apply")
    assert response.status_code == 200, response.text
    applied = response.json()
    assert applied["state"] == "applied"
    after = client.get(revisions_url).json()
    assert {revision["id"] for revision in after} - {revision["id"] for revision in before} == {
        applied["result_revision_id"]
    }
    assert len(after) == len(before) + 1

    response = client.post(f"{action_url}/undo")
    assert response.status_code == 201, response.text
    undo = response.json()
    assert undo["state"] == "proposed" and undo["undo_of"] == action["id"]
    assert (undo["preview"]["before"], undo["preview"]["after"]) == ("REI120", "REI90")
    _approve(client, undo)
    response = client.post(f"{V1}/edits/{undo['id']}/apply")
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "applied"


def test_reject_edit(client: TestClient, edit_target: tuple[int, dict]) -> None:
    action = _propose(client, edit_target)
    action_url = f"{V1}/edits/{action['id']}"
    response = client.post(f"{action_url}/reject")
    assert response.status_code == 200 and response.json()["state"] == "rejected"
    response = client.post(f"{action_url}/apply")
    assert response.status_code == 409 and response.json()["error"]["code"] == "invalid_state"


def test_edit_precondition(client: TestClient, edit_target: tuple[int, dict]) -> None:
    model_id, operation = edit_target
    url = f"{V1}/models/{model_id}/edits"
    response = client.post(url, json=operation | {"expected": "REI60"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "edit_precondition"
    assert client.get(url).json() == []


def test_unsupported_classification_edit(client: TestClient, edit_target: tuple[int, dict]) -> None:
    model_id, operation = edit_target
    response = client.post(
        f"{V1}/models/{model_id}/edits",
        json={
            "kind": "set_classification",
            "step_id": operation["step_id"],
            "global_id": operation["global_id"],
            "system": "",
            "identification": "WALL",
            "expected_identification": None,
        },
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "edit_unsupported"


def test_unknown_edit(client: TestClient) -> None:
    response = client.get(f"{V1}/edits/999")
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"


def test_new_revision_makes_approved_edit_stale(
    client: TestClient, edit_target: tuple[int, dict], ifc_path: Callable[[str], Path]
) -> None:
    model_id, _ = edit_target
    action = _propose(client, edit_target)
    _approve(client, action)
    job = _upload(client, model_id, ifc_path("rev1"))
    assert job["status"] == "done", job

    action_url = f"{V1}/edits/{action['id']}"
    response = client.post(f"{action_url}/apply")
    assert response.status_code == 409 and response.json()["error"]["code"] == "stale"
    assert client.get(action_url).json()["state"] == "stale"
