import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.services.jobs import KINDS
from tests.conftest import load_expected
from tests.jobkinds import TEST_KINDS

IDS = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"
V1 = "/api/v1"


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", max_upload_mb=1, job_timeout_s=60
    )
    with TestClient(create_app(settings, kinds=KINDS | TEST_KINDS, poll_s=0.05)) as c:
        yield c


def _wait(c: TestClient, job_id: int) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = c.get(f"{V1}/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish")


def _model(c: TestClient) -> int:
    project = c.post(f"{V1}/projects", json={"name": "Demo"}).json()
    return c.post(f"{V1}/projects/{project['id']}/models", json={"name": "Structure"}).json()["id"]


def _upload(
    c: TestClient, model_id: int, path: Path, ids_hash: str | None = None, *, stage: str = "unknown"
) -> dict:
    data = {"stage": stage}
    if ids_hash:
        data["ids_hash"] = ids_hash
    with path.open("rb") as fh:
        r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": (path.name, fh)}, data=data)
    assert r.status_code == 202, r.text
    return _wait(c, r.json()["job_id"])


def test_model_section_and_project_required_sections(client):
    project = client.post(f"{V1}/projects", json={"name": "Delivery"}).json()
    models_url = f"{V1}/projects/{project['id']}/models"
    settings_url = f"{V1}/projects/{project['id']}/required-sections"
    settings = client.get(settings_url).json()
    assert settings["required_sections"] == []
    assert {"АР", "КЖ", "КМ", "КР", "ОВ", "ВК", "ЭЛ", "ЭО", "ЭМ", "СС", "ТХ"} <= set(
        settings["available_sections"]
    )
    assert client.post(models_url, json={"name": "Architecture", "section": "unknown"}).status_code == 422
    created = client.post(models_url, json={"name": "Architecture", "section": "АР"})
    assert created.status_code == 201
    assert created.json()["section"] == "АР"
    url = f"{V1}/models/{created.json()['id']}"
    assert client.get(url).json()["section"] == "АР"
    assert client.put(f"{url}/section", json={"section": "КЖ"}).json()["section"] == "КЖ"
    assert client.get(models_url).json()[0]["section"] == "КЖ"
    assert client.put(f"{url}/section", json={"section": None}).json()["section"] is None
    assert client.put(f"{url}/section", json={}).status_code == 422
    assert client.put(f"{V1}/models/999/section", json={"section": None}).status_code == 404

    response = client.put(settings_url, json={"required_sections": ["АР", "КЖ", "АР"]})
    assert response.status_code == 200
    assert (
        response.json()["required_sections"]
        == client.get(settings_url).json()["required_sections"]
        == [
            "АР",
            "КЖ",
        ]
    )
    assert client.put(settings_url, json={"required_sections": ["unknown"]}).status_code == 422
    assert client.get(settings_url).json()["required_sections"] == ["АР", "КЖ"]
    other = client.post(f"{V1}/projects", json={"name": "Other"}).json()["id"]
    assert client.get(f"{V1}/projects/{other}/required-sections").json()["required_sections"] == []


@pytest.mark.parametrize("data", [{}, {"stage": ""}, {"stage": "tender"}])
def test_upload_requires_a_valid_stage(client, ifc_path, data):
    model_id = _model(client)
    with ifc_path("clean").open("rb") as fh:
        response = client.post(
            f"{V1}/models/{model_id}/revisions", files={"file": ("clean.ifc", fh)}, data=data
        )
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    ("choice", "stored_stage", "schema_blocks"),
    [
        ("concept", "concept", False),
        ("design", "design", False),
        ("construction", "working", True),
        ("handover", "as_built", True),
        ("working", "working", True),  # gate-policy names are accepted too (pilot P7)
        ("as_built", "as_built", True),
    ],
)
def test_upload_persists_stage_used_by_the_gate(client, ifc_path, choice, stored_stage, schema_blocks):
    model_id = _model(client)
    job = _upload(client, model_id, ifc_path("clean"), stage=choice)
    assert job["status"] == "done", job
    (revision,) = client.get(f"{V1}/models/{model_id}/revisions").json()
    assert revision["stage"] == stored_stage
    gate = client.get(f"{V1}/audits/{job['result']['audit_run_id']}/gate").json()
    assert (gate["stage"], gate["schema_blocks"]) == (stored_stage, schema_blocks)
    assert {"code": "stage_unset"} not in gate["reasons"]


