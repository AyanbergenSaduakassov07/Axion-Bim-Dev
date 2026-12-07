"""P23 T10: clashes inside one model, wide clearance, clashes as issues."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.nest
import ifcopenshell.api.pset
import ifcopenshell.api.root
import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.clash import MAX_CLEARANCE_M, clash_clearance, clash_tree
from axiom.clash.insulation import clash_insulated
from axiom.config import Settings
from axiom.repo.db import get_engine, migrate
from axiom.services import clash, issues, projects, revisions
from tests.fixtures.clash_factory import _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid

V1 = "/api/v1"
DUCT, BEAM_A, BEAM_B = (stable_guid(f"depth-{n}") for n in ("duct", "beam-a", "beam-b"))


def _box(model, body, spec: tuple[str, str], size: float, *, origin, depth: float):
    ifc_class, name = spec
    _extrude(model, body, ifc_class, name, _rectangle(model, size, size), origin=origin, depth=depth)
    element = model.by_type(ifc_class)[-1]
    element.GlobalId = stable_guid(f"depth-{name}")
    return element


def _one_model() -> ifcopenshell.file:
    """Beam A is pierced by a duct from above (0.1 m) and overlapped by beam B at its side (0.1 m)."""
    model, body = _model()
    _box(model, body, ("IfcBeam", "beam-a"), 1.0, origin=(0, 0, 0), depth=1.0)
    _box(model, body, ("IfcBeam", "beam-b"), 0.8, origin=(0.8, 0, 0.2), depth=0.6)
    _box(model, body, ("IfcDuctSegment", "duct"), 0.2, origin=(-0.3, 0, 0.9), depth=1.0)
    return model


def _pairs(hits) -> set[frozenset[str]]:
    return {frozenset((h.a, h.b)) for h in hits}


def test_one_model_without_selection_reports_every_pair_once() -> None:
    model = _one_model()
    assert _pairs(clash_tree(model, model, 0.01)) == {
        frozenset((BEAM_A, BEAM_B)),
        frozenset((BEAM_A, DUCT)),
    }


def test_class_selection_inside_one_model_keeps_only_duct_against_beam() -> None:
    model = _one_model()
    hits = clash_tree(model, model, 0.01, a_classes=("IfcDuctSegment",), b_classes=("IfcBeam",))
    assert _pairs(hits) == {frozenset((BEAM_A, DUCT))}
    assert hits[0].depth_m == pytest.approx(0.1, abs=0.001)


def test_one_class_against_itself_never_pairs_an_element_with_itself() -> None:
    model = _one_model()
    hits = clash_tree(model, model, 0.01, a_classes=("IfcDuctSegment",), b_classes=("IfcDuctSegment",))
    assert hits == []
    beams = clash_tree(model, model, 0.01, a_classes=("IfcBeam",), b_classes=("IfcBeam",))
    assert _pairs(beams) == {frozenset((BEAM_A, BEAM_B))}


def _gap_model(gap: float) -> ifcopenshell.file:
    model, body = _model()
    _box(model, body, ("IfcBeam", "beam-a"), 1.0, origin=(0, 0, 0), depth=1.0)
    _box(model, body, ("IfcDuctSegment", "duct"), 0.2, origin=(0.5 + gap + 0.1, 0, 0), depth=1.0)
    return model


@pytest.mark.parametrize(
    ("gap", "clearance", "found"), [(1.4, 2.0, True), (1.4, 1.0, False), (2.1, 2.0, False)]
)
def test_clearance_reaches_two_metres(gap: float, clearance: float, found: bool) -> None:
    assert MAX_CLEARANCE_M == 2.0
    model = _gap_model(gap)
    hits = clash_clearance(model, model, clearance)
    assert bool(hits) is found
    if found:
        assert hits[0].distance_m == pytest.approx(gap, abs=0.001)


@pytest.fixture
def one_model_project(tmp_path: Path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    model = _one_model()
    parent = ifcopenshell.api.root.create_entity(model, ifc_class="IfcElementAssembly", name="assembly")
    ifcopenshell.api.aggregate.assign_object(
        model, products=[model.by_guid(BEAM_A), model.by_guid(BEAM_B)], relating_object=parent
    )
    path = tmp_path / "one.ifc"
    model.write(str(path))
    model_id = projects.ensure_model(engine, "Solo", "Everything")
    revisions.ingest(engine, model_id, path, files_dir=tmp_path / "files")
    return engine, tmp_path / "files", clash.project_of_model(engine, model_id), model_id


def _run(one_model_project, **options) -> int:
    engine, files, project, model_id = one_model_project
    return clash.run(engine, project, files, model_pairs=[(model_id, model_id)], **options)


def test_run_inside_one_model_stores_selection_and_skips_aggregate_siblings(one_model_project) -> None:
    engine = one_model_project[0]
    run = clash.get_run(engine, _run(one_model_project))
    assert run["status"] == "done"
    found = clash.results(engine, run["id"], offset=0, limit=10)["items"]
    # beam A and B share an aggregate, so only the duct pair remains
    assert {frozenset((r["a_global_id"], r["b_global_id"])) for r in found} == {frozenset((BEAM_A, DUCT))}
    selected = clash.get_run(
        engine, _run(one_model_project, a_classes=["IfcDuctSegment"], b_classes=["IfcBeam"])
    )
    assert (selected["a_classes"], selected["b_classes"]) == (["IfcDuctSegment"], ["IfcBeam"])
    assert selected["result_count"] == 1


def test_clash_becomes_an_issue_with_assignee_and_due_date(one_model_project) -> None:
    engine, _, project, model_id = one_model_project
    run_id = _run(one_model_project)
    (row,) = clash.results(engine, run_id, offset=0, limit=10)["items"]
    assert row["issue_state"] is None
    settings = Settings(data_dir=one_model_project[1].parent, db_url=str(engine.url))
    with TestClient(create_app(settings, run_jobs=False)) as client:
        url = f"{V1}/clash-runs/{run_id}/issues"
        assert client.post(url, json={"clash_keys": ["nope"]}).status_code == 404
        assert client.post(url, json={}).status_code == 422
        body = {
            "clash_keys": [row["clash_key"]],
            "assignee": "Aigerim",
            "due_date": "2026-12-15",
            "author": "lead",
        }
        assert client.post(url, json=body).json() == {"issues": 1}
        page = client.get(f"{V1}/clash-runs/{run_id}/results").json()["items"][0]
    assert (page["issue_state"], page["issue_assignee"], page["issue_due_date"]) == (
        "open",
        "Aigerim",
        "2026-12-15",
    )
    (issue,) = issues.list_issues(engine, model_id)
    assert (issue["identity_key"], issue["due_date"]) == (
        clash.issue_key(row["clash_key"]),
        date(2026, 12, 15),
    )
    # the state moves through the normal issues workflow, and the next run still shows it
    issues.update(engine, model_id, [issue["identity_key"]], {"state": "in_progress"})
    again = clash.results(engine, _run(one_model_project), offset=0, limit=10)["items"][0]
    assert again["issue_state"] == "in_progress"


def test_group_becomes_issues(one_model_project) -> None:
    engine, _, _, model_id = one_model_project
    run_id = _run(one_model_project)
    assert clash.to_issues(engine, run_id, group_by="class_pair", group="IfcBeam|IfcDuctSegment") == 1
    assert len(issues.list_issues(engine, model_id)) == 1


def _set_pset(model, element, name: str, **props: float) -> None:
    pset = ifcopenshell.api.pset.add_pset(model, product=element, name=name)
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties=props)


def _insulated(gap: float, thickness: float | None, *, nested: bool = False) -> ifcopenshell.file:
    model = _gap_model(gap)
    duct = model.by_type("IfcDuctSegment")[0]
    if thickness is not None and not nested:
        _set_pset(model, duct, "Pset_DuctSegmentTypeCommon", InsulationThickness=thickness)
    if thickness is not None and nested:
        covering = ifcopenshell.api.root.create_entity(
            model, ifc_class="IfcCovering", predefined_type="INSULATION"
        )
        ifcopenshell.api.nest.assign_object(model, related_objects=[covering], relating_object=duct)
        _set_pset(model, covering, "Pset_CoveringCommon", Thickness=thickness)
    return model


@pytest.mark.parametrize("nested", [False, True])
def test_recorded_insulation_turns_a_near_miss_into_a_clash(nested: bool) -> None:
    model = _insulated(0.03, 0.05, nested=nested)
    (hit,) = clash_insulated(model, model, 0.01)
    assert (hit.insulation, hit.inflated_by_m) == ("applied", pytest.approx(0.05))
    assert hit.depth_m == pytest.approx(0.02, abs=0.001)  # 0.05 insulation - 0.03 gap


def test_insulation_thinner_than_the_gap_is_no_clash() -> None:
    model = _insulated(0.03, 0.02)
    assert clash_insulated(model, model, 0.01) == []


def test_insulation_deepens_a_real_overlap_by_its_thickness() -> None:
    model = _insulated(-0.1, 0.05)  # duct overlaps the beam by 0.1 m
    (hit,) = clash_insulated(model, model, 0.01)
    plain = clash_tree(model, model, 0.01)[0]
    assert hit.depth_m == pytest.approx(plain.depth_m + 0.05, abs=0.001)


def test_no_insulation_data_means_no_inflation_and_unknown() -> None:
    model = _insulated(-0.1, None)
    (hit,) = clash_insulated(model, model, 0.01)
    assert (hit.insulation, hit.inflated_by_m) == ("unknown", 0.0)
    separated = _insulated(0.03, None)
    assert clash_insulated(separated, separated, 0.01) == []
    beams = _one_model()  # beams are not insulatable
    assert {
        h.insulation
        for h in clash_insulated(beams, beams, 0.01, a_classes=("IfcBeam",), b_classes=("IfcBeam",))
    } == {"none"}
