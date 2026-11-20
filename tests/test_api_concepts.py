"""P19/R7 C2: concept-model intake through the API."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.concept import ASSUMPTIONS
from tests.test_api import V1, _wait
from tests.test_api import client as shared_client

client = shared_client

BRIEF = {
    "name": "Pavilion",
    "length_m": 8,
    "width_m": 6,
    "wall_height_m": 3,
    "wall_thickness_m": 0.2,
    "slab_thickness_m": 0.15,
}


def _project(c: TestClient) -> int:
    return c.post(f"{V1}/projects", json={"name": "Concepts"}).json()["id"]


def _create(c: TestClient, project_id: int, brief: dict = BRIEF):
    return c.post(f"{V1}/projects/{project_id}/concept-models", json=brief)


def test_concept_model_runs_the_pipeline_and_is_labelled(client: TestClient) -> None:
    pid = _project(client)
    r = _create(client, pid)
    assert r.status_code == 202, r.text
    out = r.json()
    job = _wait(client, out["job_id"])
    assert job["status"] == "done", job

    model = client.get(f"{V1}/models/{out['model_id']}").json()
    assert model["concept"] is True and model["name"] == "Pavilion"
    plain = client.post(f"{V1}/projects/{pid}/models", json={"name": "Uploaded"}).json()
    assert plain["concept"] is False
    assert {m["name"]: m["concept"] for m in client.get(f"{V1}/projects/{pid}/models").json()} == {
        "Pavilion": True,
        "Uploaded": False,
    }
    elements = client.get(f"{V1}/revisions/{job['result']['revision_id']}/elements").json()["items"]
    assert sorted(e["name"] for e in elements) == ["Slab", "Wall E", "Wall N", "Wall S", "Wall W"]

    # Replaying the same brief is idempotent.
    again = _create(client, pid)
    assert again.status_code == 202 and again.json() == out


def test_name_conflicts_are_409(client: TestClient) -> None:
    pid = _project(client)
    _wait(client, _create(client, pid).json()["job_id"])
    changed = _create(client, pid, {**BRIEF, "length_m": 9})
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "concept_conflict"
    client.post(f"{V1}/projects/{pid}/models", json={"name": "Uploaded"})
    taken = _create(client, pid, {**BRIEF, "name": "Uploaded"})
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "concept_conflict"


@pytest.mark.parametrize(
    "change",
    [
        {"length_m": 1.5},
        {"wall_height_m": 11},
        {"wall_thickness_m": 0.0},
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 81},
        {"length_m": 2, "wall_thickness_m": 1.0},  # interior 0
    ],
)
def test_invalid_brief_is_422(client: TestClient, change: dict) -> None:
    r = _create(client, _project(client), {**BRIEF, **change})
    assert r.status_code == 422, r.text


def test_unknown_project_is_404(client: TestClient) -> None:
    assert _create(client, 999).status_code == 404


def test_concept_model_is_never_certified(client: TestClient) -> None:
    job = _wait(client, _create(client, _project(client)).json()["job_id"])
    audit_id = job["result"]["audit_run_id"]
    assert client.get(f"{V1}/audits/{audit_id}").status_code == 200  # findings stay visible
    html = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html"}).text
    assert "Concept only — not for construction." in html
    ru = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html", "lang": "ru"}).text
    assert "Только концепция — не для строительства." in ru
    report = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "json"}).json()
    assert report["audit"]["concept"] is True
    r = client.post(f"{V1}/audits/{audit_id}/certificates", json={"issued_by": "Reviewer"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "concept_not_certifiable"


def test_property_edit_and_undo_keep_ids_and_label(client: TestClient) -> None:
    out = _create(client, _project(client)).json()
    rev = _wait(client, out["job_id"])["result"]["revision_id"]
    items = client.get(f"{V1}/revisions/{rev}/elements", params={"search": "Wall S"}).json()["items"]
    wall = next(e for e in items if e["name"] == "Wall S")
    operation = {
        "kind": "set_property",
        "step_id": wall["step_id"],
        "global_id": wall["global_id"],
        "pset": "Pset_WallCommon",
        "name": "FireRating",
        "expected": None,
        "value": "REI60",
    }
    proposed = client.post(f"{V1}/models/{out['model_id']}/edits", json=operation)
    applied = _approve_apply(client, proposed)
    _approve_apply(client, client.post(f"{V1}/edits/{applied['id']}/undo"))
    for head in (applied["result_revision_id"], None):
        revs = client.get(f"{V1}/models/{out['model_id']}/revisions").json()
        rid = head or revs[-1]["id"]
        after = client.get(f"{V1}/revisions/{rid}/elements").json()["items"]
        assert wall["global_id"] in {e["global_id"] for e in after}
    assert len(client.get(f"{V1}/models/{out['model_id']}/revisions").json()) == 3
    assert client.get(f"{V1}/models/{out['model_id']}").json()["concept"] is True


def _approve_apply(client: TestClient, proposed) -> dict:
    assert proposed.status_code == 201, proposed.text
    action = proposed.json()
    approve = {"preview_digest": action["preview_digest"]}
    assert client.post(f"{V1}/edits/{action['id']}/approve", json=approve).status_code == 200
    applied = client.post(f"{V1}/edits/{action['id']}/apply")
    assert applied.status_code == 200, applied.text
    return applied.json()


def test_web_form_lists_every_generator_assumption() -> None:
    form = (Path(__file__).parents[1] / "apps/web/src/pages/ConceptForm.tsx").read_text()
    assert [a for a in ASSUMPTIONS if f'"{a}"' not in form] == []