def test_upload_unknown_stage_clears_design_on_identical_file(client, ifc_path):
    model_id, path = _model(client), ifc_path("clean")
    design = _upload(client, model_id, path, stage="design")
    unknown = _upload(client, model_id, path, stage="unknown")
    assert design["status"] == unknown["status"] == "done", (design, unknown)
    assert unknown["result"]["created"] is False
    assert unknown["result"]["revision_id"] == design["result"]["revision_id"]
    (revision,) = client.get(f"{V1}/models/{model_id}/revisions").json()
    assert revision["stage"] is None
    gate = client.get(f"{V1}/audits/{unknown['result']['audit_run_id']}/gate").json()
    assert gate["stage"] is None and gate["schema_blocks"] is True
    assert {"code": "stage_unset"} in gate["reasons"]


def _assert_conformance_reaches_api(c, audit_id: int) -> None:
    """P15 Task 4: the validator record reaches the audit API and the evidence manifest."""
    audit = c.get(f"{V1}/audits/{audit_id}").json()
    assert audit["conformance"]["status"] == "completed"
    assert audit["evidence_manifest"]["conformance"]["layers_checked"] == ["schema", "express_rules"]


def test_lists_vocabulary_and_queries_a_revision_without_model_egress(client, ifc_path):
    packs = client.get(f"{V1}/vocab/packs")
    assert packs.status_code == 200
    pack = next(p for p in packs.json() if p["ref"] == "synthetic-structural@1.0.0")
    assert pack["source_kind"] == "synthetic" and len(pack["digest"]) == 64
    assert next(t for t in pack["terms"] if t["id"] == "column")["verified"]
    assert not next(f for f in pack["fields"] if f["id"] == "column_load_bearing")["verified"]
    rev = _upload(client, _model(client), ifc_path("clean"))["result"]["revision_id"]
    pid = client.get(f"{V1}/revisions/{rev}").json()["project_id"]
    path = f"{V1}/projects/{pid}/query"
    body = {"pack": pack["ref"], "revision_id": rev, "term": "column", "select": ["material"]}
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 4 and data["items"][0]["values"] == {"material": ["C30/37"]}
    assert data["evidence"]["pack_digest"] == pack["digest"]

    unverified = body | {"select": ["column_load_bearing"]}
    refusal = client.post(path, json=unverified)
    assert refusal.status_code == 409
    assert refusal.json()["error"]["unverified"] == ["column_load_bearing"]
    allowed = client.post(path, json=unverified | {"allow_unverified": True})
    assert allowed.status_code == 200 and not allowed.json()["evidence"]["authoritative"]
    assert client.post(path, json=body | {"select": ["fire_rating"]}).status_code == 422
    assert client.post(path, json=body | {"pack": "unknown@1.0.0"}).status_code == 404
    assert client.post(path, json=body | {"revision_id": 999}).status_code == 404
    other = client.post(f"{V1}/projects", json={"name": "Other"}).json()["id"]
    assert client.post(f"{V1}/projects/{other}/query", json=body).status_code == 404


def _assert_localized_findings(en, ru):
    assert [f["identity_key"] for f in ru] == [f["identity_key"] for f in en]
    assert any(
        a["fix_guidance"] and a["fix_guidance"]["summary"] != b["fix_guidance"]["summary"]
        for a, b in zip(en, ru, strict=True)
    )
    assert any(a["message"] != b["message"] for a, b in zip(en, ru, strict=True))  # rule texts translated


