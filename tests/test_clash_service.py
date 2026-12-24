"""P18 §5: clash runs over the latest revision of every model, results API and BCF export."""

import time
import uuid
from pathlib import Path

import ifcopenshell
import pytest
from alembic import command
from bcf.v3.bcfxml import BcfXml
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs.runner import GENERIC_ERROR, Runner
from axiom.repo import tables
from axiom.repo.clash import insert_run
from axiom.repo.db import alembic_config, get_engine, migrate
from axiom.report.bcf import NAMESPACE
from axiom.services import auth, clash, projects, revisions
from axiom.services.jobs import KINDS
from tests.fixtures.clash_corpus import build_cases
from tests.fixtures.clash_factory import add_curve_body, build_corpus, load_labels
from tests.fixtures.factory import stable_guid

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


def test_run_stores_duplicate_reason_for_repeated_global_id(setup) -> None:
    engine, files, project_id, _, _, mep_id, tmp_path = setup
    structure_id = projects.ensure_model(engine, "Tower", "Structure")
    case = next(case for case in build_cases() if case.name == "hard-duplicate")
    case.a.by_type("IfcBuildingElement")[0].Name = "Structure wall"
    case.b.by_type("IfcBuildingElement")[0].Name = "Services wall"
    for model_id, model in ((structure_id, case.a), (mep_id, case.b)):
        revisions.ingest(engine, model_id, _write(model, tmp_path / f"copy-{model_id}.ifc"), files_dir=files)

    run_id = clash.run(engine, project_id, files)
    (result,) = clash.results(engine, run_id, offset=0, limit=100)["items"]
    assert result["a_global_id"] == result["b_global_id"]
    assert (result["kind"], result["reason"], result["depth_m"]) == ("hard", "coincident duplicate", 1.0)
    with _triage_client(setup) as client:
        page = client.get(f"{V1}/clash-runs/{run_id}/results").json()
    (row,) = page["items"]
    assert (row["a_element_name"], row["b_element_name"]) == ("Structure wall", "Services wall")


def test_run_records_unexpected_pair_resolution_failure(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    engine, files, project_id, *_ = setup

    def fail_resolution(*_args: object) -> None:
        raise RuntimeError("pair resolution failed")

    monkeypatch.setattr(clash, "_resolve_pairs", fail_resolution)
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert (run["status"], run["reason"], run["result_count"]) == ("error", GENERIC_ERROR, 0)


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
            r = c.post(
                f"{V1}/models/{model_id}/revisions",
                files={"file": (f"{name}.ifc", body)},
                data={"stage": "unknown"},
            )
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
            {"clearance_m": 2.001},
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


def _site(
    model: ifcopenshell.file, lat: tuple[int, int, int], lon: tuple[int, int, int]
) -> ifcopenshell.file:
    model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), RefLatitude=lat, RefLongitude=lon)
    return model


def test_sites_far_apart_still_clash_but_the_run_says_so(setup):
    """IfcSite lat/long does not move geometry, so it cannot block; 970 km apart still warns loudly."""
    engine, files, project_id, (structure, mep), _, m_model, tmp_path = setup
    s_model = projects.ensure_model(engine, "Tower", "Structure")
    astana, almaty = ((51, 10, 0), (71, 26, 0)), ((43, 14, 0), (76, 53, 0))
    revisions.ingest(engine, s_model, _write(_site(structure, *astana), tmp_path / "s3.ifc"), files_dir=files)
    revisions.ingest(engine, m_model, _write(_site(mep, *almaty), tmp_path / "m3.ifc"), files_dir=files)
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert run["status"] == "done" and run["result_count"] > 0
    code, km = run["reason"].split(": ")
    assert code == "site_far_apart" and 900 < float(km) < 1000


def test_sites_under_a_kilometre_apart_raise_no_warning(setup):
    engine, files, project_id, (structure, mep), _, m_model, tmp_path = setup
    s_model = projects.ensure_model(engine, "Tower", "Structure")
    near = ((51, 10, 0), (71, 26, 0)), ((51, 10, 20), (71, 26, 0))  # 20" of latitude ≈ 0.6 km
    revisions.ingest(
        engine, s_model, _write(_site(structure, *near[0]), tmp_path / "s4.ifc"), files_dir=files
    )
    revisions.ingest(engine, m_model, _write(_site(mep, *near[1]), tmp_path / "m4.ifc"), files_dir=files)
    run = clash.get_run(engine, clash.run(engine, project_id, files))
    assert run["status"] == "done" and run["reason"] is None


