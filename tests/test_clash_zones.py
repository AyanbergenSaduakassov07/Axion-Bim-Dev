"""Known-answer clearance zones built from synthetic IFC geometry."""

from math import sqrt
from pathlib import Path

import ifcopenshell
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs.runner import Runner
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.services import clash, jobs, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid
from tests.test_clash_matrix import add_revision_codes


def _add_zone(model: ifcopenshell.file, body: ifcopenshell.entity_instance) -> None:
    axis = sqrt(0.5)
    _extrude(
        model,
        body,
        "IfcSpace",
        "Plant",
        _rectangle(model, 4, 4),
        origin=(0, 0, 0),
        depth=2,
        x_axis=(axis, axis, 0),
    )
    model.by_type("IfcSpace")[0].LongName = "Maintenance area"


def _add_elements(model: ifcopenshell.file, body: ifcopenshell.entity_instance) -> None:
    for name, origin in (("Inside", (0, 0, 0.5)), ("Crossing", (2.8, 0, 0.5)), ("Outside", (2.5, 2.5, 0.5))):
        _extrude(
            model,
            body,
            "IfcBuildingElementProxy",
            name,
            _rectangle(model, 0.5, 0.5),
            origin=origin,
            depth=0.5,
        )
    _extrude(
        model, body, "IfcOpeningElement", "Opening", _rectangle(model, 0.5, 0.5), origin=(0, 0, 1), depth=0.5
    )


def _ingest(engine: Engine, model_id: int, model: ifcopenshell.file, settings: Settings) -> int:
    path = settings.data_dir / f"fixture-{model_id}.ifc"
    model.write(str(path))
    return revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id


@pytest.mark.parametrize(
    ("same_model", "zone_names", "expected_status"),
    [
        (True, None, "done"),
        (False, ["Plan*"], "done"),
        (False, ["Maintenance ar?a"], "done"),
        (False, ["Boiler*"], "not_evaluated"),
        (False, [], "invalid"),
        (False, [" "], "invalid"),
    ],
)
def test_clash_zones_via_job(
    tmp_path: Path, same_model: bool, zone_names: list[str] | None, expected_status: str
) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'zones.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project = projects.create_project(engine, "Tower")
        element_id = projects.create_model(engine, project, "Elements")
        zone_id = element_id if same_model else projects.create_model(engine, project, "Zones")
        elements, element_body = _model()
        _add_elements(elements, element_body)
        zones, zone_body = (elements, element_body) if same_model else _model()
        _add_zone(zones, zone_body)
        _ingest(engine, element_id, elements, settings)
        if not same_model:
            _ingest(engine, zone_id, zones, settings)

        response = client.post(
            f"/api/v1/projects/{project}/clash-runs",
            json={"mode": "zones", "model_pairs": [[zone_id, element_id]], "zone_names": zone_names},
        )
        if expected_status == "invalid":
            assert response.status_code == 400, response.text
            assert "zone_names" in response.json()["error"]["message"]
            return
        assert response.status_code == 202, response.text
        assert Runner(engine, settings).run_once()
        job = jobs.get_job(engine, response.json()["job_id"])
        assert job["status"] == "done", job
        run_path = f"/api/v1/clash-runs/{job['result']['clash_run_id']}"
        run = client.get(run_path).json()
        assert (run["mode"], run["zone_names"], run["status"]) == ("zones", zone_names, expected_status)
        if expected_status == "not_evaluated":
            assert repr(zone_names) in run["reason"]
            assert run["result_count"] == 0
            return
        assert run["model_pairs"] == [[zone_id, element_id]]
        page = client.get(f"{run_path}/results").json()
        assert {item["a_global_id"] for item in page["items"]} == {stable_guid("clash-Plant")}
        assert {item["b_global_id"]: (item["kind"], item["reason"]) for item in page["items"]} == {
            stable_guid("clash-Inside"): ("soft", "inside zone"),
            stable_guid("clash-Crossing"): ("hard", "crosses zone boundary"),
        }


def test_clash_zones_migration_preserves_legacy_results(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'legacy.db'}")
    engine = get_engine(settings.db_url)
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0029")
        add_revision_codes(conn)
    model_id = projects.ensure_model(engine, "Tower", "Elements")
    model, body = _model()
    _add_elements(model, body)
    revision = _ingest(engine, model_id, model, settings)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO clash_runs (id, project_id, tolerance_m, status, revision_ids, "
                "engine, duration_s) VALUES (1, 1, 0.01, 'done', :revisions, 'ifcopenshell-tree', 0)"
            ),
            {"revisions": f"[{revision}]"},
        )
        conn.execute(
            text(
                "INSERT INTO clash_results (id, run_id, a_revision_id, b_revision_id, a_global_id, "
                "b_global_id, a_ifc_class, b_ifc_class, depth_m, x, y, z) "
                "VALUES (1, 1, :revision, :revision, 'a', 'b', 'IfcBeam', 'IfcBeam', 0.1, 0, 0, 0)"
            ),
            {"revision": revision},
        )

        add_revision_codes(conn, drop=True)
    migrate(engine)
    run = clash.get_run(engine, 1)
    assert (run["mode"], run["zone_names"], run["result_count"]) == ("hard", None, 1)
    (item,) = clash.results(engine, 1, offset=0, limit=10)["items"]
    assert (item["id"], item["kind"], item["reason"], item["depth_m"]) == (1, "hard", None, 0.1)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO clash_runs (id, project_id, tolerance_m, status, revision_ids, engine, "
                "duration_s, mode) VALUES (2, 1, 0, 'done', :revisions, 'zones-engine', 0, 'zones')"
            ),
            {"revisions": f"[{revision}]"},
        )
        conn.execute(
            text(
                "INSERT INTO clash_results (id, run_id, a_revision_id, b_revision_id, a_global_id, "
                "b_global_id, a_ifc_class, b_ifc_class, depth_m, x, y, z, kind) "
                "VALUES (2, 2, :revision, :revision, 'z', 'b', 'IfcSpace', 'IfcBeam', 0, 0, 0, 0, 'soft')"
            ),
            {"revision": revision},
        )
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0029")
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT id FROM clash_runs").scalars().all() == [1]
        assert conn.exec_driver_sql("SELECT id FROM clash_results").scalars().all() == [1]


def test_clash_zones_requires_model_pairs(tmp_path: Path) -> None:
    app = create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'zones.db'}"), run_jobs=False)
    with TestClient(app) as client:
        project = projects.create_project(app.state.engine, "Tower")
        response = client.post(f"/api/v1/projects/{project}/clash-runs", json={"mode": "zones"})
    assert response.status_code == 422, response.text