def test_upload_two_revisions_then_browse_findings_and_comparison(client, ifc_path):
    c = client
    model_id = _model(c)
    with IDS.open("rb") as fh:
        ids_hash = c.post(f"{V1}/ids", files={"file": ("s.ids", fh)}).json()["ids_hash"]
    j1 = _upload(c, model_id, ifc_path("rev1"), ids_hash)
    j2 = _upload(c, model_id, ifc_path("rev2"), ids_hash)
    assert j1["status"] == j2["status"] == "done", (j1, j2)
    rev2, audit_id = j2["result"]["revision_id"], j2["result"]["audit_run_id"]

    revs = c.get(f"{V1}/models/{model_id}/revisions").json()
    assert [r["seq"] for r in revs] == [1, 2]
    summary = c.get(f"{V1}/revisions/{rev2}").json()
    assert (
        summary["class_counts"]["IfcColumn"] == 4
        and summary["latest_audit_id"] == j2["result"]["audit_run_id"]
    )
    # breadcrumb context, so revision pages can link back to their project
    assert summary["model_name"] and summary["project_name"] and summary["project_id"] > 0

    walls = c.get(f"{V1}/audits/{audit_id}/findings", params={"rule": "IDS:STR-WALL"}).json()
    assert all(f["rule_id"] == "IDS:STR-WALL" for f in walls)
    mhi = c.get(f"{V1}/audits/{audit_id}/health-index").json()
    assert 0 <= mhi["score"] <= 100
    _assert_conformance_reaches_api(c, audit_id)

    comparison_id = j2["result"]["comparison_id"]
    expected = load_expected("revisions")["rev1_rev2"]
    changes = c.get(f"{V1}/comparisons/{comparison_id}/changes").json()
    names = {ch["global_id"]: ch for ch in changes}
    assert len([ch for ch in changes if ch["kind"] == "added"]) == len(expected["added"]) and names
    events = c.get(f"{V1}/comparisons/{comparison_id}/events").json()
    got = {(e["rule_id"], e["element_name"]): e["event"] for e in events if e["event"] != "persistent"}
    want = {
        (r, el): ev
        for key in ("events", "ids_events")
        for r, m in expected[key].items()
        for el, ev in m.items()
    }
    assert got == want

    rev1 = j1["result"]["revision_id"]
    r = c.post(f"{V1}/comparisons", json={"base_revision_id": rev1, "head_revision_id": rev2})
    job = _wait(c, r.json()["job_id"])
    assert job["status"] == "done"
    assert c.get(f"{V1}/comparisons/{job['result']['comparison_id']}").json()["head_revision_id"] == rev2

    report = c.post(f"{V1}/audits/{audit_id}/reports", params={"comparison_id": comparison_id})
    assert report.json()["comparison"]["head"]["seq"] == 2
    html = c.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html"})
    assert html.headers["content-type"].startswith("text/html") and "Model Health Index" in html.text
    ru_html = c.post(f"{V1}/audits/{audit_id}/reports", params={"format": "html", "lang": "ru"}).text
    assert 'lang="ru"' in ru_html and "Индекс качества модели" in ru_html
    en = c.get(f"{V1}/audits/{j1['result']['audit_run_id']}/findings").json()
    _assert_element_labels(en, changes, events)
    ru = c.get(f"{V1}/audits/{j1['result']['audit_run_id']}/findings", params={"lang": "ru"}).json()
    _assert_localized_findings(en, ru)
    csv_ = c.post(f"{V1}/audits/{audit_id}/reports", params={"format": "csv"})
    assert csv_.headers["content-disposition"].startswith("attachment") and csv_.text.startswith(
        "\ufeffglobal_id"
    )
    bcf = c.post(f"{V1}/audits/{audit_id}/reports", params={"format": "bcf"})
    assert bcf.headers["content-type"] == "application/zip" and bcf.content.startswith(b"PK")
    assert 'filename="axiom-audit-' in bcf.headers["content-disposition"]
    assert c.post(f"{V1}/audits/{audit_id}/reports", params={"format": "pdf"}).status_code == 422
    assert c.post(f"{V1}/audits/999/reports").status_code == 404


def _assert_element_labels(findings, changes, events):
    assert {(f["element_name"], f["storey_name"]) for f in findings if f["rule_id"] == "MAT-001"} >= {
        ("C2", "Level 0"),
    }
    assert {(ch["kind"], ch["element_name"], ch["storey_name"]) for ch in changes} >= {
        ("added", "B5", "Level 0"),
        ("removed", "W6", "Level 1"),
        ("modified", "W5", "Level 1"),
    }
    assert {(e["element_name"], e["ifc_class"], e["storey_name"]) for e in events} >= {
        ("C2", "IfcColumn", "Level 0"),
        ("C3", "IfcColumn", "Level 0"),
    }


