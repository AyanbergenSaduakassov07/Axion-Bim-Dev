"""Known-answer door and window approach checks on generated IFC bodies."""

from math import sqrt
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.feature
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs.runner import Runner
from axiom.repo import clash as clash_repo
from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import clash_results, clash_runs
from axiom.services import jobs, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid
from tests.test_clash_matrix import add_revision_codes


def _add_filling(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    filling_class: str,
    direction: tuple[float, float],
) -> None:
    for ifc_class, name, width, thickness in (
        ("IfcWall", "Wall", 4.0, 0.6),
        ("IfcOpeningElement", "Void", 0.95, 0.7),
        (filling_class, "Filling", 1.0, 0.1),
        ("IfcBuildingElementProxy", "Other filling", 0.5, 0.4),
        ("IfcSpace", "Space", 1.0, 1.0),
    ):
        _extrude(
            model,
            body,
            ifc_class,
            name,
            _rectangle(model, width, thickness),
            origin=(10.0, 20.0, 1.0 if name != "Wall" else 0.0),
            depth=3.5 if name == "Wall" else 2.0,
            x_axis=(*direction, 0.0),
        )
    wall, opening, filling, other = (
        model.by_guid(stable_guid(f"clash-{name}")) for name in ("Wall", "Void", "Filling", "Other filling")
    )
    ifcopenshell.api.feature.add_feature(model, feature=opening, element=wall)
    ifcopenshell.api.feature.add_filling(model, opening=opening, element=filling)
    ifcopenshell.api.feature.add_filling(model, opening=opening, element=other)


def _ingest(engine: Engine, model_id: int, model: ifcopenshell.file, settings: Settings) -> int:
    path = settings.data_dir / f"fixture-{model_id}.ifc"
    model.write(str(path))
    return revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id


@pytest.mark.parametrize(
    ("filling_class", "distance", "same_model", "expected_reason"),
    [
        ("IfcDoor", 0.5, True, "blocks door approach"),
        ("IfcDoor", 1.5, True, None),
        ("IfcDoor", -0.5, True, "blocks door approach"),
        ("IfcWindow", 0.2, False, "blocks window"),
        ("IfcWindow", 0.5, False, None),
    ],
)
def test_clash_openings_via_job(
    tmp_path: Path, filling_class: str, distance: float, same_model: bool, expected_reason: str | None
) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'openings.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project = projects.create_project(engine, "Tower")
        blocker_id = projects.create_model(engine, project, "Blockers")
        filling_id = blocker_id if same_model else projects.create_model(engine, project, "Fillings")
        blockers, blocker_body = _model()
        fillings, filling_body = (blockers, blocker_body) if same_model else _model()
        direction = (1.0, 0.0) if same_model else (sqrt(0.5), sqrt(0.5))
        _add_filling(fillings, filling_body, filling_class, direction)
        ux, uy = direction
        for name, offset, depth in (("Column", 0.0, distance), ("Beside", 0.65, 0.2)):
            _extrude(
                blockers,
                blocker_body,
                "IfcColumn",
                name,
                _rectangle(blockers, 0.1, 0.1),
                origin=(10 + ux * offset - uy * depth, 20 + uy * offset + ux * depth, 1.5),
                depth=1.0,
            )
        _ingest(engine, blocker_id, blockers, settings)
        if not same_model:
            _ingest(engine, filling_id, fillings, settings)

        pairs = [[filling_id, blocker_id]]
        response = client.post(
            f"/api/v1/projects/{project}/clash-runs", json={"mode": "openings", "model_pairs": pairs}
        )
        assert response.status_code == 202, response.text
        assert Runner(engine, settings).run_once()
        job = jobs.get_job(engine, response.json()["job_id"])
        assert job["status"] == "done", job
        run_path = f"/api/v1/clash-runs/{job['result']['clash_run_id']}"
        run = client.get(run_path).json()
        assert (run["mode"], run["status"], run["engine"], run["model_pairs"]) == (
            "openings",
            "done",
            "openings-v1",
            pairs,
        )
        items = client.get(f"{run_path}/results").json()["items"]
        if expected_reason is None:
            assert items == []
        else:
            (hit,) = items
            assert (hit["a_global_id"], hit["b_global_id"], hit["kind"], hit["reason"]) == (
                stable_guid("clash-Filling"),
                stable_guid("clash-Column"),
                "hard",
                expected_reason,
            )


@pytest.mark.parametrize("pairs", [{}, {"model_pairs": []}])
def test_clash_openings_requires_model_pairs(tmp_path: Path, pairs: dict) -> None:
    app = create_app(Settings(tmp_path, f"sqlite:///{tmp_path / 'openings.db'}"), run_jobs=False)
    with TestClient(app) as client:
        project = projects.create_project(app.state.engine, "Tower")
        response = client.post(f"/api/v1/projects/{project}/clash-runs", json={"mode": "openings", **pairs})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["message"] == "invalid or missing: body"


def test_clash_openings_migration_round_trip(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'legacy.db'}")
    engine = get_engine(settings.db_url)
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0030")
        add_revision_codes(conn)
    project = projects.create_project(engine, "Tower")
    model_id = projects.create_model(engine, project, "Model")
    model, body = _model()
    _add_filling(model, body, "IfcDoor", (1.0, 0.0))
    revision = _ingest(engine, model_id, model, settings)
    values = dict(project_id=project, tolerance_m=0, status="done", revision_ids=[revision], duration_s=0)
    row = dict(
        a_revision_id=revision,
        b_revision_id=revision,
        a_global_id="a",
        b_global_id="b",
        a_ifc_class="IfcDoor",
        b_ifc_class="IfcColumn",
        depth_m=0,
        x=0,
        y=0,
        z=0,
    )
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        legacy = clash_repo.insert_run(conn, dict(values, mode="zones", engine="legacy"), [row])
        command.upgrade(config, "0031")
        openings = clash_repo.insert_run(conn, dict(values, mode="openings", engine="openings-v1"), [row])
        assert conn.scalars(select(clash_results.c.run_id).order_by(clash_results.c.id)).all() == [
            legacy,
            openings,
        ]
        command.downgrade(config, "0030")
        assert conn.execute(select(clash_runs.c.id, clash_runs.c.mode)).all() == [(legacy, "zones")]
        assert conn.scalars(select(clash_results.c.run_id)).all() == [legacy]
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        with pytest.raises(IntegrityError, match="ck_clash_runs_mode"):
            clash_repo.insert_run(conn, dict(values, mode="openings", engine="openings-v1"), [])
        command.upgrade(config, "0031")
        assert clash_repo.insert_run(conn, dict(values, mode="openings", engine="openings-v1"), [row])


def test_clash_openings_without_doors_or_windows_is_not_evaluated(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'openings.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project = projects.create_project(engine, "Tower")
        model_id = projects.create_model(engine, project, "No fillings")
        model, body = _model()
        _extrude(model, body, "IfcColumn", "Column", _rectangle(model, 0.1, 0.1), origin=(0, 0, 0), depth=1.0)
        _ingest(engine, model_id, model, settings)
        response = client.post(
            f"/api/v1/projects/{project}/clash-runs",
            json={"mode": "openings", "model_pairs": [[model_id, model_id]]},
        )
        assert Runner(engine, settings).run_once()
        job = jobs.get_job(engine, response.json()["job_id"])
        run = client.get(f"/api/v1/clash-runs/{job['result']['clash_run_id']}").json()
    assert (run["status"], run["result_count"]) == ("not_evaluated", 0)
    assert "door or window" in run["reason"]