def _triage_client(setup, *, auth_on: bool = False, run_jobs: bool = False) -> TestClient:
    engine, *_, tmp_path = setup
    settings = Settings(data_dir=tmp_path, db_url=str(engine.url), auth=auth_on)
    return TestClient(create_app(settings, kinds=KINDS, run_jobs=run_jobs, poll_s=0.05))


def _revise_mep(setup, model) -> int:
    engine, files, _, _, _, model_id, tmp_path = setup
    return revisions.ingest(
        engine, model_id, _write(model, tmp_path / "mep-triage.ifc"), files_dir=files
    ).revision_id


def test_pair_selection_reaches_job_and_checks_only_the_requested_models(setup) -> None:
    engine, files, project, _, revs, mep, tmp_path = setup
    _, _, mep_mm = build_corpus()
    third = projects.ensure_model(engine, "Tower", "MEP mm")
    revisions.ingest(engine, third, _write(mep_mm, tmp_path / "mm.ifc"), files_dir=files)
    structure = projects.ensure_model(engine, "Tower", "Structure")
    with _triage_client(setup, run_jobs=True) as client:
        accepted = client.post(
            f"{V1}/projects/{project}/clash-runs", json={"model_pairs": [[mep, structure]]}
        )
        assert accepted.status_code == 202
        job = _wait(client, accepted.json()["job_id"])
        assert job["status"] == "done", job
        run = client.get(f"{V1}/clash-runs/{job['result']['clash_run_id']}").json()
        assert run["model_pairs"] == [[structure, mep]]
        assert set(run["revision_ids"]) == set(revs)
        assert run["result_count"] == 2


@pytest.mark.parametrize("a_class,b_class", [("IfcPipeSegment", "IfcBeam"), ("IfcBeam", "*")])
def test_ignore_rules_match_either_orientation_and_wildcards(setup, a_class, b_class) -> None:
    engine, files, project, *_ = setup
    rules = [{"a_class": a_class, "b_class": b_class}]
    run = clash.get_run(engine, clash.run(engine, project, files, ignore_rules=rules))
    assert (run["ignore_rules"], run["ignored_count"], run["result_count"]) == (rules, 1, 1)


def test_pair_selection_does_not_check_unselected_georeferencing(setup) -> None:
    engine, files, project, (structure, _), _, mep, tmp_path = setup
    structure_id = projects.ensure_model(engine, "Tower", "Structure")
    other_id = projects.ensure_model(engine, "Tower", "Other")
    revisions.ingest(
        engine, structure_id, _write(_georeference(structure), tmp_path / "s-georef.ifc"), files_dir=files
    )
    revisions.ingest(
        engine, other_id, _write(_georeference(build_corpus()[0], 2), tmp_path / "other.ifc"), files_dir=files
    )
    selected = clash.run(engine, project, files, model_pairs=[(structure_id, mep)])
    assert clash.get_run(engine, selected)["status"] == "done"
    assert clash.get_run(engine, clash.run(engine, project, files))["status"] == "not_evaluated"


@pytest.mark.parametrize("mode", ["hard", "clearance"])
def test_clash_key_uses_model_side_when_global_ids_exist_in_both_models(setup, mode) -> None:
    engine, files, project, (structure, mep), _, mep_id, tmp_path = setup
    structure_id = projects.ensure_model(engine, "Tower", "Structure")
    beam = structure.by_guid(stable_guid("clash-structure-deep"))
    pipe = mep.by_guid(stable_guid("clash-mep-deep"))
    a_gid, b_gid = pipe.GlobalId, beam.GlobalId
    structure.by_guid(stable_guid("clash-structure-far")).GlobalId = b_gid
    mep.by_guid(stable_guid("clash-mep-far")).GlobalId = a_gid
    beam.GlobalId, pipe.GlobalId = a_gid, b_gid
    revisions.ingest(engine, structure_id, _write(structure, tmp_path / "s-ids.ifc"), files_dir=files)
    _revise_mep(setup, mep)
    run_id = clash.run(engine, project, files, mode=mode, clearance_m=0.05)
    items = clash.results(engine, run_id, offset=0, limit=100)["items"]
    assert any(
        (r.get("clash_key"), r["a_ifc_class"], r["b_ifc_class"])
        == (f"{structure_id}:{a_gid}|{mep_id}:{b_gid}", "IfcBeam", "IfcPipeSegment")
        for r in items
    )


