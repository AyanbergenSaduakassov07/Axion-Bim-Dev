"""P18 §5: clash runs over the latest revision of every model, results API and BCF export."""

import time
import uuid
from pathlib import Path

import ifcopenshell
import pytest
from alembic import command
from bcf.v3.bcfxml import BcfXml
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from axiom.api import create_app
from axiom.config import Settings
from axiom.repo import tables
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.report.bcf import NAMESPACE
from axiom.services import clash, projects, revisions
from axiom.services.jobs import KINDS
from tests.fixtures.clash_factory import build_corpus, load_labels

V1 = "/api/v1"


def _expected_pairs() -> set[tuple[str, str]]:
    return {label.pair for label in load_labels().values() if label.clash and label.unit == "m"}


def _write(model: ifcopenshell.file, path: Path) -> Path:
    model.write(str(path))
    return path


def _georeference(model: ifcopenshell.file, eastings: float = 1.0) -> ifcopenshell.file:
    context = model.by_type("IfcGeometricRepresentationContext")[0]
    crs = model.create_entity("IfcProjectedCRS", Name="EPSG:32642")
    model.create_entity(
        "IfcMapConversion",
        SourceCRS=context,
        TargetCRS=crs,
        Eastings=eastings,
        Northings=2.0,
        OrthogonalHeight=0.0,
    )
    return model


