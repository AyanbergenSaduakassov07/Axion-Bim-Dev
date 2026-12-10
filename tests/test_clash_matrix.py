"""Known-answer model-pair clash thresholds on generated IFC bodies."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, MetaData, Table, inspect, select

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs.runner import Runner
from axiom.repo import clash as clash_repo
from axiom.repo.db import alembic_config, get_engine
from axiom.repo.tables import clash_results, clash_runs
from axiom.services import jobs, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid


def add_revision_codes(conn: Connection, *, drop: bool = False) -> None:
    """Legacy-schema tests ingest through head code, which selects the 0034 revision columns.

    Call with drop=True before upgrading past 0034, so that migration adds them itself.
    """
    for column in ("suitability", "revision_code"):
        sql = f"DROP COLUMN {column}" if drop else f"ADD COLUMN {column} TEXT"
        conn.exec_driver_sql(f"ALTER TABLE revisions {sql}")


def _ingest_box(
    engine: Engine, settings: Settings, model_id: int, name: str, *, x: float, top: float | None
) -> int:
    model, body = _model()
    if top is None:
        _extrude(model, body, "IfcSlab", name, _rectangle(model, 1.0, 1.0), origin=(x, 0, 0), depth=0.6)
    else:
        profile = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=0.1)
        _extrude(model, body, "IfcPipeSegment", name, profile, origin=(x, 0.3, -0.3), depth=0.3 + top)
    path = settings.data_dir / f"{name}.ifc"
    model.write(str(path))
    return revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id


def _project_models(
    engine: Engine, settings: Settings, second_top: float, third_top: float | None = None
) -> tuple[int, int, int, int]:
    project = projects.create_project(engine, "Tower")
    a, b, c = (projects.create_model(engine, project, name) for name in ("A", "B", "C"))
    _ingest_box(engine, settings, a, "Slab", x=0, top=None)
    _ingest_box(engine, settings, b, "Pipe B", x=-0.25, top=second_top)
    if third_top is not None:
        _ingest_box(engine, settings, c, "Pipe C", x=0.25, top=third_top)
    return project, a, b, c


def _run(
    client: TestClient, engine: Engine, settings: Settings, project: int, payload: dict
) -> tuple[dict, list]:
    response = client.post(f"/api/v1/projects/{project}/clash-runs", json=payload)
    assert response.status_code == 202, response.text
    assert Runner(engine, settings).run_once()
    job = jobs.get_job(engine, response.json()["job_id"])
    assert job["status"] == "done", job
    run_path = f"/api/v1/clash-runs/{job['result']['clash_run_id']}"
    run = client.get(run_path).json()
    assert run["status"] == "done", run
    return run, client.get(f"{run_path}/results").json()["items"]


def test_clash_matrix_hard_tolerance_is_unordered_and_pair_specific(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'matrix.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project, a, b, c = _project_models(engine, settings, second_top=0.02, third_top=0.02)
        payload = {"tolerance_m": 0.01, "model_pairs": [[a, b], [a, c]]}
        baseline, hits = _run(client, engine, settings, project, payload)
        assert len(hits) == 2
        assert [hit["depth_m"] for hit in hits] == pytest.approx([0.02, 0.02])

        pair = {"a_model_id": b, "b_model_id": a, "tolerance_m": 0.05, "responsible": "MEP"}
        run, hits = _run(client, engine, settings, project, {**payload, "pair_settings": [pair]})
        (hit,) = hits
        assert hit["b_global_id"] == stable_guid("clash-Pipe C")
        assert run["pair_settings"] == [{**pair, "clearance_m": None, "insulation": None}]
        assert baseline["pair_settings"] is None
        listed = client.get(f"/api/v1/projects/{project}/clash-runs").json()
        assert listed[0]["pair_settings"] == run["pair_settings"]
        reversed_pairs = {**payload, "model_pairs": [[b, a], [a, c]], "pair_settings": [pair]}
        _, hits = _run(client, engine, settings, project, reversed_pairs)
        assert [h["b_global_id"] for h in hits] == [stable_guid("clash-Pipe C")]  # lookup is unordered


@pytest.mark.parametrize(("override", "found"), [({}, False), ({"clearance_m": 0.05}, True)])
def test_clash_matrix_clearance_override_and_fallback(tmp_path: Path, override: dict, found: bool) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'matrix.db'}")
    app = create_app(settings, run_jobs=False)
    engine = app.state.engine
    with TestClient(app) as client:
        project, a, b, _ = _project_models(engine, settings, second_top=-0.03)
        pair = {"a_model_id": b, "b_model_id": a, "tolerance_m": 0.01, **override}
        run, hits = _run(
            client,
            engine,
            settings,
            project,
            {"mode": "clearance", "clearance_m": 0.02, "pair_settings": [pair]},
        )
        assert bool(hits) is found
        if found:
            assert hits[0]["distance_m"] == pytest.approx(0.03)
        assert run["pair_settings"][0]["clearance_m"] == override.get("clearance_m")


def test_clash_matrix_rejects_invalid_settings(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'matrix.db'}")
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        project, a, b, _ = _project_models(app.state.engine, settings, second_top=0.02)
        pair = {"a_model_id": a, "b_model_id": b, "tolerance_m": 0.01}
        cases = {
            "unknown model": {"pair_settings": [{**pair, "b_model_id": 999}]},
            "duplicate pair": {"pair_settings": [pair, {**pair, "a_model_id": b, "b_model_id": a}]},
            "tolerance out of range": {"pair_settings": [{**pair, "tolerance_m": 0.51}]},
            "clearance out of range": {"pair_settings": [{**pair, "clearance_m": 0.0}]},
            "responsible too long": {"pair_settings": [{**pair, "responsible": "x" * 81}]},
            "zones": {"mode": "zones", "model_pairs": [[a, b]]},
            "openings": {"mode": "openings", "model_pairs": [[a, b]]},
        }
        for case, overrides in cases.items():
            payload = {"pair_settings": [pair], **overrides}
            response = client.post(f"/api/v1/projects/{project}/clash-runs", json=payload)
            assert response.status_code == 422, (case, response.text)


def test_clash_matrix_migration_round_trip_preserves_existing_results(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'legacy.db'}")
    engine = get_engine(settings.db_url)
    config = alembic_config(engine)
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0031")
        add_revision_codes(conn)
    project = projects.create_project(engine, "Tower")
    model_id = projects.create_model(engine, project, "Model")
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
        command.upgrade(config, "0032")
        runs = Table("clash_runs", MetaData(), autoload_with=conn)
        assert conn.execute(select(runs.c.id, runs.c.pair_settings)).one() == (run_id, None)
        pair = {"a_model_id": model_id, "b_model_id": model_id, "tolerance_m": 0.01}
        conn.execute(runs.update().values(pair_settings=[pair]))
        assert conn.scalar(select(runs.c.pair_settings)) == [pair]
        command.downgrade(config, "0031")
        assert "pair_settings" not in {column["name"] for column in inspect(conn).get_columns("clash_runs")}
        assert conn.scalar(select(clash_runs.c.id)) == run_id
        assert conn.execute(select(clash_results.c.run_id, clash_results.c.depth_m)).one() == (run_id, 0.02)
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
