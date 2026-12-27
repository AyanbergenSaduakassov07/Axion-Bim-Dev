"""P19/R7 C2: concept-model intake through the API."""

import csv
import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.concept import ASSUMPTIONS
from axiom.services import concepts, uploads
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


def _finished_job(client: TestClient, job_id: int) -> dict:
    job = _wait(client, job_id)
    assert job["status"] == "done", job
    return job


def test_concept_model_runs_the_pipeline_and_is_labelled(client: TestClient) -> None:
    pid = _project(client)
    r = _create(client, pid)
    assert r.status_code == 202, r.text
    out = r.json()
    job = _finished_job(client, out["job_id"])

    model = client.get(f"{V1}/models/{out['model_id']}").json()
    assert model["concept"] is True and model["name"] == "Pavilion"
    plain = client.post(f"{V1}/projects/{pid}/models", json={"name": "Uploaded"}).json()
    assert plain["concept"] is False
    assert {m["name"]: m["concept"] for m in client.get(f"{V1}/projects/{pid}/models").json()} == {
        "Pavilion": True,
        "Uploaded": False,
    }
    revision = job["result"]["revision_id"]
    audit = job["result"]["audit_run_id"]
    elements = client.get(f"{V1}/revisions/{revision}/elements").json()["items"]
    assert sorted(e["name"] for e in elements) == ["Slab", "Wall E", "Wall N", "Wall S", "Wall W"]

    findings = client.get(f"{V1}/audits/{audit}/findings", params={"rule": "QTO-001", "status": "fail"})
    assert findings.status_code == 200 and findings.json() == []
    quantities = client.get(f"{V1}/revisions/{revision}/quantities")
    assert quantities.status_code == 200, quantities.text
    volumes = {
        row["qto"]: (row["count"], row["total"])
        for row in quantities.json()["rows"]
        if row["method"] == "qto" and row["quantity"] == "GrossVolume" and row["unit"] == "m3"
    }
    assert volumes == {
        "Qto_WallBaseQuantities": (4, pytest.approx(16.32)),
        "Qto_SlabBaseQuantities": (1, pytest.approx(7.20)),
    }

    # Replaying the same brief is idempotent.
    again = _create(client, pid)
    assert again.status_code == 202 and again.json() == out


def test_name_conflicts_are_409(client: TestClient) -> None:
    pid = _project(client)
    _finished_job(client, _create(client, pid).json()["job_id"])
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
        {"wall_thickness_m": True},  # no bool coercion
        {"length_m": "8"},  # no string coercion
        {"storeys": 2},  # unknown field refused, not ignored
    ],
)
def test_invalid_brief_is_422(client: TestClient, change: dict) -> None:
    r = _create(client, _project(client), {**BRIEF, **change})
    assert r.status_code == 422, r.text


def test_unknown_project_is_404(client: TestClient) -> None:
    assert _create(client, 999).status_code == 404


def test_concept_model_is_never_certified(client: TestClient) -> None:
    job = _finished_job(client, _create(client, _project(client)).json()["job_id"])
    audit_id = job["result"]["audit_run_id"]
    assert client.get(f"{V1}/audits/{audit_id}").status_code == 200  # findings stay visible
    html = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html"}).text
    assert "Concept only — not for construction." in html
    ru = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html", "lang": "ru"}).text
    assert "Только концепция — не для строительства." in ru
    report = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "json"}).json()
    assert report["audit"]["concept"] is True
    csv_text = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "csv"}).text
    rows = list(csv.DictReader(io.StringIO(csv_text.lstrip("﻿"))))
    assert rows and all(r["concept"] == "True" for r in rows)
    bcf = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "bcf"}).content
    with zipfile.ZipFile(io.BytesIO(bcf)) as z:
        assert any("Concept only" in z.read(n).decode() for n in z.namelist() if n.endswith(".bcfp"))
    r = client.post(f"{V1}/audits/{audit_id}/certificates", json={"issued_by": "Reviewer"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "concept_not_certifiable"


def test_property_edit_and_undo_keep_ids_and_label(client: TestClient) -> None:
    out = _create(client, _project(client)).json()
    rev = _finished_job(client, out["job_id"])["result"]["revision_id"]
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


def test_name_is_trimmed_before_length_and_lookup(client: TestClient) -> None:
    pid = _project(client)
    long = _create(client, pid, {**BRIEF, "name": "x" * 80 + " "})
    assert long.status_code == 202, long.text
    first = _create(client, pid)
    assert _create(client, pid, {**BRIEF, "name": "  Pavilion "}).json() == first.json()


def test_rejected_intake_leaves_nothing_behind(client: TestClient, monkeypatch) -> None:
    pid = _project(client)
    real = uploads._check_quota

    def full(*args, **kwargs):
        raise ValueError("project quota exceeded")

    monkeypatch.setattr(uploads, "_check_quota", full)
    assert _create(client, pid).status_code == 400
    assert client.get(f"{V1}/projects/{pid}/models").json() == []
    monkeypatch.setattr(uploads, "_check_quota", real)
    retried = _create(client, pid)
    assert retried.status_code == 202, retried.text  # the name was not left reserved
    _finished_job(client, retried.json()["job_id"])


def test_concurrent_identical_brief_replays_instead_of_500(client: TestClient, monkeypatch) -> None:
    pid = _project(client)
    winner = _create(client, pid).json()
    real, calls = concepts._existing, []

    def lost_race(*args):
        calls.append(1)  # first lookup runs before the other request committed
        return None if len(calls) == 1 else real(*args)

    monkeypatch.setattr(concepts, "_existing", lost_race)
    assert _create(client, pid).json() == winner
    calls.clear()
    changed = _create(client, pid, {**BRIEF, "length_m": 9})
    assert changed.status_code == 409


def test_generated_file_uploaded_elsewhere_stays_concept(client: TestClient) -> None:
    pid = _project(client)
    rev = _finished_job(client, _create(client, pid).json()["job_id"])["result"]["revision_id"]
    data = client.get(f"{V1}/revisions/{rev}/file").content
    plain = client.post(f"{V1}/projects/{pid}/models", json={"name": "Uploaded"}).json()
    up = client.post(
        f"{V1}/models/{plain['id']}/revisions", files={"file": ("copy.ifc", data)}, data={"stage": "unknown"}
    )
    audit_id = _finished_job(client, up.json()["job_id"])["result"]["audit_run_id"]
    report = client.post(f"{V1}/audits/{audit_id}/reports", params={"format": "json"}).json()
    assert report["audit"]["concept"] is True
    r = client.post(f"{V1}/audits/{audit_id}/certificates", json={"issued_by": "Reviewer"})
    assert r.status_code == 409


def test_projects_report_the_caller_role(client: TestClient) -> None:
    created = client.post(f"{V1}/projects", json={"name": "Roles"}).json()
    assert created["role"] == "owner"  # auth off: the local user owns everything
    assert {p["role"] for p in client.get(f"{V1}/projects").json()} == {"owner"}
