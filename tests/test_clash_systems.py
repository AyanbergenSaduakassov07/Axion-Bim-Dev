"""Known-answer system buckets on generated IFC bodies."""

from pathlib import Path

import ifcopenshell.api.root
import ifcopenshell.api.system
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table, inspect, select

from axiom.api import create_app
from axiom.config import Settings
from axiom.repo import clash as clash_repo
from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import clash_results
from axiom.services import clash, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model
from tests.fixtures.factory import stable_guid
from tests.test_clash_matrix import _ingest_box, _run


def test_system_groups_include_unassigned_clashes_and_support_drill_down(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'systems.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project = projects.create_project(engine, "Tower")
        a, b = (projects.create_model(engine, project, name) for name in ("Structure", "MEP"))
        _ingest_box(engine, settings, a, "Slab", x=0, top=None)
        model, body = _model()
        profile = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=0.1)
        _extrude(model, body, "IfcPipeSegment", "Supply", profile, origin=(-0.25, 0, -0.3), depth=0.32)
        _extrude(model, body, "IfcPipeSegment", "Loose", profile, origin=(0.25, 0, -0.3), depth=0.32)
        supply = stable_guid("clash-Supply")
        loose = stable_guid("clash-Loose")
        system = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcDistributionSystem", name="HVAC supply"
        )
        ifcopenshell.api.system.assign_system(model, products=[model.by_guid(supply)], system=system)
        path = tmp_path / "mep.ifc"
        model.write(str(path))
        revisions.ingest(engine, b, path, files_dir=settings.files_dir)

        run, hits = _run(client, engine, settings, project, {"model_pairs": [[a, b]]})
        assert len(hits) == 2
        assert {hit["b_global_id"]: (hit["a_system"], hit["b_system"]) for hit in hits} == {
            supply: (None, "HVAC supply"),
            loose: (None, None),
        }
        run_path = f"/api/v1/clash-runs/{run['id']}"
        response = client.get(f"{run_path}/groups", params={"by": "system"})
        assert response.status_code == 200, response.text
        groups = response.json()
        assert (groups["by"], groups["total_groups"]) == ("system", 2)
        assert {group["key"]: group["count"] for group in groups["items"]} == {
            "HVAC supply": 1,
            "(no system)": 1,
        }
        for group, guid in (("HVAC supply", supply), ("(no system)", loose)):
            response = client.get(f"{run_path}/results", params={"group_by": "system", "group": group})
            assert response.status_code == 200, response.text
            assert response.json()["total"] == 1
            assert [item["b_global_id"] for item in response.json()["items"]] == [guid]

        response = client.post(f"{run_path}/issues", json={"group_by": "system", "group": "HVAC supply"})
        assert response.status_code == 200, response.text
        assert response.json() == {"issues": 1}


@pytest.mark.parametrize("fallback", [False, True])
def test_system_names_are_sorted_and_ignore_unnamed_systems(
    fallback: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, _ = _model()
    pipe = ifcopenshell.api.root.create_entity(model, ifc_class="IfcPipeSegment")
    wall = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall")
    for ifc_class, name, element in (
        ("IfcDistributionSystem", "Z supply", pipe),
        ("IfcSystem", "A branch", pipe),
        ("IfcSystem", None, pipe),
        ("IfcBuildingSystem", "Facade", wall),
    ):
        system = ifcopenshell.api.root.create_entity(model, ifc_class=ifc_class, name=name)
        ifcopenshell.api.system.assign_system(model, products=[element], system=system)
    if fallback:
        monkeypatch.delattr("ifcopenshell.util.system.get_element_systems", raising=False)
    assert clash._system_name(pipe) == "A branch, Z supply"
    assert clash._system_name(wall) == "Facade"


def test_system_columns_migrate_without_losing_existing_clashes(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'legacy.db'}")
    engine = get_engine(settings.db_url)
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0032")
    project = projects.create_project(engine, "Tower")
    model_id = projects.create_model(engine, project, "Structure")
    revision = _ingest_box(engine, settings, model_id, "Slab", x=0, top=None)
    result = dict(
        a_revision_id=revision,
        b_revision_id=revision,
        a_global_id="a",
        b_global_id="b",
        a_ifc_class="IfcSlab",
        b_ifc_class="IfcSlab",
        depth_m=0.02,
        x=0,
        y=0,
        z=0,
    )
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        run_id = clash_repo.insert_run(
            conn,
            dict(
                project_id=project,
                tolerance_m=0.01,
                status="done",
                revision_ids=[revision],
                duration_s=0,
                engine="legacy",
            ),
            [result],
        )
        command.upgrade(config, "0033")
        results = Table("clash_results", MetaData(), autoload_with=conn)
        assert conn.execute(select(results.c.run_id, results.c.a_system, results.c.b_system)).one() == (
            run_id,
            None,
            None,
        )
        command.downgrade(config, "0032")
        assert {"a_system", "b_system"}.isdisjoint(
            c["name"] for c in inspect(conn).get_columns("clash_results")
        )
        assert conn.execute(select(clash_results.c.run_id, clash_results.c.depth_m)).one() == (run_id, 0.02)
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
