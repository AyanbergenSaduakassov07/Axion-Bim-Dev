from __future__ import annotations

import ifcopenshell
import ifcopenshell.api.context
import pytest
from ifcopenshell.util.unit import calculate_unit_scale

from axiom import clash
from axiom.clash import ENGINES, clash_tree
from tests.fixtures.clash_factory import add_curve_body, build_corpus, build_grid, load_labels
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
        "near",
        "far",
    }
    expected = {label.pair for label in labels.values() if label.clash}
    for model in (mep, mep_mm):
        hits = clash_tree(structure, model, TOLERANCE_M)
        actual = {(hit.a, hit.b) for hit in hits}
        assert (actual - expected, expected - actual) == (set(), set())
        assert len(hits) == len(expected)


@pytest.mark.parametrize("threshold", [0.020, 0.030, 0.050, 0.5, 2.0])
@pytest.mark.parametrize("millimetres", [False, True])
def test_clearance_known_answers(threshold: float, millimetres: bool) -> None:
    structure, mep, mep_mm = build_corpus()
    expected = {
        label.pair: label.distance_m for label in load_labels().values() if label.distance_m < threshold
    }
    hits = clash.clash_clearance(structure, mep_mm if millimetres else mep, threshold)
    assert [(hit.a, hit.b) for hit in hits] == sorted(expected)
    for hit in hits:
        distance = expected[(hit.a, hit.b)]
        assert hit.distance_m == pytest.approx(distance, abs=0.0005 if distance else 0.0)


@pytest.mark.parametrize("threshold", [-0.001, 0, 2.001, float("nan")])
def test_clearance_rejects_invalid_thresholds(threshold: float) -> None:
    model = build_grid(1)
    with pytest.raises(ValueError, match="clearance"):
        clash.clash_clearance(model, model, threshold)


def test_intra_model_clearance_reports_one_pair_and_skips_self() -> None:
    model = build_grid(1)
    assert [(hit.a, hit.b, hit.distance_m) for hit in clash.clash_clearance(model, model, 0.05)] == [
        (*sorted((stable_guid("clash-grid-0-a"), stable_guid("clash-grid-0-b"))), 0.0)
    ]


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


def test_iterator_keeps_first_body_and_reports_kernel_skip_reason(monkeypatch) -> None:
    model = build_grid(1)
    first, second = model.by_type("IfcBeam")
    (body,) = first.Representation.Representations
    (alternate,) = second.Representation.Representations
    first.Representation.Representations = (body, alternate)
    skipped = model.by_guid(add_curve_body(model))
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    kernel = ifcopenshell.geom.kernel(settings, model)
    expected = kernel.create_shape(first, repr=body)
    with pytest.raises(RuntimeError) as error:
        kernel.create_shape(skipped, repr=skipped.Representation.Representations[0])

    iterator = ifcopenshell.geom.iterator
    included = []

    def record_iterator(*args, include, **kwargs):
        included.extend(include)
        return iterator(*args, include=include, **kwargs)

    monkeypatch.setattr(ifcopenshell.geom, "iterator", record_iterator)
    skips = []
    shapes = dict(clash._tessellate(model, lambda element, reason: skips.append((element, reason))))
    assert second in included
    assert shapes[first].geometry.verts == expected.geometry.verts
    assert shapes[first].geometry.faces == expected.geometry.faces
    assert skips == [(skipped, str(error.value)[:200])]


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


def test_an_unprocessable_body_is_skipped_not_fatal() -> None:
    """Schependomlaan utilities: a proxy whose Body is an empty GeometricSet failed the whole run."""
    structure, mep, _ = build_corpus()
    baseline = clash_tree(structure, mep, 0.01)
    ctx = next(c for c in mep.by_type("IfcGeometricRepresentationContext") if c.ContextIdentifier == "Body")
    body = mep.create_entity(
        "IfcShapeRepresentation", ctx, "Body", "GeometricSet", [mep.create_entity("IfcGeometricSet", [])]
    )
    mep.create_entity(
        "IfcBuildingElementProxy",
        stable_guid("bad-proxy"),
        ObjectPlacement=mep.by_type("IfcLocalPlacement")[0],
        Representation=mep.create_entity("IfcProductDefinitionShape", None, None, [body]),
    )

    assert clash_tree(structure, mep, 0.01) == baseline


def test_one_run_tessellates_each_model_once(monkeypatch: pytest.MonkeyPatch) -> None:
    structure, mep, _ = build_corpus()
    calls: list[ifcopenshell.file] = []
    real = clash._tessellate
    monkeypatch.setattr(clash, "_tessellate", lambda m, s: calls.append(m) or real(m, s))
    baseline = clash_tree(structure, mep, TOLERANCE_M)
    calls.clear()
    with clash.mesh_cache():
        first = clash_tree(structure, mep, TOLERANCE_M)
        again = clash.clash_clearance(structure, mep, 0.05)
        assert clash_tree(mep, structure, TOLERANCE_M)
    assert first == baseline and again
    assert sorted(map(id, calls)) == sorted([id(structure), id(mep)])


def test_pair_detectors_own_their_native_bvh(monkeypatch: pytest.MonkeyPatch) -> None:
    sides = clash._sides

    def check_ownership(
        tree: ifcopenshell.geom.tree,
        models: tuple[ifcopenshell.file, ifcopenshell.file],
        classes: tuple[clash.Classes, clash.Classes],
        skips: tuple[clash.OnSkip | None, clash.OnSkip | None],
    ) -> tuple[clash.Meshes, clash.Meshes]:
        assert tree.thisown, "the pair's Python wrapper must destroy the native tree"
        return sides(tree, models, classes, skips)

    monkeypatch.setattr(clash, "_sides", check_ownership)
    structure, mep, _ = build_corpus()
    assert clash_tree(structure, mep, TOLERANCE_M)
    assert clash.clash_clearance(structure, mep, 0.05)
