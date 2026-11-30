"""P19/R6 C2: beam analysis runs and the duplicate-GlobalId prerequisite."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_api import V1, _model, _upload, _wait
from tests.test_api import client as shared_client
from tests.test_beam_inputs import beam_input_fixture

client = shared_client


def test_duplicate_global_id_is_409_not_the_first_match(client: TestClient, ifc_path) -> None:
    rev = _upload(client, _model(client), ifc_path("duplicate_guid"))["result"]["revision_id"]
    items = client.get(f"{V1}/revisions/{rev}/elements", params={"limit": 500}).json()["items"]
    gids = [e["global_id"] for e in items]
    dup = next(g for g in gids if gids.count(g) > 1)
    r = client.get(f"{V1}/revisions/{rev}/elements/{dup}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "ambiguous_global_id"
    unique = next(g for g in gids if gids.count(g) == 1)
    assert client.get(f"{V1}/revisions/{rev}/elements/{unique}").status_code == 200


KNOWN = {
    "e_pa": 200e9,
    "i_m4": 8e-5,
    "support_start": "pin",
    "support_end": "roller",
    "idealization_confirmed": True,
    "loads": [{"udl_n_per_m": 12e3, "factor": 1.0}],
}


def _rev_and_element(c: TestClient, path, name: str, model: int | None = None) -> tuple[int, str]:
    rev = _upload(c, model or _model(c), path)["result"]["revision_id"]
    items = c.get(f"{V1}/revisions/{rev}/elements", params={"limit": 500}).json()["items"]
    return rev, next(e["global_id"] for e in items if e["name"] == name)


def _run(c: TestClient, rev: int, body: dict) -> dict:
    r = c.post(f"{V1}/revisions/{rev}/analysis-runs", json=body)
    assert r.status_code == 202, r.text
    job = _wait(c, r.json()["job_id"])
    assert job["status"] == "done", job
    return c.get(f"{V1}/analysis-runs/{job['result']['analysis_run_id']}").json()


def test_known_answer_run_is_stored_pinned_and_flagged(client: TestClient, ifc_path) -> None:
    rev, gid = _rev_and_element(client, ifc_path("clean"), "B1")
    run = _run(client, rev, {"beam_global_id": gid, **KNOWN})
    assert run["outcome"] == "done" and run["method_version"] == "ss-udl-v1"
    assert run["warning"].startswith("Not for design")
    assert len(run["ifc_sha256"]) == 64 and run["beam_step_id"] > 0
    assert run["geometry_json"]["span_m"] == pytest.approx(6.0)
    res = run["result_json"]
    assert res["reaction_start_n"] == pytest.approx(36e3, abs=1)
    assert res["max_moment_nm"] == pytest.approx(54e3, abs=1)
    assert res["max_deflection_m"] * 1e3 == pytest.approx(12.65625, abs=1e-3)
    assert [r["id"] for r in client.get(f"{V1}/revisions/{rev}/analysis-runs").json()] == [run["id"]]
    html = client.get(f"{V1}/analysis-runs/{run['id']}/report")
    assert html.status_code == 200 and "Not for design" in html.text and "12.656 mm" in html.text


def test_missing_inputs_and_span_become_insufficient_data(client: TestClient, ifc_path) -> None:
    model = _model(client)
    rev, gid = _rev_and_element(client, ifc_path("clean"), "B1", model)
    run = _run(client, rev, {"beam_global_id": gid, "loads": [{"udl_n_per_m": 1.0}]})
    assert run["outcome"] == "insufficient_data" and run["result_json"] is None
    assert run["missing_json"] == sorted(
        ["e_pa", "i_m4", "support_start", "support_end", "idealization_confirmed", "loads[0].factor"]
    )
    rev, gid = _rev_and_element(client, ifc_path("no_geometry"), "B3", model)
    run = _run(client, rev, {"beam_global_id": gid, **KNOWN})
    assert run["outcome"] == "insufficient_data" and run["missing_json"] == ["span_m"] and run["reason"]


def test_invalid_requests_are_refused_before_a_job(client: TestClient, ifc_path) -> None:
    rev, gid = _rev_and_element(client, ifc_path("clean"), "B1")
    items = client.get(f"{V1}/revisions/{rev}/elements", params={"limit": 500}).json()["items"]
    wall = next(e["global_id"] for e in items if e["name"] == "W1")
    url = f"{V1}/revisions/{rev}/analysis-runs"
    for body in (
        {"beam_global_id": gid, **KNOWN, "e_pa": -1},
        {"beam_global_id": gid, **KNOWN, "i_m4": "8e-5"},
        {"beam_global_id": gid, **KNOWN, "support_end": "fixed"},
        {"beam_global_id": gid, **KNOWN, "extra": 1},
    ):
        assert client.post(url, json=body).status_code == 422, body
    raw = json.dumps({"beam_global_id": gid, "loads": [{"udl_n_per_m": float("inf"), "factor": 1}]})
    headers = {"content-type": "application/json"}
    assert client.post(url, content=raw, headers=headers).status_code == 422
    r = client.post(url, json={"beam_global_id": wall, **KNOWN})
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_a_beam"
    assert client.post(url, json={"beam_global_id": "0" * 22, **KNOWN}).status_code == 404
    assert client.post(f"{V1}/revisions/9999/analysis-runs", json={"beam_global_id": gid}).status_code == 404
    assert client.get(f"{V1}/analysis-runs/9999").status_code == 404


def test_ifc_inputs_run_without_user_stiffness_and_record_sources(client: TestClient, tmp_path: Path) -> None:
    rev, gid = _rev_and_element(client, beam_input_fixture(tmp_path), "B1")
    body = {k: v for k, v in KNOWN.items() if k not in {"e_pa", "i_m4"}}

    run = _run(client, rev, {"beam_global_id": gid, **body})

    assert run["outcome"] == "done", run["missing_json"]
    assert run["inputs_json"]["i_m4"] == pytest.approx(0.003125)
    assert run["inputs_json"]["a_m2"] == pytest.approx(0.15)
    assert run["inputs_json"]["e_pa"] == pytest.approx(200e9)
    sources = run["input_sources"]
    assert sources["i_m4"]["source"] == "ifc"
    assert sources["i_m4"]["evidence"].startswith("IfcRectangleProfileDef #")
    assert sources["e_pa"]["source"] == "ifc"
    assert sources["e_pa"]["evidence"].endswith("Pset_MaterialMechanical.YoungModulus")
    assert sources["span_m"]["source"] == "ifc"
    assert sources["support_start"]["source"] == "user"
    assert sources["loads[0].udl_n_per_m"]["source"] == "user"
    assert run["inputs_json"]["input_sources"]["i_m4"]["source"] == "ifc"
    [listed] = client.get(f"{V1}/revisions/{rev}/analysis-runs").json()
    assert listed["input_sources"] == sources


def test_user_stiffness_overrides_ifc_inputs(client: TestClient, tmp_path: Path) -> None:
    rev, gid = _rev_and_element(client, beam_input_fixture(tmp_path), "B1")
    body = {"beam_global_id": gid, **KNOWN, "e_pa": 195e9}

    run = _run(client, rev, body)

    assert run["outcome"] == "done"
    for field in ("e_pa", "i_m4"):
        assert run["inputs_json"][field] == body[field]
        assert run["input_sources"][field]["source"] == "user"
    assert run["result_json"]["max_deflection_m"] == pytest.approx(0.01298076923)


def test_missing_material_keeps_e_missing_with_a_known_profile(client: TestClient, tmp_path: Path) -> None:
    rev, gid = _rev_and_element(client, beam_input_fixture(tmp_path, with_material=False), "B1")
    body = {k: v for k, v in KNOWN.items() if k not in {"e_pa", "i_m4"}}

    run = _run(client, rev, {"beam_global_id": gid, **body})

    assert run["outcome"] == "insufficient_data"
    assert run["missing_json"] == ["e_pa"]
    assert run["inputs_json"].get("e_pa") is None
    assert run["input_sources"]["i_m4"]["source"] == "ifc"
    assert "e_pa" not in run["input_sources"]
    assert run["self_weight"] is None
    assert run["result_json"] is None


def test_self_weight_is_offered_and_can_be_submitted_as_a_separate_load(
    client: TestClient, tmp_path: Path
) -> None:
    rev, gid = _rev_and_element(client, beam_input_fixture(tmp_path), "B1")
    body = {"beam_global_id": gid, **KNOWN}

    unconfirmed = _run(client, rev, {**body, "idealization_confirmed": False, "loads": []})
    assert unconfirmed["missing_json"] == ["idealization_confirmed", "loads"]
    assert unconfirmed["result_json"] is None
    assert unconfirmed["self_weight"]["source"]["source"] == "ifc"
    assert "Pset_MaterialCommon.MassDensity" in unconfirmed["self_weight"]["source"]["evidence"]
    weight = unconfirmed["self_weight"]["udl_n_per_m"]
    assert weight == pytest.approx(11547.330375)
    assert unconfirmed["inputs_json"]["self_weight"]["udl_n_per_m"] == weight

    unselected = _run(client, rev, body)
    assert unselected["result_json"]["w_n_per_m"] == 12e3

    loads = [*KNOWN["loads"], {"udl_n_per_m": weight, "factor": 1.0}]
    unconfirmed_with_load = _run(client, rev, {**body, "idealization_confirmed": False, "loads": loads})
    assert unconfirmed_with_load["missing_json"] == ["idealization_confirmed"]
    assert unconfirmed_with_load["result_json"] is None
    selected = _run(client, rev, {**body, "loads": loads})
    assert [{k: v for k, v in x.items() if v is not None} for x in selected["inputs_json"]["loads"]] == loads
    assert selected["result_json"]["w_n_per_m"] == pytest.approx(12e3 + weight)
