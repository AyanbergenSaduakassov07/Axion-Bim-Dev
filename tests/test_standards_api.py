"""Project pack selection, audits on resolved packs, pack record in reproducibility and certificate."""

from axiom.certificate import digest
from axiom.standards.loin import GEOMETRY
from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture

KZ = {"jurisdiction": "KZ", "object_type": "building"}
GB = {"jurisdiction": "GB", "object_type": "building"}


def _project_id(c, mid: int) -> int:
    return c.get(f"{V1}/models/{mid}").json()["project_id"]


def test_catalog_and_selection_roundtrip(client):  # noqa: F811
    c = client
    pid = _project_id(c, _model(c))
    packs = {p["id"]: p for p in c.get(f"{V1}/standards/packs").json()}
    assert set(packs) == {"kz-itz-template-buildings", "kz-itz-template-mep", "iso19650-uk-na-guidance"}
    assert all(p["draft"] for p in packs.values())
    assert {key for key, pack in packs.items() if pack["loin"]} == {
        "kz-itz-template-buildings",
        "kz-itz-template-mep",
    }
    assert c.get(f"{V1}/projects/{pid}/standards").json() == {
        "jurisdiction": None, "object_type": None, "building_use": None, "packs": [],
    }  # fmt: skip
    r = c.put(f"{V1}/projects/{pid}/standards", json=KZ)
    assert r.status_code == 200 and r.json()["packs"][0]["status"] == "draft"
    assert r.json()["packs"] == [packs[p["id"]] for p in r.json()["packs"]]
    assert c.get(f"{V1}/projects/{pid}/standards").json()["jurisdiction"] == "KZ"
    assert c.put(f"{V1}/projects/{pid}/standards", json={}).json()["packs"] == []


def test_selection_rejects_unknown_or_half_set(client):  # noqa: F811
    c = client
    pid = _project_id(c, _model(c))
    for body in ({"jurisdiction": "XX", "object_type": "building"}, {"jurisdiction": "KZ"}):
        assert c.put(f"{V1}/projects/{pid}/standards", json=body).status_code == 400


def test_audit_runs_pack_and_certificate_records_it(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    pid = _project_id(c, mid)
    c.put(f"{V1}/projects/{pid}/standards", json=KZ)
    c.put(
        f"{V1}/projects/{pid}/gate-policy",
        json={"min_score": 0, "block_severity": "critical", "require_ids": False},
    )
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]
    summary = c.get(f"{V1}/audits/{aid}").json()
    rec, mep = summary["reproducibility"]["packs"]
    assert rec["id"] == "kz-itz-template-buildings" and rec["status"] == "draft"
    assert mep["id"] == "kz-itz-template-mep"
    kz_rules = [r for r in summary["rules"] if "kz-itz-template-buildings@" in r["source"]["reference"]]
    assert len(kz_rules) == 14
    assert all("kz-itz-template-buildings@0.2 [draft]" in r["source"]["reference"] for r in kz_rules)

    cert = c.post(f"{V1}/audits/{aid}/certificates", json={"issued_by": "t"}).json()
    p, _mep = cert["payload"]["packs"]
    assert p["pack"] == "kz-itz-template-buildings@0.2" and p["sha256"] == rec["sha256"]
    assert cert["valid"] is True


def test_unselected_project_audit_has_no_packs(client, ifc_path):  # noqa: F811
    c = client
    aid = _upload(c, _model(c), ifc_path("rev1"))["result"]["audit_run_id"]
    assert c.get(f"{V1}/audits/{aid}").json()["reproducibility"]["packs"] == []


def test_changing_a_pack_hash_changes_the_certificate_digest():
    payload = {"decision": "accepted", "packs": [{"pack": "p@1", "status": "draft", "sha256": "aa" * 32}]}
    other = {**payload, "packs": [{**payload["packs"][0], "sha256": "bb" * 32}]}
    assert digest(payload) != digest(other)
    assert digest(payload) == "c99be61a33b760f760191744b49f140fc928c3bee71e3a244d726d6492f3543d"


def test_pack_only_audit_counts_as_ids_checked(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    c.put(f"{V1}/projects/{_project_id(c, mid)}/standards", json=KZ)
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]
    reasons = c.get(f"{V1}/audits/{aid}/gate").json()["reasons"]
    assert {"code": "ids_not_evaluated"} not in reasons


def test_naming_pack_checks_the_model_name_and_is_certified(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)  # model "Structure" is not an ISO 19650 container ID
    assert c.put(f"{V1}/projects/{_project_id(c, mid)}/standards", json=GB).status_code == 200
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]
    summary = c.get(f"{V1}/audits/{aid}").json()
    (rec,) = summary["reproducibility"]["packs"]
    assert rec["id"] == "iso19650-uk-na-guidance"
    (rule,) = [r for r in summary["rules"] if r["id"] == "ISO19650-NAME-001"]
    assert "5.1.7" in rule["source"]["reference"]
    findings = c.get(f"{V1}/audits/{aid}/findings").json()
    rows = findings["items"] if isinstance(findings, dict) else findings
    assert [f["issue_key"] for f in rows if f["rule_id"] == "ISO19650-NAME-001"] == ["name:fields"]


def test_pack_loin_lists_iso_7817_facets_and_ids_objects(client):  # noqa: F811
    r = client.get(f"{V1}/standards/packs/kz-itz-template-buildings/loin")
    assert r.status_code == 200
    loin = r.json()
    assert loin["standard"] == "ISO 7817-1:2024" and loin["milestones"] == ["design", "working"]
    assert set(GEOMETRY) <= set(loin["geometry"])
    wall = next(o for o in loin["objects"] if o["specification"] == "KZ-WALL")
    assert wall["object"] == ["entity:IFCWALL|IFCWALLSTANDARDCASE"]
    assert "property:Pset_WallCommon.LoadBearing" in wall["alphanumeric"]
    # a naming-only pack declares no LOIN; an unknown pack is not found
    assert client.get(f"{V1}/standards/packs/iso19650-uk-na-guidance/loin").status_code == 404
    assert client.get(f"{V1}/standards/packs/nope/loin").status_code == 404
