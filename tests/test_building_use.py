"""Project building use and its provenance across the API and IFC checks."""

from typing import get_args

import pytest
from alembic import command
from sqlalchemy import inspect, select

from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import projects
from axiom.rules.kz_norms import run_norms
from axiom.rules.kz_norms.common import BUILDING_USES, BuildingUse, resolve_building_use
from axiom.tep import measure_tep
from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture
from tests.test_kz_norms import _exit, _fixture

SCHOOL_EXIT = "KZ-NORM-3.02-107-2014-4.2.2.29"


def test_api_categories_match_recognized_ifc_categories():
    assert set(get_args(BuildingUse.__value__)) == set(BUILDING_USES)


@pytest.mark.parametrize(
    ("ifc_use", "project_use", "expected", "source", "conflict"),
    [
        ("school", None, "school", "из модели", None),
        (None, "school", "school", "указано в проекте", None),
        (None, None, None, None, None),
        ("school", "residential", "school", "из модели", "residential"),
    ],
)
def test_building_use_precedence(ifc_use, project_use, expected, source, conflict):
    _, building = _fixture(ifc_use)
    use = resolve_building_use(building, project_use)
    assert use["building_use"] == expected
    assert use["building_use_source"] == source
    assert use.get("building_use_project") == conflict


@pytest.mark.parametrize(("ifc_use", "project_use"), [(None, "school"), ("school", "residential")])
def test_school_norm_evaluates_and_records_use(ifc_use, project_use):
    model, building = _fixture(ifc_use)
    door = _exit(building, "Classroom", 16, 899)
    out = run_norms(model, 42, building_use=project_use)
    assert out.counts[SCHOOL_EXIT] == {"fail": 1}
    (finding,) = [f for f in out.findings if f.global_id == door.GlobalId and f.rule_id == SCHOOL_EXIT]
    assert finding.evidence["building_use"] == "school"
    assert finding.evidence["building_use_source"] == ("из модели" if ifc_use else "указано в проекте")
    assert finding.evidence.get("building_use_project") == ("residential" if ifc_use else None)


def test_tep_fallback_leaves_explicit_method_in_control():
    model, _ = _fixture(None)
    by_default = measure_tep(model, building_use="residential")
    assert any("СП РК 3.02-101" in item.method and "указано в проекте" in item.method for item in by_default)
    assert all("СП РК" not in item.method for item in measure_tep(model, "axiom", building_use="residential"))


def test_project_building_use_roundtrip(client):  # noqa: F811
    project = client.post(f"{V1}/projects", json={"name": "School"}).json()
    url = f"{V1}/projects/{project['id']}/standards"
    settings = {"jurisdiction": "KZ", "object_type": "building"}
    assert project["building_use"] is None
    assert client.put(url, json=settings).status_code == 200
    selected = client.put(url, json={"building_use": "school"}).json()
    assert (selected["building_use"], selected["jurisdiction"], selected["object_type"]) == (
        "school",
        "KZ",
        "building",
    )
    assert client.put(url, json=settings).json()["building_use"] == "school"
    assert client.get(f"{V1}/projects").json()[0]["building_use"] == "school"
    assert client.put(url, json={**settings, "building_use": "warehouse"}).status_code == 422
    assert client.get(url).json()["building_use"] == "school"
    assert client.put(url, json={"building_use": None}).json()["building_use"] is None


def test_audit_and_revision_endpoints_use_project_setting(client, tmp_path):  # noqa: F811
    model_id = _model(client)
    project_id = client.get(f"{V1}/models/{model_id}").json()["project_id"]
    assert (
        client.put(
            f"{V1}/projects/{project_id}/standards",
            json={"jurisdiction": "KZ", "object_type": "building", "building_use": "school"},
        ).status_code
        == 200
    )
    model, building = _fixture(None)
    _exit(building, "Classroom", 16, 899)
    path = tmp_path / "school.ifc"
    model.write(path)
    result = _upload(client, model_id, path, stage="design")["result"]
    audit_url = f"{V1}/audits/{result['audit_run_id']}"
    audit = client.get(audit_url).json()
    assert audit["counts"][SCHOOL_EXIT] == {"fail": 1}
    assert audit["reproducibility"]["building_use"] == "school"
    report = client.post(f"{audit_url}/reports").json()
    assert report["model_review"]["passport"]["buildings"][0]["building_use_source"] == "указано в проекте"
    revision = f"{V1}/revisions/{result['revision_id']}"
    assert client.get(f"{revision}/passport").json()["buildings"][0]["building_use"] == "school"
    assert any("указано в проекте" in row["method"] for row in client.get(f"{revision}/tep").json())


def test_building_use_migration_roundtrip(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0034")
        project_id = conn.execute(
            projects.insert().values(name="School").returning(projects.c.id)
        ).scalar_one()
        command.upgrade(config, "head")
        assert conn.execute(select(projects.c.building_use)).scalar_one() is None
        conn.execute(projects.update().where(projects.c.id == project_id).values(building_use="school"))
        command.downgrade(config, "0034")
        assert "building_use" not in {column["name"] for column in inspect(conn).get_columns("projects")}
        assert conn.execute(select(projects.c.id, projects.c.name)).one() == (project_id, "School")
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