def test_elements_paginated_filtered_and_by_global_id(client, ifc_path):
    c = client
    rev = _upload(c, _model(c), ifc_path("clean"))["result"]["revision_id"]
    page = c.get(f"{V1}/revisions/{rev}/elements", params={"ifc_class": "IfcWall", "limit": 2}).json()
    assert page["total"] == 6 and len(page["items"]) == 2
    hit = c.get(f"{V1}/revisions/{rev}/elements", params={"search": "w1"}).json()
    assert [e["name"] for e in hit["items"]] == ["W1"]
    gid = hit["items"][0]["global_id"]
    el = c.get(f"{V1}/revisions/{rev}/elements/{gid}").json()
    assert el["name"] == "W1" and el["quantities"]
    assert c.get(f"{V1}/revisions/{rev}/elements/nope").status_code == 404
    q = c.get(f"{V1}/revisions/{rev}/quantities", params={"by": "class"}).json()
    assert any(r["group"] == "IfcWall" and r["unit"] == "m3" for r in q["rows"])


def test_serves_stored_ifc_and_spatial_tree(client, ifc_path):
    c = client
    src = ifc_path("clean")
    rev = _upload(c, _model(c), src)["result"]["revision_id"]
    f = c.get(f"{V1}/revisions/{rev}/file")
    assert f.status_code == 200 and f.content == src.read_bytes()
    assert f.headers["cache-control"] == "private, max-age=31536000, immutable"  # content-addressed
    tree = c.get(f"{V1}/revisions/{rev}/tree").json()
    storeys = [n["name"] for n in tree["nodes"] if n["ifc_class"] == "IfcBuildingStorey"]
    assert storeys == ["Level 0", "Level 1"]
    ids = {n["global_id"] for n in tree["nodes"]}
    assert len(tree["elements"]) == 16 and all(e["container_global_id"] in ids for e in tree["elements"])
    assert c.get(f"{V1}/revisions/999/file").status_code == 404
    assert c.get(f"{V1}/revisions/999/tree").status_code == 404


def test_revision_passport_tep_and_audit_report(client, ifc_path):
    job = _upload(client, _model(client), ifc_path("clean"))
    assert job["status"] == "done", job
    result = job["result"]
    rev = f"{V1}/revisions/{result['revision_id']}"
    passport = client.get(f"{rev}/passport")
    assert passport.status_code == 200, passport.text
    assert passport.json()["schema"] == "IFC4"
    assert [s["attributes"]["Name"] for s in passport.json()["buildings"][0]["storeys"]] == [
        "Level 0",
        "Level 1",
    ]
    tep = client.get(f"{rev}/tep")
    assert tep.status_code == 200, tep.text
    assert next(i for i in tep.json() if i["key"] == "storeys")["measured"] == 2
    assert client.get(f"{V1}/revisions/999/passport").status_code == 404
    assert client.get(f"{V1}/revisions/999/tep").status_code == 404
    url = f"{V1}/audits/{result['audit_run_id']}/reports"
    report = client.post(url).json()
    assert report["model_review"]["passport"] == passport.json()
    assert report["model_review"]["tep"] == tep.json()
    advisory_ids = {
        f["rule_id"] for f in report["findings"] if f["rule_id"].startswith(("AX-TEP-", "AX-PASS-"))
    }
    assert "AX-TEP-STOREYS" in advisory_ids
    assert "AX-PASS-PROJECT-PHASE" in advisory_ids
    assert not advisory_ids.intersection(report["completeness"]["unresolved_rule_ids"])
    assert report["mhi"]["score"] == 100
    assert not report["mhi"]["blocked"]
    assert not any(r["code"] in {"open_findings", "blocking_findings"} for r in report["gate"]["reasons"])
    html = client.post(url, params={"format": "html"})
    assert html.status_code == 200
    assert "Model passport and ТЭП" in html.text
    assert "Calculation rules: source pending" in html.text


