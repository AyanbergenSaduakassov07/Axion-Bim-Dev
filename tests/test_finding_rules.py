"""W44-T4: rule summaries retain filter, provenance, and gate semantics."""

from sqlalchemy import insert, select

from axiom.repo.tables import findings
from tests import test_api
from tests.test_api import V1, _model, _upload

client = test_api.client


def _insert(conn, audit_id: int, rule_id: str, **fields) -> None:
    row = dict(conn.execute(select(findings).where(findings.c.audit_run_id == audit_id)).mappings().first())
    row.pop("id")
    conn.execute(insert(findings), row | {"rule_id": rule_id} | fields)


def test_rule_summaries_count_distinct_elements_across_findings_and_respect_filters(client, ifc_path):
    aid = _upload(client, _model(client), ifc_path("rev1"))["result"]["audit_run_id"]
    with client.app.state.engine.begin() as conn:
        shared = {"global_id": "audit-element", "severity": "low", "status": "warning", "step_id": 100}
        _insert(conn, aid, "bSI-TEST", **(shared | {"identity_key": "a"}))
        _insert(
            conn, aid, "bSI-TEST", **(shared | {"identity_key": "b", "severity": "high", "status": "fail"})
        )
        _insert(conn, aid, "bSI-TEST", **(shared | {"identity_key": "c", "global_id": None, "step_id": 200}))
        _insert(conn, aid, "bSI-TEST", **(shared | {"identity_key": "d", "global_id": None, "step_id": None}))
    url = f"{V1}/audits/{aid}/findings/rules"
    response = client.get(url)
    assert response.status_code == 200
    by_rule = {row["rule_id"]: row for row in response.json()}
    assert len(by_rule) == len(response.json())
    bulk = by_rule["bSI-TEST"]
    assert (bulk["n"], bulk["element_count"], bulk["severity"]) == (4, 2, "high")
    assert bulk["export_settings"] is True
    assert by_rule["MAT-001"]["title"]
    assert by_rule["MAT-001"]["source"]["label"]
    filtered = client.get(url, params={"rule": "bSI-TEST", "status": "warning", "global_id": "audit-element"})
    [one] = filtered.json()
    assert (one["n"], one["element_count"], one["severity"]) == (1, 1, "low")


def test_rule_summaries_prioritize_current_delivery_blocks(client, ifc_path):
    model = _model(client)
    project = client.get(f"{V1}/models/{model}").json()["project_id"]
    aid = _upload(client, model, ifc_path("rev1"))["result"]["audit_run_id"]
    [revision] = client.get(f"{V1}/models/{model}/revisions").json()
    ids_finding = "a" * 40
    with client.app.state.engine.begin() as conn:
        _insert(conn, aid, "IDS:TEST", identity_key=ids_finding, severity="high", status="fail")
        _insert(
            conn, aid, "IFC-SCHEMA", identity_key="b" * 40, severity="critical", status="fail",
            issue_key="schema:IfcWall.WR", evidence_json={"layer": "express_rules"},
        )  # fmt: skip
    url = f"{V1}/audits/{aid}/findings/rules"

    def blocking() -> set[str]:
        return {row["rule_id"] for row in client.get(url).json() if row["blocking"]}

    assert blocking() == {"IFC-SCHEMA", "IDS:TEST"}  # default policy blocks `high` (D-63)
    assert (
        client.put(
            f"{V1}/projects/{project}/gate-policy",
            json={"min_score": 80, "block_severity": "high", "require_ids": False},
        ).status_code
        == 200
    )
    assert blocking() == {"IFC-SCHEMA", "IDS:TEST"}
    assert client.put(f"{V1}/revisions/{revision['id']}/stage", json={"stage": "design"}).status_code == 200
    assert blocking() == {"IDS:TEST"}
    assert (
        client.put(
            f"{V1}/models/{model}/issues", json={"identity_keys": [ids_finding], "state": "accepted"}
        ).status_code
        == 200
    )
    assert blocking() == set()