@pytest.fixture
def setup(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files = tmp_path / "files"
    structure, mep, _ = build_corpus()
    s_model = projects.ensure_model(engine, "Tower", "Structure")
    m_model = projects.ensure_model(engine, "Tower", "MEP")
    s_rev = revisions.ingest(
        engine, s_model, _write(structure, tmp_path / "s.ifc"), files_dir=files
    ).revision_id
    m_rev = revisions.ingest(engine, m_model, _write(mep, tmp_path / "m.ifc"), files_dir=files).revision_id
    project_id = clash.project_of_model(engine, s_model)
    return engine, files, project_id, (structure, mep), (s_rev, m_rev), m_model, tmp_path


def test_run_stores_every_cross_model_hard_clash(setup):
    engine, files, project_id, _, revs, *_ = setup
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert run["status"] == "done" and run["engine"] == "ifcopenshell-tree"
    assert (run["mode"], run["clearance_m"]) == ("hard", None)
    assert sorted(run["revision_ids"]) == sorted(revs)
    page = clash.results(engine, run["id"], offset=0, limit=100)
    found = {tuple(sorted((r["a_global_id"], r["b_global_id"]))) for r in page["items"]}
    assert found == _expected_pairs()
    assert page["total"] == len(found)
    for r in page["items"]:
        assert r["depth_m"] > 0.010
        assert r["distance_m"] is None
        assert {r["a_revision_id"], r["b_revision_id"]} == set(revs)
        assert r["a_ifc_class"].startswith("Ifc") and r["b_ifc_class"].startswith("Ifc")


def test_upgrade_keeps_existing_hard_run_and_result(setup) -> None:
    engine, _, project_id, _, revs, *_ = setup
    a, b = load_labels()["deep"].pair
    with engine.begin() as conn:
        config = alembic_config(engine)
        config.attributes["connection"] = conn
        command.downgrade(config, "0018")
        run_id = conn.execute(
            tables.clash_runs.insert().values(
                project_id=project_id,
                tolerance_m=0.01,
                status="done",
                revision_ids=list(revs),
                engine="ifcopenshell-tree",
                duration_s=0.1,
            )
        ).inserted_primary_key[0]
        conn.execute(
            tables.clash_results.insert().values(
                run_id=run_id,
                a_revision_id=revs[0],
                a_global_id=a,
                a_ifc_class="IfcBeam",
                b_revision_id=revs[1],
                b_global_id=b,
                b_ifc_class="IfcPipeSegment",
                depth_m=0.05,
                x=0.0,
                y=0.3,
                z=0.025,
            )
        )
    migrate(engine)
    run = clash.get_run(engine, run_id)
    assert (run["mode"], run["clearance_m"], run["revision_ids"]) == ("hard", None, list(revs))
    (item,) = clash.results(engine, run_id, offset=0, limit=10)["items"]
    assert (item["depth_m"], item["distance_m"]) == (0.05, None)
    with pytest.raises(IntegrityError, match="ck_clash_runs_mode"), engine.begin() as conn:
        conn.execute(
            text("UPDATE clash_runs SET mode = :mode WHERE id = :id"), {"mode": "aabb", "id": run_id}
        )


def test_clearance_run_stores_distances_and_exports_distinct_bcf_topics(setup) -> None:
    engine, files, project_id, _, revs, *_, tmp_path = setup
    run_id = clash.run(engine, project_id, files, mode="clearance", clearance_m=0.050)
    run = clash.get_run(engine, run_id)
    assert (run["status"], run["engine"]) == ("done", "ifcopenshell-tree-clearance")
    assert (run["mode"], run["clearance_m"]) == ("clearance", 0.050)
    assert set(run["revision_ids"]) == set(revs)
    page = clash.results(engine, run_id, offset=0, limit=100)
    distances = {label.pair: label.distance_m for label in load_labels().values() if label.distance_m < 0.050}
    actual = {tuple(sorted((item["a_global_id"], item["b_global_id"]))): item for item in page["items"]}
    assert page["total"] == len(distances)
    assert set(actual) == set(distances)
    path = tmp_path / "clearance.bcf"
    path.write_bytes(clash.bcf(engine, run_id))
    bcf = BcfXml.load(path)
    assert len(bcf.topics) == len(distances)
    for pair, item in actual.items():
        assert item["depth_m"] == 0
        assert item["distance_m"] == pytest.approx(distances[pair], abs=0.0005)
        assert {item["a_revision_id"], item["b_revision_id"]} == set(revs)
        key = f"{item['a_global_id']}:{item['b_global_id']}"
        guid = str(uuid.uuid5(NAMESPACE, f"clearance:{key}"))
        handler = bcf.topics[guid]
        assert str(uuid.uuid5(NAMESPACE, f"clash:{key}")) not in bcf.topics
        assert handler.topic.title == f"Clearance: {item['a_ifc_class']} × {item['b_ifc_class']}"
        assert f"gap {distances[pair] * 1000:.0f} mm" in handler.topic.description
        (viewpoint,) = handler.viewpoints.values()
        assert sorted(viewpoint.get_selected_guids()) == list(pair)


def test_tolerance_above_every_depth_finds_nothing(setup):
    engine, files, project_id, *_ = setup
    run_id = clash.run(engine, project_id, files, tolerance_m=0.5)
    assert clash.get_run(engine, run_id)["status"] == "done"
    assert clash.results(engine, run_id, offset=0, limit=10)["total"] == 0


def test_tolerance_outside_range_is_rejected(setup):
    engine, files, project_id, *_ = setup
    with pytest.raises(ValueError, match="tolerance"):
        clash.run(engine, project_id, files, tolerance_m=0.6)


@pytest.mark.parametrize("options", [{}, {"mode": "clearance", "clearance_m": 0.05}])
def test_single_model_is_not_evaluated(tmp_path, options):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    structure, *_ = build_corpus()
    model = projects.ensure_model(engine, "Solo", "Structure")
    revisions.ingest(engine, model, _write(structure, tmp_path / "s.ifc"), files_dir=tmp_path / "files")
    run_id = clash.run(engine, clash.project_of_model(engine, model), tmp_path / "files", **options)
    run = clash.get_run(engine, run_id)
    assert run["status"] == "not_evaluated" and "two models" in run["reason"]
    assert run["mode"] == options.get("mode", "hard")


@pytest.mark.parametrize("options", [{}, {"mode": "clearance", "clearance_m": 0.05}])
def test_georeferencing_mismatch_is_not_evaluated(setup, options):
    engine, files, project_id, (structure, mep), _, m_model, tmp_path = setup
    s_model = projects.ensure_model(engine, "Tower", "Structure")
    revisions.ingest(
        engine, s_model, _write(_georeference(structure, 5.0), tmp_path / "s2.ifc"), files_dir=files
    )
    revisions.ingest(engine, m_model, _write(_georeference(mep), tmp_path / "m2.ifc"), files_dir=files)
    run = clash.get_run(engine, clash.run(engine, project_id, files, **options))
    assert run["status"] == "not_evaluated" and "georeferencing" in run["reason"]
    assert clash.results(engine, run["id"], offset=0, limit=10)["total"] == 0


def test_bcf_reimports_with_one_topic_per_clash(setup):
    engine, files, project_id, *_ = setup
    run_id = clash.run(engine, project_id, files)
    items = clash.results(engine, run_id, offset=0, limit=100)["items"]
    path = setup[-1] / "clash.bcf"
    path.write_bytes(clash.bcf(engine, run_id))
    bcf = BcfXml.load(path)  # keep the handle: topics read the zip lazily
    topics = bcf.topics
    expected = {str(uuid.uuid5(NAMESPACE, f"clash:{r['a_global_id']}:{r['b_global_id']}")): r for r in items}
    assert set(topics) == set(expected)
    for guid, handler in topics.items():
        r = expected[guid]
        assert handler.topic.title == f"{r['a_ifc_class']} × {r['b_ifc_class']}"
        assert f"{r['depth_m'] * 1000:.0f} mm" in handler.topic.description
        (vp,) = handler.viewpoints.values()
        assert sorted(vp.get_selected_guids()) == sorted((r["a_global_id"], r["b_global_id"]))
        assert vp.visualization_info.perspective_camera is not None


def _wait(c: TestClient, job_id: int) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = c.get(f"{V1}/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish")


def test_api_runs_lists_pages_and_exports(setup):
    _, _, _, _, _, _, tmp_path = setup
    settings = Settings(data_dir=tmp_path / "api", db_url=f"sqlite:///{tmp_path / 'api.db'}")
    with TestClient(create_app(settings, kinds=KINDS, poll_s=0.05)) as c:
        structure, mep, _ = build_corpus()
        project = c.post(f"{V1}/projects", json={"name": "Tower"}).json()["id"]
        for name, model in (("Structure", structure), ("MEP", mep)):
            model_id = c.post(f"{V1}/projects/{project}/models", json={"name": name}).json()["id"]
            body = _write(model, tmp_path / f"{name}.ifc").read_bytes()
            r = c.post(f"{V1}/models/{model_id}/revisions", files={"file": (f"{name}.ifc", body)})
            assert _wait(c, r.json()["job_id"])["status"] == "done"

        assert c.post(f"{V1}/projects/{project}/clash-runs", json={"tolerance_m": 0.7}).status_code == 422
        accepted = c.post(
            f"{V1}/projects/{project}/clash-runs", json={"tolerance_m": 0.01, "clearance_m": 0.7}
        )
        assert accepted.status_code == 202
        job = _wait(c, accepted.json()["job_id"])
        assert job["status"] == "done", job
        run_id = job["result"]["clash_run_id"]

        runs = c.get(f"{V1}/projects/{project}/clash-runs").json()
        assert [r["id"] for r in runs] == [run_id] and runs[0]["result_count"] == 2
        assert (runs[0]["mode"], runs[0]["clearance_m"]) == ("hard", None)
        assert c.get(f"{V1}/clash-runs/{run_id}").json()["status"] == "done"
        page = c.get(f"{V1}/clash-runs/{run_id}/results", params={"limit": 1}).json()
        assert (page["total"], page["limit"], len(page["items"])) == (2, 1, 1)
        assert page["items"][0]["a_model"] in {"Structure", "MEP"}
        assert page["items"][0]["distance_m"] is None
        bcf = c.get(f"{V1}/clash-runs/{run_id}/bcf")
        assert bcf.status_code == 200 and bcf.content[:2] == b"PK"
        assert c.get(f"{V1}/clash-runs/999").status_code == 404

        accepted = c.post(
            f"{V1}/projects/{project}/clash-runs", json={"mode": "clearance", "clearance_m": 0.05}
        )
        assert accepted.status_code == 202
        job = _wait(c, accepted.json()["job_id"])
        assert job["status"] == "done", job
        run_id = job["result"]["clash_run_id"]
        run = c.get(f"{V1}/clash-runs/{run_id}").json()
        assert (run["status"], run["mode"], run["clearance_m"]) == ("done", "clearance", 0.05)
        page = c.get(f"{V1}/clash-runs/{run_id}/results").json()
        assert sorted(r["distance_m"] for r in page["items"]) == pytest.approx([0, 0, 0, 0, 0.001, 0.030])


def test_api_rejects_missing_or_invalid_clearance(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'api.db'}")
    with TestClient(create_app(settings, run_jobs=False)) as c:
        project = c.post(f"{V1}/projects", json={"name": "Tower"}).json()["id"]
        url = f"{V1}/projects/{project}/clash-runs"
        for extra in (
            {},
            {"clearance_m": None},
            {"clearance_m": 0},
            {"clearance_m": -0.01},
            {"clearance_m": 0.501},
            {"clearance_m": "NaN"},
        ):
            assert c.post(url, json={"mode": "clearance", **extra}).status_code == 422
        assert c.post(url, json={"mode": "aabb"}).status_code == 422
        assert c.post(url, json={"mode": "hard", "clearance_m": "unused"}).status_code == 202


def test_one_georeferenced_model_next_to_unreferenced_ones_still_clashes(setup):
    """Real exports (Schependomlaan) carry a lone default site location; it must not block the project."""
    engine, files, project_id, (_, mep), _, m_model, tmp_path = setup
    revisions.ingest(engine, m_model, _write(_georeference(mep), tmp_path / "m2.ifc"), files_dir=files)
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert run["status"] == "done"
