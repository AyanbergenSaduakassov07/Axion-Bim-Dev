"""Known answers for the P19/R7 concept IFC generator."""

from dataclasses import replace
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape
import ifcopenshell.validate
import pytest

from axiom.concept import ASSUMPTIONS, GENERATOR_VERSION, ConceptBriefV1, generate_ifc
from axiom.rules.mvd import run_mvd

BRIEF = ConceptBriefV1("Pilot envelope", 8.0, 6.0, 3.0, 0.2, 0.15)


def _model() -> ifcopenshell.file:
    return ifcopenshell.file.from_string(generate_ifc(BRIEF).decode("utf-8"))


def test_ifc4_structure_and_concept_label() -> None:
    model = _model()
    assert GENERATOR_VERSION == "concept-v2"
    assert model.schema == "IFC4"
    [project] = model.by_type("IfcProject")
    [site] = model.by_type("IfcSite")
    [building] = model.by_type("IfcBuilding")
    [storey] = model.by_type("IfcBuildingStorey")
    assert project.Name == BRIEF.name
    assert project.Description.startswith("Concept only — not for construction.")
    assert ASSUMPTIONS and all(assumption in project.Description for assumption in ASSUMPTIONS)
    assert {rel.RelatingObject: rel.RelatedObjects for rel in model.by_type("IfcRelAggregates")} == {
        project: (site,),
        site: (building,),
        building: (storey,),
    }
    assert (storey.Name, storey.Elevation) == ("Level 0", 0.0)
    assert {unit.UnitType: (unit.Name, unit.Prefix) for unit in project.UnitsInContext.Units} == {
        "LENGTHUNIT": ("METRE", None),
        "AREAUNIT": ("SQUARE_METRE", None),
        "VOLUMEUNIT": ("CUBIC_METRE", None),
    }

    elements = model.by_type("IfcElement")
    assert len(elements) == 5
    assert {element.Name: (element.is_a(), element.PredefinedType) for element in elements} == {
        "Wall S": ("IfcWall", "SOLIDWALL"),
        "Wall N": ("IfcWall", "SOLIDWALL"),
        "Wall W": ("IfcWall", "SOLIDWALL"),
        "Wall E": ("IfcWall", "SOLIDWALL"),
        "Slab": ("IfcSlab", "FLOOR"),
    }
    [containment] = model.by_type("IfcRelContainedInSpatialStructure")
    assert containment.RelatingStructure == storey
    assert set(containment.RelatedElements) == set(elements)
    for element in elements:
        [body] = element.Representation.Representations
        assert (body.RepresentationIdentifier, body.RepresentationType) == ("Body", "SweptSolid")
        [solid] = body.Items
        assert solid.is_a("IfcExtrudedAreaSolid")

    ids = [entity.GlobalId for entity in model.by_type("IfcRoot")]
    assert len(ids) == len(set(ids))


def test_envelope_geometry_known_answers() -> None:
    model = _model()
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    expected_bounds = {
        "Wall S": ((0, 0, 0), (8, 0.2, 3)),
        "Wall N": ((0, 5.8, 0), (8, 6, 3)),
        "Wall W": ((0, 0.2, 0), (0.2, 5.8, 3)),
        "Wall E": ((7.8, 0.2, 0), (8, 5.8, 3)),
        "Slab": ((0, 0, -0.15), (8, 6, 0)),
    }
    bounds = {}
    volumes = {}
    for element in model.by_type("IfcElement"):
        shape = ifcopenshell.geom.create_shape(settings, element)
        vertices = ifcopenshell.util.shape.get_vertices(shape.geometry)
        lower, upper = vertices.min(axis=0), vertices.max(axis=0)
        expected_lower, expected_upper = expected_bounds[element.Name]
        assert lower == pytest.approx(expected_lower, abs=1e-9)
        assert upper == pytest.approx(expected_upper, abs=1e-9)
        bounds[element.Name] = (lower, upper)
        volumes[element.Name] = ifcopenshell.util.shape.get_volume(shape.geometry)

    interior_x = bounds["Wall E"][0][0] - bounds["Wall W"][1][0]
    interior_y = bounds["Wall N"][0][1] - bounds["Wall S"][1][1]
    assert interior_x * interior_y == pytest.approx(42.56, rel=0, abs=1e-6)
    assert sum(volumes[wall.Name] for wall in model.by_type("IfcWall")) == pytest.approx(
        16.32, rel=0, abs=1e-6
    )
    assert volumes["Slab"] == pytest.approx(7.20, rel=0, abs=1e-6)


