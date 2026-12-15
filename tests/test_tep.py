import ifcopenshell.api
import numpy as np
import pytest
from ifcopenshell.util.element import get_parent

from axiom import tep
from axiom.passport import read_passport
from axiom.rules.passport import run_passport_review
from axiom.services.gate import delivery_findings
from axiom.tep import _above_ground, _Storey, measure_tep
from tests.fixtures.factory import CLEAN, build
from tests.test_passport import add_set, build_passport_model

ifc_fixture = pytest.fixture(name="passport_model")(build_passport_model)


def test_measured_tep_uses_geometry_and_keeps_conflicting_declarations(passport_model):
    items = measure_tep(passport_model, rule_set="axiom")
    building = {item.key: item for item in items if item.ifc_class == "IfcBuilding"}
    assert {key: item.status for key, item in building.items()} == {
        "storeys": "differ",
        "height": "agree",
        "footprint": "agree",
        "gross_area": "agree",
        "net_area": "agree",
        "volume": "agree",
    }
    assert [building[key].measured for key in building] == pytest.approx([2, 3.28, 100, 200, 32, 328])
    assert sorted(decl.value for decl in building["gross_area"].declared) == [200, 200]

    def by_key(key):
        return [item for item in items if item.key == key]

    assert [item.status for item in by_key("elevation")] == ["agree", "differ"]
    assert [item.measured for item in by_key("elevation")] == pytest.approx([0, 3.28])
    assert [item.status for item in by_key("space_net_area")] == ["agree", "differ"]
    assert [item.status for item in by_key("storey_gross_area")] == ["agree", "agree"]
    assert all("Axiom" in item.method for item in items)


def test_missing_declaration_and_unmeasurable_geometry(passport_model):
    space = passport_model.by_type("IfcSpace")[0]
    for assignment in space.IsDefinedBy:
        passport_model.remove(assignment)
    empty_space = passport_model.by_type("IfcSpace")[1]
    empty_space.Representation = None
    items = measure_tep(passport_model)
    assert [item.status for item in items if item.key == "space_net_area"] == [
        "not declared",
        "not measurable",
    ]
    assert next(item for item in items if item.key == "net_area").measured is None


def test_findings_are_advisory_even_when_declaration_or_measurement_is_missing(passport_model):
    building = passport_model.by_type("IfcBuilding")[0]
    add_set(passport_model, building, "Qto_BuildingBaseQuantities", GrossFloorArea=400.0)
    items = measure_tep(passport_model, rule_set="axiom")
    gross = next(item for item in items if item.key == "gross_area")
    assert gross.status == "differ"
    assert {decl.value for decl in gross.declared} >= {200.0, 400.0}
    output = run_passport_review(passport_model, read_passport(passport_model), items, model_id=1)
    advisory = {f.rule_id: f for f in output.findings}
    assert advisory["AX-TEP-GROSS-AREA"].status == "warning"
    assert advisory["AX-TEP-SPACE-NET-AREA"].global_id == passport_model.by_type("IfcSpace")[1].GlobalId
    assert "AX-PASS-UNITS" not in advisory
    assert delivery_findings(output.findings) == ()


def test_storey_without_elevation_uses_placement_for_above_ground_count(passport_model):
    storey = passport_model.by_type("IfcBuildingStorey")[0]
    storey.Elevation = None
    matrix = np.eye(4)
    ifcopenshell.api.geometry.edit_object_placement(passport_model, product=storey, matrix=matrix)
    items = measure_tep(passport_model)
    assert next(i for i in items if i.key == "storeys").measured == 2
    elevation = next(i for i in items if i.key == "elevation" and i.step_id == storey.id())
    assert elevation.status == "not declared"


def test_space_footprint_with_a_shaft_deducts_the_inner_ring(passport_model):
    from ifcopenshell.api.context import add_context  # noqa: PLC0415

    space = passport_model.by_type("IfcSpace")[0]
    context = add_context(passport_model, context_type="Plan")

    def rectangle(low, high):
        points = [(low, low), (high, low), (high, high), (low, high), (low, low)]
        return passport_model.createIfcPolyline(
            [passport_model.createIfcCartesianPoint(point) for point in points]
        )

    curves = passport_model.createIfcGeometricCurveSet([rectangle(0.0, 4000.0), rectangle(1000.0, 3000.0)])
    rep = passport_model.createIfcShapeRepresentation(context, "FootPrint", "GeometricCurveSet", [curves])
    ifcopenshell.api.geometry.assign_representation(passport_model, product=space, representation=rep)

    item = next(i for i in measure_tep(passport_model) if i.key == "space_net_area")
    assert item.measured == pytest.approx(12.0)
    assert item.status == "differ"


def test_plinth_storey_counts_above_ground_when_its_ceiling_is_2m_up():
    """СП РК 3.02-101 Прил. А А.5, DigitalHub case: ground floor at -0.20 is above ground."""
    levels = [_Storey(-3.67), _Storey(-0.20), _Storey(3.75)]
    assert [level.datum for level in _above_ground(levels, top=9.95)] == [-0.20, 3.75]
    assert [level.datum for level in _above_ground([_Storey(-1.5), _Storey(0.4)], top=3.0)] == [0.4]


def test_revit_area_scheme_spaces_are_not_rooms(passport_model):
    before = next(i for i in measure_tep(passport_model, rule_set="axiom") if i.key == "net_area").measured
    rooms = passport_model.by_type("IfcSpace")
    zone = ifcopenshell.api.run("root.create_entity", passport_model, ifc_class="IfcSpace", name="14")
    zone.LongName = "Area"
    zone.Representation = rooms[0].Representation
    zone.ObjectPlacement = rooms[0].ObjectPlacement
    ifcopenshell.api.run(
        "aggregate.assign_object", passport_model, products=[zone], relating_object=get_parent(rooms[0])
    )
    add_set(passport_model, zone, "Pset_SpaceCommon", Category="Areas")
    items = measure_tep(passport_model, rule_set="axiom")
    assert next(i for i in items if i.key == "net_area").measured == pytest.approx(before)
    assert len(passport_model.by_type("IfcSpace")) == len(rooms) + 1
    assert [i.status for i in items if i.key == "space_net_area"] == ["agree", "differ"]


@pytest.mark.parametrize("fixture", ["passport", "clean", "no_body"])
def test_parallel_tessellation_matches_per_element_shapes(fixture, monkeypatch):
    """The iterator-built shapes feed the same values as one create_shape call per element."""
    model = build_passport_model() if fixture == "passport" else build(CLEAN)
    if fixture == "no_body":  # the iterator skips it; plan_shape (fallback) reports None
        model.by_type("IfcWall")[0].Representation.Representations = ()
    seen = []
    real = tep._tessellate
    monkeypatch.setattr(tep, "_tessellate", lambda *a: (seen.append(s) or s for s in real(*a)))
    fast = measure_tep(model)
    assert fast
    assert seen
    monkeypatch.setattr(tep, "_tessellate", lambda *_: iter(()))
    assert measure_tep(model) == fast