def _copy_deep_pipe(model, ifc_class: str):
    pipe = model.by_guid(stable_guid("clash-mep-deep"))
    return model.create_entity(
        ifc_class,
        stable_guid(f"clash-extra-{ifc_class}"),
        ObjectPlacement=pipe.ObjectPlacement,
        Representation=pipe.Representation,
    )


def test_empty_ignore_rules_disable_defaults(setup) -> None:
    engine, files, project, (_, mep), *_ = setup
    for ifc_class in ("IfcCovering", "IfcFurnishingElement"):
        _copy_deep_pipe(mep, ifc_class)
    _revise_mep(setup, mep)
    default = clash.get_run(engine, clash.run(engine, project, files))
    assert default["ignore_rules"] == [
        {"a_class": "IfcCovering", "b_class": "*"},
        {"a_class": "IfcFurnishingElement", "b_class": "*"},
    ]
    assert (default["ignored_count"], default["result_count"]) == (2, 2)
    explicit = clash.get_run(engine, clash.run(engine, project, files, ignore_rules=[]))
    assert (explicit["ignore_rules"], explicit["ignored_count"], explicit["result_count"]) == ([], 0, 4)


def test_skipped_curve_only_body_is_stored_with_revision_and_reason(setup) -> None:
    engine, files, project, (_, mep), *_ = setup
    gid = add_curve_body(mep)
    revision = _revise_mep(setup, mep)
    with _triage_client(setup) as client:
        run_id = clash.run(engine, project, files)
        run = client.get(f"{V1}/clash-runs/{run_id}").json()
        assert (run["status"], run["result_count"], run["skipped_count"]) == ("done", 2, 1)
        (skipped,) = run["skipped"]
        assert skipped == {
            "revision_id": revision,
            "global_id": gid,
            "ifc_class": "IfcBuildingElementProxy",
            "reason": skipped["reason"],
        }
        assert 0 < len(skipped["reason"]) <= 200


def test_clash_key_and_approval_survive_a_model_revision_and_approve_can_clear(setup) -> None:
    engine, files, project, (_, mep), revs, mep_id, _ = setup
    structure_id = projects.ensure_model(engine, "Tower", "Structure")
    first = clash.run(engine, project, files)
    key = f"{structure_id}:{stable_guid('clash-structure-deep')}|{mep_id}:{stable_guid('clash-mep-deep')}"
    with _triage_client(setup) as client:
        first_page = client.get(f"{V1}/clash-runs/{first}/results").json()
        assert key in {r["clash_key"] for r in first_page["items"]}
        assert {r["status"] for r in first_page["items"]} == {"new"}
        mep.by_type("IfcProject")[0].Name = "Revised MEP"
        new_revision = _revise_mep(setup, mep)
        assert new_revision != revs[1]
        second = clash.run(engine, project, files)
        active = client.get(f"{V1}/clash-runs/{second}/results", params={"status": "active"}).json()
        assert (active["total"], {r["status"] for r in active["items"]}) == (2, {"active"})
        assert key in {r["clash_key"] for r in active["items"]}
        url = f"{V1}/projects/{project}/clash-status"
        assert client.put(url, json={"clash_key": key, "status": "approved"}).is_success
        third = clash.run(engine, project, files)
        results_url = f"{V1}/clash-runs/{third}/results"
        approved = client.get(results_url, params={"status": "approved"}).json()
        assert (approved["total"], approved["items"][0]["clash_key"], approved["items"][0]["status"]) == (
            1,
            key,
            "approved",
        )
        assert client.put(url, json={"clash_key": key, "status": None}).is_success
        assert client.get(results_url, params={"status": "approved"}).json()["total"] == 0