def test_base_quantities_match_the_envelope() -> None:
    brief = ConceptBriefV1("Quantity envelope", 12.0, 8.0, 3.5, 0.3, 0.2)
    model = ifcopenshell.file.from_string(generate_ifc(brief).decode("utf-8"))
    wall_runs = {"Wall S": 12.0, "Wall N": 12.0, "Wall W": 7.4, "Wall E": 7.4}
    wall_volumes = []
    for wall in model.by_type("IfcWall"):
        run = wall_runs[wall.Name]
        area = run * 3.5
        volume = area * 0.3
        values = _quantities(wall, "Qto_WallBaseQuantities")
        assert values == pytest.approx(
            {
                "Length": run,
                "Height": 3.5,
                "Width": 0.3,
                "GrossSideArea": area,
                "NetSideArea": area,
                "GrossVolume": volume,
                "NetVolume": volume,
            },
            rel=0,
            abs=1e-9,
        )
        wall_volumes.append(values["GrossVolume"])
    assert sum(wall_volumes) == pytest.approx((12 * 8 - 11.4 * 7.4) * 3.5, rel=0, abs=1e-9)

    [slab] = model.by_type("IfcSlab")
    assert _quantities(slab, "Qto_SlabBaseQuantities") == pytest.approx(
        {
            "Length": 12.0,
            "Width": 0.2,
            "Depth": 8.0,
            "GrossArea": 96.0,
            "NetArea": 96.0,
            "GrossVolume": 19.2,
            "NetVolume": 19.2,
            "Perimeter": 40.0,
        },
        rel=0,
        abs=1e-9,
    )


def _quantities(element: ifcopenshell.entity_instance, name: str) -> dict[str, float]:
    [qto] = [
        rel.RelatingPropertyDefinition
        for rel in element.IsDefinedBy
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.is_a("IfcElementQuantity")
    ]
    assert qto.Name == name
    assert qto.MethodOfMeasurement == "BaseQuantities"
    return {quantity.Name: quantity[3] for quantity in qto.Quantities}


def test_step_round_trip_passes_express_validation(tmp_path: Path) -> None:
    model = _model()
    path = tmp_path / "concept.ifc"
    path.write_bytes(generate_ifc(BRIEF))
    reopened = ifcopenshell.open(path)
    assert len(reopened.by_type("IfcElement")) == len(model.by_type("IfcElement")) == 5
    assert reopened.by_type("IfcProject")[0].Description == model.by_type("IfcProject")[0].Description
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(str(path), logger, express_rules=True)
    assert logger.statements == []
    assert run_mvd(path, model_id=1).counts == {"MVD-001": {"pass": 1}, "MVD-002": {"pass": 1}}


def test_replay_and_dimension_revision_preserve_root_identity() -> None:
    model = _model()
    original = generate_ifc(BRIEF)
    assert {generate_ifc(BRIEF) for _ in range(100)} == {original}
    changed = generate_ifc(replace(BRIEF, length_m=9.0))
    assert changed != original
    revised = ifcopenshell.file.from_string(changed.decode("utf-8"))
    assert {entity.Name: entity.GlobalId for entity in model.by_type("IfcElement")} == {
        entity.Name: entity.GlobalId for entity in revised.by_type("IfcElement")
    }
    assert {entity.GlobalId for entity in model.by_type("IfcRoot")} == {
        entity.GlobalId for entity in revised.by_type("IfcRoot")
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "  "),
        ("name", "a" * 81),
        ("length_m", 1.99),
        ("length_m", 100.01),
        ("width_m", 1.99),
        ("width_m", 100.01),
        ("wall_height_m", 1.99),
        ("wall_height_m", 10.01),
        ("wall_thickness_m", 0.049),
        ("wall_thickness_m", 1.01),
        ("slab_thickness_m", 0.049),
        ("slab_thickness_m", 1.01),
        ("length_m", float("nan")),
        ("width_m", float("inf")),
        ("wall_height_m", float("-inf")),
        ("wall_thickness_m", True),
    ],
)
def test_rejects_invalid_field(field: str, value: str | float) -> None:
    invalid = replace(BRIEF, **{field: value})
    with pytest.raises(ValueError, match=field):
        invalid.validate()
    with pytest.raises(ValueError, match=field):
        generate_ifc(invalid)


@pytest.mark.parametrize("field", ["length_m", "width_m"])
def test_rejects_zero_interior(field: str) -> None:
    invalid = replace(BRIEF, wall_thickness_m=1.0, **{field: 2.0})
    with pytest.raises(ValueError, match=rf"{field}.*interior"):
        generate_ifc(invalid)