def test_duplicate_project_name_is_a_conflict_not_a_server_error(client):
    assert client.post(f"{V1}/projects", json={"name": "Tower"}).status_code in (200, 201)
    r = client.post(f"{V1}/projects", json={"name": "Tower"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"
    assert "UNIQUE" not in r.text


def test_rejects_non_ifc_oversized_and_bad_ids(client, tmp_path):
    c = client
    model_id = _model(c)
    stage = {"stage": "unknown"}
    fake = tmp_path / "x.ifc"
    fake.write_text("hello")
    with fake.open("rb") as fh:
        r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": ("x.ifc", fh)}, data=stage)
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_request"
    assert str(tmp_path) not in r.text
    draft = tmp_path / "bridge.ifc"
    draft.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4X2'));\nENDSEC;\nDATA;\nENDSEC;\n")
    with draft.open("rb") as fh:
        r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": ("bridge.ifc", fh)}, data=stage)
    assert r.status_code == 400 and "IFC4X2" in r.json()["error"]["message"]
    big = tmp_path / "big.ifc"
    big.write_bytes(b"ISO-10303-21;\n" + b"x" * (2 * 1024 * 1024))
    with big.open("rb") as fh:
        r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": ("big.ifc", fh)}, data=stage)
    assert r.status_code == 413
    r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": ("x.txt", b"ISO-10303-21;")}, data=stage)
    assert r.status_code == 400
    for body in (b"<ids/>", b"not xml <<"):
        r = c.post(f"{V1}/ids", files={"file": ("bad.ids", body)})
        assert r.status_code == 400 and ".part" not in r.text
    assert c.get(f"{V1}/models/999/revisions").status_code == 404
    assert c.get(f"{V1}/jobs/999").json()["error"]["code"] == "not_found"


def test_crashing_job_leaves_api_up(client):
    c = client
    app = c.app
    job_id = app.state.enqueue("abort", {})
    assert _wait(c, job_id)["status"] == "error"
    assert c.get(f"{V1}/projects").status_code == 200


@pytest.mark.parametrize("kind", ["complete", "incomplete", "legacy"])
def test_audit_contract_exposes_frozen_completeness_and_manifest(client, ifc_path, kind):
    from sqlalchemy import update  # noqa: PLC0415

    from axiom.repo.tables import audit_runs  # noqa: PLC0415
    from axiom.services import audits  # noqa: PLC0415

    result = _upload(client, _model(client), ifc_path("clean"))["result"]
    aid, rev = result["audit_run_id"], result["revision_id"]
    engine = client.app.state.engine
    if kind == "incomplete":
        aid = audits.run_audit(engine, rev).audit_run_id
    stored = audits.load_audit_summary(engine, aid)
    legacy = kind == "legacy"
    if legacy:
        stored = {k: v for k, v in stored.items() if k not in ("completeness", "evidence_manifest")}
        with engine.begin() as conn:
            conn.execute(
                update(audit_runs)
                .where(audit_runs.c.id == aid)
                .values(summary_json=stored, scoring_config_json=None)
            )
    summary = client.get(f"{V1}/audits/{aid}").json()
    listed = next(a for a in client.get(f"{V1}/revisions/{rev}/audits").json() if a["id"] == aid)
    expected_hash = None if legacy else stored["evidence_manifest"]["sha256"]
    assert summary["completeness"] == listed["completeness"] == stored.get("completeness")
    assert summary["evidence_manifest_sha256"] == listed["evidence_manifest_sha256"] == expected_hash
    assert summary["evidence_manifest"] == stored.get("evidence_manifest")
    if legacy:
        assert summary["scoring_config"] is None
    assert summary["counts"] == stored["counts"] and summary["mhi"] == stored["mhi"]
    if not legacy:
        assert summary["completeness"]["complete"] == (kind == "complete")
    if kind == "incomplete":
        assert summary["completeness"]["unresolved_rule_ids"] == ["IFC-SCHEMA"]
    schema = client.get("/openapi.json").json()
    response = schema["paths"][f"{V1}/audits/{{audit_id}}"]["get"]["responses"]["200"]
    assert response["content"]["application/json"]["schema"]["$ref"].endswith("/AuditSummaryOut")


def test_api_filters_unavailable_inputs_and_copilot_accepts_the_status(client, ifc_path):
    from sqlalchemy import update  # noqa: PLC0415

    from axiom.copilot.tools import TOOLS  # noqa: PLC0415
    from axiom.repo.tables import findings  # noqa: PLC0415

    aid = _upload(client, _model(client), ifc_path("rev1"))["result"]["audit_run_id"]
    with client.app.state.engine.begin() as conn:
        conn.execute(
            update(findings)
            .where(findings.c.audit_run_id == aid)
            .values(status="insufficient_data", evidence_json={"missing_inputs": ["geometry_volume_m3"]})
        )
    rows = client.get(f"{V1}/audits/{aid}/findings", params={"status": "insufficient_data"}).json()
    assert rows and all(r["evidence"]["missing_inputs"] == ["geometry_volume_m3"] for r in rows)
    tool = next(t for t in TOOLS if t["name"] == "findings")
    assert "insufficient_data" in tool["input_schema"]["properties"]["status"]["enum"]