def test_compare_counts_unique_new_active_and_resolved_keys(setup) -> None:
    engine, files, project, (_, mep), *_ = setup
    first = clash.run(engine, project, files)
    old_gid = stable_guid("clash-mep-deep")
    mep.by_guid(old_gid).GlobalId = stable_guid("clash-relocated-pipe")
    _revise_mep(setup, mep)
    clash.run(engine, project, files, mode="clearance", clearance_m=0.05)
    second = clash.run(engine, project, files)
    with _triage_client(setup) as client:
        url = f"{V1}/clash-runs/{second}/compare"
        result = client.get(url).json()
        assert result == client.get(url, params={"against": first}).json()
        assert (result["run_id"], result["against_run_id"]) == (second, first)
        assert (result["new"], result["active"], result["resolved"]) == (1, 1, 1)
        (resolved,) = result["resolved_items"]
        assert resolved["b_global_id"] == old_gid
        assert resolved["b_ifc_class"] == "IfcPipeSegment"
        assert old_gid in resolved["clash_key"]
        initial = client.get(f"{V1}/clash-runs/{first}/compare").json()
        assert (initial["against_run_id"], initial["new"], initial["active"], initial["resolved"]) == (
            None,
            2,
            0,
            0,
        )


@pytest.mark.parametrize(
    "by,key",
    [
        ("element", stable_guid("clash-structure-deep")),
        ("storey", "Level 2"),
        ("class_pair", "IfcBeam|IfcPipeSegment"),
    ],
)
def test_groups_partition_results_and_support_drilldown(setup, by, key) -> None:
    engine, files, project, (_, mep), *_ = setup
    extra = _copy_deep_pipe(mep, "IfcPipeSegment")
    pipe = mep.by_guid(stable_guid("clash-mep-deep"))
    storey = mep.create_entity("IfcBuildingStorey", ifcopenshell.guid.new(), Name="Level 2")
    room = mep.create_entity("IfcSpace", ifcopenshell.guid.new(), Name="Room")
    mep.create_entity(
        "IfcRelAggregates", ifcopenshell.guid.new(), RelatingObject=storey, RelatedObjects=[room]
    )
    mep.create_entity(
        "IfcRelContainedInSpatialStructure",
        ifcopenshell.guid.new(),
        RelatedElements=[pipe, extra],
        RelatingStructure=room,
    )
    _revise_mep(setup, mep)
    run_id = clash.run(engine, project, files)
    url = f"{V1}/clash-runs/{run_id}"
    with _triage_client(setup) as client:
        page = client.get(f"{url}/groups", params={"by": by}).json()
        assert (page["by"], page["total_groups"]) == (by, 2)
        assert page["items"][0]["key"] == key
        assert [g["count"] for g in page["items"]] == [2, 1]
        assert page["items"][0]["max_depth_m"] == pytest.approx(0.05, abs=0.001)
        assert page["items"][0]["statuses"] == {"new": 2, "active": 0, "approved": 0}
        assert (
            client.get(f"{url}/groups", params={"by": by, "limit": 1, "offset": 1}).json()["items"]
            == (page["items"][1:])
        )
        drilldown = client.get(f"{url}/results", params={"group_by": by, "group": key}).json()
        assert (drilldown["total"], {r["b_storey"] for r in drilldown["items"]}) == (2, {"Level 2"})
        assert sum(g["count"] for g in page["items"]) == client.get(f"{url}/results").json()["total"]


@pytest.fixture
def grouped_runs(setup) -> tuple[int, int]:
    engine, _, project, _, revs, *_ = setup
    beam, pipe, wall = "IfcBeam", "IfcPipeSegment", "IfcWall"
    samples = [
        ("A", "B", beam, pipe, None, "Level 2", 0.1),
        ("B", "C", pipe, beam, "Level 1", "Level 2", 0.2),
        ("C", "A", wall, beam, "", "Level 2", 0.3),
        ("B", "B", wall, wall, None, "", 0.4),
        ("A", "D", beam, wall, "", None, 0.5),
        ("E", "F", pipe, wall, None, "Level 1", 0.6),
    ]
    rows = [
        dict(
            a_revision_id=revs[0],
            b_revision_id=revs[1],
            a_global_id=a,
            b_global_id=b,
            a_ifc_class=ac,
            b_ifc_class=bc,
            a_storey=ast,
            b_storey=bst,
            clash_key=f"1:{a}|2:{b}",
            depth_m=depth,
            x=0.0,
            y=0.0,
            z=0.0,
        )
        for a, b, ac, bc, ast, bst, depth in samples
    ]
    run = dict(
        project_id=project,
        tolerance_m=0.01,
        status="done",
        revision_ids=list(revs),
        engine="test",
        duration_s=0.0,
    )
    with engine.begin() as conn:
        insert_run(conn, run, [rows[i] for i in (1, 2, 4)])
        run_id = insert_run(conn, run, rows)
        empty_id = insert_run(conn, run, [])
    clash.set_status(engine, project, rows[2]["clash_key"], "approved", None)
    return run_id, empty_id


