from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table, inspect, select

from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import spatial_nodes
from axiom.services import projects, standards
from axiom.standards import naming, resolve, standards_root
from tests.test_api import V1, _model, _upload, _wait, client  # noqa: F401 - client is a fixture

PROFILE = naming.load_profile(standards_root() / "iso19650" / "uk-na-guidance.yaml")
RULE = "ISO19650-STATUS-001"


@pytest.mark.parametrize(
    ("suitability", "revision", "status", "message"),
    [
        ("S0", "P01.2", "pass", ""),
        ("S1", "P01", "pass", ""),
        ("S2", "P02.12", "pass", ""),
        ("S3", "P03", "pass", ""),
        ("S4", "P04", "pass", ""),
        ("S5", "P05", "pass", ""),
        ("A1", "C01", "pass", ""),
        ("A9", "C09", "pass", ""),
        ("B2", "P03", "warning", "deprecated"),
        (None, None, "insufficient_data", "suitability code and revision code"),
        (None, "P01", "insufficient_data", "suitability code"),
        ("S2", " ", "insufficient_data", "revision code"),
        ("S9", "P01", "warning", "Unknown suitability"),
        ("A10", "C01", "warning", "Unknown suitability"),
        ("S2", "C01", "warning", "shared"),
        ("A1", "P01", "warning", "published"),
        ("S0", "P1", "warning", "wip"),
        ("S1", "P01.", "warning", "shared"),
        ("A1", "C01.1", "warning", "published"),
        ("S6", "P01", "warning", "withdrawn; use S4"),
        ("S7", "P01", "warning", "withdrawn; use S4"),
        ("CR", "C01", "warning", "withdrawn; use the project's A-code"),
    ],
)
def test_status_known_answers(
    suitability: str | None, revision: str | None, status: str, message: str
) -> None:
    result = naming.check_status_codes(suitability, revision, PROFILE)
    assert result.status == status
    assert message in result.message


def test_status_rule_requires_a_resolved_naming_profile() -> None:
    assert standards.run_status([], "S2", "C01", 1) is None
    assert standards.run_status(resolve("KZ", "building"), "S2", "C01", 1) is None
    result = standards.run_status(resolve("GB", "building"), "S2", "C01", 1)
    assert result is not None
    assert result.counts == {RULE: {"warning": 1}}
    (rule,) = result.rules
    assert (rule.version, rule.severity, rule.source.kind, rule.source.clause) == (
        "0.2", "medium", "ids", "5.1.7 / NA status and revision",
    )  # fmt: skip
    (finding,) = result.findings
    assert (finding.rule_id, finding.status, finding.actual) == (RULE, "warning", "C01")


def test_upload_round_trip(client: TestClient, ifc_path: Callable[[str], Path]) -> None:  # noqa: F811
    model_id = _model(client)
    project_id = client.get(f"{V1}/models/{model_id}").json()["project_id"]
    selection = f"{V1}/projects/{project_id}/standards"
    assert client.put(selection, json={"jurisdiction": "GB", "object_type": "building"}).status_code == 200
    url = f"{V1}/models/{model_id}/revisions"
    path = ifc_path("rev1")
    codes = {"suitability": "S2", "revision_code": "C01"}
    with path.open("rb") as file:
        response = client.post(url, files={"file": (path.name, file)}, data={"stage": "design", **codes})
    assert response.status_code == 202, response.text
    result = _wait(client, response.json()["job_id"])["result"]
    status = client.get(f"{V1}/audits/{result['audit_run_id']}").json()
    assert status["counts"][RULE] == {"warning": 1}
    assert RULE not in status["completeness"]["counts"]
    (row,) = client.get(url).json()
    detail = client.get(f"{V1}/revisions/{result['revision_id']}").json()
    for revision in (row, detail):
        assert {key: revision[key] for key in codes} == codes
    assert row["stage"] == "design"

    # Identical files keep the same revision and an upload without codes preserves its metadata.
    repeated = _upload(client, model_id, path)["result"]
    assert repeated["revision_id"] == result["revision_id"] and not repeated["created"]
    assert client.get(url).json()[0]["revision_code"] == "C01"
    assert client.get(url).json()[0]["suitability"] == "S2"


def test_legacy_and_unselected(client: TestClient, ifc_path: Callable[[str], Path]) -> None:  # noqa: F811
    model_id = _model(client)
    path = ifc_path("clean")
    first = _upload(client, model_id, path)["result"]
    project_id = client.get(f"{V1}/models/{model_id}").json()["project_id"]
    assert RULE not in client.get(f"{V1}/audits/{first['audit_run_id']}").json()["counts"]
    selection = f"{V1}/projects/{project_id}/standards"
    assert client.put(selection, json={"jurisdiction": "GB", "object_type": "building"}).status_code == 200
    second = _upload(client, model_id, path)["result"]
    report = client.get(f"{V1}/audits/{second['audit_run_id']}").json()
    assert report["counts"][RULE] == {"insufficient_data": 1}
    assert RULE not in report["completeness"]["unresolved_rule_ids"]
    detail = client.get(f"{V1}/revisions/{second['revision_id']}").json()
    assert detail["suitability"] is detail["revision_code"] is None


def test_migration_round_trip_preserves_existing_revision_and_children(tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0033")
    project = projects.create_project(engine, "Tower")
    model = projects.create_model(engine, project, "Structure")
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        legacy = Table("revisions", MetaData(), autoload_with=conn)
        revision = conn.execute(
            legacy.insert().returning(legacy.c.id),
            dict(model_id=model, seq=1, file_sha256="a" * 64, file_size=128,
                 schema_name="IFC4", length_scale=1.0, status="extracted", metadata_json={}),
        ).scalar_one()  # fmt: skip
        conn.execute(
            spatial_nodes.insert().values(revision_id=revision, global_id="p", ifc_class="IfcProject")
        )
        command.upgrade(config, "0034")
        upgraded = Table("revisions", MetaData(), autoload_with=conn)
        assert conn.execute(select(upgraded.c.suitability, upgraded.c.revision_code)).one() == (None, None)
        conn.execute(upgraded.update().values(suitability="A1", revision_code="C01"))
        command.downgrade(config, "0033")
        assert {"suitability", "revision_code"}.isdisjoint(
            col["name"] for col in inspect(conn).get_columns("revisions")
        )
        assert conn.execute(select(legacy.c.id, legacy.c.seq)).one() == (revision, 1)
        assert conn.execute(select(spatial_nodes.c.revision_id)).scalar_one() == revision
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
