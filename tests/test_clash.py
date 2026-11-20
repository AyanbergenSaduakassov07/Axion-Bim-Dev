from __future__ import annotations

import ifcopenshell
import ifcopenshell.api.context
import pytest
from ifcopenshell.util.unit import calculate_unit_scale

from axiom.clash import ENGINES, clash_tree
from tests.fixtures.clash_factory import build_corpus, build_grid, load_labels
from tests.fixtures.factory import stable_guid

TOLERANCE_M = 0.010


def test_tree_has_no_false_positives_or_negatives() -> None:
    structure, mep, mep_mm = build_corpus()
    labels = load_labels()
    assert set(labels) == {
        "deep",
        "shallow",
        "touching",
        "gap",
        "contained",
        "lshape",
        "diagonal",
        "crossmodel_mm",
    }
    expected = {label.pair for label in labels.values() if label.clash}
    for model in (mep, mep_mm):
        hits = clash_tree(structure, model, TOLERANCE_M)
        actual = {(hit.a, hit.b) for hit in hits}
        assert (actual - expected, expected - actual) == (set(), set())
        assert len(hits) == len(expected)


def test_tree_depth_is_in_metres_for_both_ifc_units() -> None:
    structure, mep, mep_mm = build_corpus()
    labels = load_labels()
    assert calculate_unit_scale(mep_mm) == 0.001
    metre, millimetre = (
        next(hit for hit in clash_tree(structure, model, TOLERANCE_M) if (hit.a, hit.b) == labels[case].pair)
        for case, model in (("deep", mep), ("crossmodel_mm", mep_mm))
    )
    assert metre.depth_m == pytest.approx(0.050, abs=0.001)
    assert millimetre.depth_m == pytest.approx(metre.depth_m, abs=0.001)
    for hit in (metre, millimetre):
        x, y, z = hit.point
        assert -0.1 <= x <= 0.1 and 0.2 <= y <= 0.4 and 0.0 <= z <= 0.05


@pytest.mark.parametrize("engine_name", ["ifcopenshell-tree", "aabb"])
def test_body_context_supplies_an_omitted_representation_identifier(engine_name: str) -> None:
    structure, mep, _ = build_corpus()
    pipe = mep.by_guid(stable_guid("clash-mep-deep"))
    pipe.Representation.Representations[0].RepresentationIdentifier = None
    hits = ENGINES[engine_name](structure, mep, TOLERANCE_M)
    assert load_labels()["deep"].pair in {(hit.a, hit.b) for hit in hits}


def test_tree_locates_contained_clash_on_the_small_element() -> None:
    structure, mep, _ = build_corpus()
    pair = load_labels()["contained"].pair
    hit = next(hit for hit in clash_tree(structure, mep, TOLERANCE_M) if (hit.a, hit.b) == pair)
    x, y, z = hit.point
    assert 15.949 <= x <= 16.151 and -0.051 <= y <= 0.151 and 0.399 <= z <= 0.601


@pytest.mark.parametrize("engine_name", ["ifcopenshell-tree", "aabb"])
def test_shallow_hit_must_exceed_the_requested_tolerance(engine_name: str) -> None:
    structure, mep, _ = build_corpus()
    shallow = load_labels()["shallow"].pair
    engine = ENGINES[engine_name]
    hits = {(hit.a, hit.b): hit.depth_m for hit in engine(structure, mep, 0.004)}
    assert hits[shallow] == pytest.approx(0.005)
    assert shallow not in {(hit.a, hit.b) for hit in engine(structure, mep, 0.005)}


@pytest.mark.parametrize("engine_name", ["ifcopenshell-tree", "aabb"])
def test_intra_model_reports_one_pair_and_skips_excluded_geometry(engine_name: str) -> None:
    model = build_grid(1)
    source = model.by_type("IfcBeam")[0]
    for entity_type in ("IfcOpeningElement", "IfcSpace", "IfcAnnotation", "IfcBeam"):
        model.create_entity(
            entity_type,
            GlobalId=ifcopenshell.guid.new(),
            ObjectPlacement=source.ObjectPlacement,
            Representation=source.Representation if entity_type != "IfcBeam" else None,
        )
    body = source.Representation.Representations[0]
    axis = ifcopenshell.api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Axis",
        target_view="MODEL_VIEW",
        parent=body.ContextOfItems.ParentContext,
    )
    axis_rep = model.create_entity("IfcShapeRepresentation", axis, "Axis", "SweptSolid", body.Items)
    model.create_entity(
        "IfcBeam",
        GlobalId=ifcopenshell.guid.new(),
        ObjectPlacement=source.ObjectPlacement,
        Representation=model.create_entity("IfcProductDefinitionShape", Representations=[axis_rep]),
    )
    hits = ENGINES[engine_name](model, model, TOLERANCE_M)
    assert [(hit.a, hit.b) for hit in hits] == [
        tuple(sorted((stable_guid("clash-grid-0-a"), stable_guid("clash-grid-0-b"))))
    ]
    if engine_name == "aabb":
        assert hits[0].depth_m == pytest.approx(0.30)
        assert hits[0].point == pytest.approx((0.35, 0.05, 0.60))