def test_groups_keep_exact_counts_order_and_pagination(setup, grouped_runs: tuple[int, int]) -> None:
    engine = setup[0]
    run_id, empty_id = grouped_runs
    expected = {
        "element": [("A", 0.5, 1, 1, 1), ("B", 0.4, 1, 1, 0), ("E", 0.6, 1, 0, 0)],
        "storey": [("(no storey)", 0.5, 1, 1, 0), ("Level 1", 0.6, 1, 1, 0), ("Level 2", 0.3, 1, 0, 1)],
        "class_pair": [
            ("IfcBeam|IfcPipeSegment", 0.2, 1, 1, 0),
            ("IfcBeam|IfcWall", 0.5, 0, 1, 1),
            ("IfcPipeSegment|IfcWall", 0.6, 1, 0, 0),
            ("IfcWall|IfcWall", 0.4, 1, 0, 0),
        ],
    }
    for by, groups in expected.items():
        items = [
            {
                "key": key,
                "label": key,
                "count": new + active + approved,
                "max_depth_m": depth,
                "statuses": {"new": new, "active": active, "approved": approved},
            }
            for key, depth, new, active, approved in groups
        ]
        for offset, limit in ((0, 10), (1, 1), (len(items) - 1, 2), (len(items), 1), (99, 1)):
            assert clash.groups(engine, run_id, by, offset=offset, limit=limit) == {
                "by": by,
                "total_groups": len(items),
                "items": items[offset : offset + limit],
            }
        assert clash.groups(engine, empty_id, by, offset=0, limit=1) == {
            "by": by,
            "total_groups": 0,
            "items": [],
        }


@pytest.mark.parametrize("invalid", ["other_project", "no_revision", "wrong_length"])
def test_model_pairs_reject_invalid_models_before_enqueue(setup, invalid) -> None:
    engine, _, project, _, _, mep, _ = setup
    other = projects.ensure_model(engine, "Other", "Model")
    empty = projects.ensure_model(engine, "Tower", "Empty")
    pair = {
        "other_project": [mep, other],
        "no_revision": [mep, empty],
        "wrong_length": [mep],
    }[invalid]
    with _triage_client(setup) as client:
        assert (
            client.post(f"{V1}/projects/{project}/clash-runs", json={"model_pairs": [pair]}).status_code
            == 422
        )


def test_compare_rejects_a_run_in_another_project(setup) -> None:
    engine, files, project, *_ = setup
    other_project = projects.create_project(engine, "Other")
    other_run = clash.run(engine, other_project, files)
    run_id = clash.run(engine, project, files)
    with _triage_client(setup) as client:
        assert (
            client.get(f"{V1}/clash-runs/{run_id}/compare", params={"against": other_run}).status_code == 422
        )


def test_triage_routes_require_project_read_and_write_access(setup) -> None:
    engine, files, project, *_ = setup
    run_id = clash.run(engine, project, files)
    reader = auth.create_user(engine, "Viewer")
    outsider = auth.create_user(engine, "Outsider")
    auth.set_member(engine, project, reader, "viewer")
    read_headers = {"Authorization": f"Bearer {auth.issue_token(engine, reader, max_days=90)}"}
    no_membership = {"Authorization": f"Bearer {auth.issue_token(engine, outsider, max_days=90)}"}
    url = f"{V1}/projects/{project}/clash-status"
    key = "1:abc|2:def"
    with _triage_client(setup, auth_on=True) as client:
        for route in ("groups?by=element", "compare"):
            read_url = f"{V1}/clash-runs/{run_id}/{route}"
            assert client.get(read_url).status_code == 401
            assert client.get(read_url, headers=no_membership).status_code == 404
            assert client.get(read_url, headers=read_headers).status_code == 200
        body = {"clash_key": key, "status": "approved"}
        assert client.put(url, json=body).status_code == 401
        assert client.put(url, json=body, headers=no_membership).status_code == 404
        assert client.put(url, json=body, headers=read_headers).status_code == 403
        auth.set_member(engine, project, reader, "editor")
        assert client.put(url, json=body, headers=read_headers).is_success
    with engine.connect() as conn:
        status = conn.execute(select(tables.clash_statuses)).one()
        assert (status.clash_key, status.status, status.updated_by) == (key, "approved", reader)


def test_triage_routes_keep_auth_off_missing_resources_as_404(setup) -> None:
    engine, files, project, *_ = setup
    run_id = clash.run(engine, project, files)
    with _triage_client(setup) as client:
        for route in ("groups?by=element", "compare"):
            assert client.get(f"{V1}/clash-runs/{run_id}/{route}").status_code == 200
            assert client.get(f"{V1}/clash-runs/999/{route}").status_code == 404
        body = {"clash_key": "1:abc|2:def", "status": None}
        assert client.put(f"{V1}/projects/999/clash-status", json=body).status_code == 404
        assert client.put(f"{V1}/projects/{project}/clash-status", json=body).is_success


def test_triage_migration_round_trips_existing_clashes(setup) -> None:
    engine, files, project, _, revs, mep, _ = setup
    run_id = clash.run(engine, project, files)
    structure = projects.ensure_model(engine, "Tower", "Structure")
    with engine.begin() as conn:
        assert "clash_statuses" in inspect(conn).get_table_names()
        config = alembic_config(engine)
        config.attributes["connection"] = conn
        command.downgrade(config, "0021")
        assert "clash_statuses" not in inspect(conn).get_table_names()
        assert "clash_key" not in {c["name"] for c in inspect(conn).get_columns("clash_results")}
        assert "model_pairs" not in {c["name"] for c in inspect(conn).get_columns("clash_runs")}
    migrate(engine)
    run = clash.get_run(engine, run_id)
    assert (run["revision_ids"], run["model_pairs"], run["ignore_rules"]) == (
        list(revs),
        [[structure, mep]],
        [],
    )
    assert (run["ignored_count"], run["skipped_count"], run["skipped"]) == (0, 0, [])
    page = clash.results(engine, run_id, offset=0, limit=10)
    assert page["total"] == 2
    assert any(
        r["clash_key"]
        == f"{structure}:{stable_guid('clash-structure-deep')}|{mep}:{stable_guid('clash-mep-deep')}"
        for r in page["items"]
    )
    assert all(r["a_storey"] is None and r["b_storey"] is None for r in page["items"])


def test_empty_model_pairs_is_rejected_not_stored_as_an_empty_run(setup) -> None:
    project = setup[2]
    with _triage_client(setup) as client:
        assert client.post(f"{V1}/projects/{project}/clash-runs", json={"model_pairs": []}).status_code == 422


def test_queued_clash_stores_not_evaluated_when_selected_model_loses_revision(setup) -> None:
    engine, _, project, _, (_, mep_revision), mep, tmp_path = setup
    structure = projects.ensure_model(engine, "Tower", "Structure")
    url = f"{V1}/projects/{project}/clash-runs"
    body = {"model_pairs": [[structure, mep]]}

    with _triage_client(setup) as client:
        accepted = client.post(url, json=body)
        assert accepted.status_code == 202
        with engine.begin() as conn:
            conn.execute(tables.revisions.delete().where(tables.revisions.c.id == mep_revision))
        assert client.post(url, json=body).status_code == 422

        assert Runner(engine, Settings(data_dir=tmp_path, db_url=str(engine.url))).run_once()

        job_id = accepted.json()["job_id"]
        job = client.get(f"{V1}/jobs/{job_id}").json()
        assert job["status"] == "done", job
        run_id = job["result"]["clash_run_id"]
        run = client.get(f"{V1}/clash-runs/{run_id}").json()
        assert run["status"] == "not_evaluated"
        assert run["reason"] == "each pair must name two distinct project models with revisions"
        assert (run["revision_ids"], run["model_pairs"], run["result_count"]) == ([], [], 0)
