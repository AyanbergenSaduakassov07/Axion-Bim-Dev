from dataclasses import replace
from math import cos, radians, sin
from pathlib import Path

import ifcopenshell
import pytest
from ifcopenshell.util.element import get_material

from axiom.beam_inputs import derive_beam_inputs
from axiom.services.analysis import _evaluate
from tests.fixtures.factory import CLEAN, build


def _beam_model(*, with_material: bool = True) -> tuple[ifcopenshell.file, ifcopenshell.entity_instance]:
    model = build(
        replace(
            CLEAN,
            length_unit="mm",
            no_material=frozenset() if with_material else frozenset({"B1"}),
            rectangle_profiles=True,
        )
    )
    return model, next(beam for beam in model.by_type("IfcBeam") if beam.Name == "B1")


def _swept_solid(beam: ifcopenshell.entity_instance) -> ifcopenshell.entity_instance:
    return next(r for r in beam.Representation.Representations if r.RepresentationIdentifier == "Body").Items[
        0
    ]


def _material_properties(
    model: ifcopenshell.file, material: ifcopenshell.entity_instance, *, density: float = 7850.0
) -> None:
    # E is entered in MPa using a property unit. Density is in kg/m³.
    mpa = model.create_entity("IfcSIUnit", UnitType="PRESSUREUNIT", Prefix="MEGA", Name="PASCAL")
    kg = model.create_entity("IfcSIUnit", UnitType="MASSUNIT", Prefix="KILO", Name="GRAM")
    metre = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")
    kg_m3 = model.create_entity(
        "IfcDerivedUnit",
        Elements=[
            model.create_entity("IfcDerivedUnitElement", Unit=kg, Exponent=1),
            model.create_entity("IfcDerivedUnitElement", Unit=metre, Exponent=-3),
        ],
        UnitType="MASSDENSITYUNIT",
    )
    for pset_name, prop_name, value, prop_unit in (
        (
            "Pset_MaterialMechanical",
            "YoungModulus",
            model.create_entity("IfcModulusOfElasticityMeasure", 200e3),
            mpa,
        ),
        ("Pset_MaterialCommon", "MassDensity", model.create_entity("IfcMassDensityMeasure", density), kg_m3),
    ):
        prop = model.create_entity(
            "IfcPropertySingleValue", Name=prop_name, NominalValue=value, Unit=prop_unit
        )
        model.create_entity("IfcMaterialProperties", Name=pset_name, Properties=[prop], Material=material)


def beam_input_fixture(tmp_path: Path, *, with_material: bool = True) -> Path:
    model, beam = _beam_model(with_material=with_material)
    if with_material:
        _material_properties(model, get_material(beam))
    path = tmp_path / "beam_inputs.ifc"
    model.write(str(path))
    return path


@pytest.mark.parametrize(
    ("profile_type", "dimensions", "area", "inertia"),
    [
        # I: A = 2(200)(20) + (10)(260); Ix = [200(300³) − 190(260³)]/12 in mm⁴.
        (
            "IfcIShapeProfileDef",
            dict(
                OverallWidth=200.0,
                OverallDepth=300.0,
                WebThickness=10.0,
                FlangeThickness=20.0,
                FilletRadius=8.0,
            ),
            0.0106,
            0.0001717133333,
        ),
        # Rectangle: the fixture beam has profile Y vertical, so I = XDim*YDim^3/12 = 300*100^3/12 mm^4.
        ("IfcRectangleProfileDef", dict(XDim=300.0, YDim=100.0), 0.03, 0.000025),
        ("IfcCircleProfileDef", dict(Radius=100.0), 0.03141592654, 0.00007853981634),
        (
            "IfcCircleHollowProfileDef",
            dict(Radius=100.0, WallThickness=20.0),
            0.01130973355,
            0.00004636990757,
        ),
    ],
    ids=["i-section", "rectangle", "circle", "hollow-circle"],
)
def test_ifc_profile_area_and_vertical_axis_inertia(
    profile_type: str, dimensions: dict[str, float], area: float, inertia: float
) -> None:
    model, beam = _beam_model()
    profile = model.create_entity(profile_type, ProfileType="AREA", **dimensions)
    _swept_solid(beam).SweptArea = profile

    derived = derive_beam_inputs(model, beam)

    assert derived["a_m2"].value == pytest.approx(area, rel=0.001)
    assert derived["i_m4"].value == pytest.approx(inertia, rel=0.001)
    assert derived["i_m4"].evidence == f"{profile_type} #{profile.id()}"
    if profile_type == "IfcIShapeProfileDef":
        assert derived["i_m4"].note == "fillets_ignored"


def test_profile_set_usage_supplies_material_for_the_swept_profile() -> None:
    model, beam = _beam_model()
    profile = _swept_solid(beam).SweptArea
    material = model.create_entity("IfcMaterial", Name="Fixture steel")
    _material_properties(model, material)
    member = model.create_entity("IfcMaterialProfile", Profile=profile, Material=material)
    profile_set = model.create_entity("IfcMaterialProfileSet", MaterialProfiles=[member])
    assignment = model.create_entity("IfcMaterialProfileSetUsage", ForProfileSet=profile_set)
    association = next(rel for rel in beam.HasAssociations if rel.is_a("IfcRelAssociatesMaterial"))
    association.RelatingMaterial = assignment

    derived = derive_beam_inputs(model, beam)

    assert derived["e_pa"].value == pytest.approx(200e9)
    assert derived["e_pa"].evidence == f"IfcMaterial #{material.id()} · Pset_MaterialMechanical.YoungModulus"
    assert derived["self_weight"].value == pytest.approx(11547.330375)
    assert "Pset_MaterialCommon.MassDensity" in derived["self_weight"].evidence


def test_invalid_hollow_section_stays_missing() -> None:
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcCircleHollowProfileDef", ProfileType="AREA", Radius=100.0, WallThickness=110.0
    )

    derived = derive_beam_inputs(model, beam)

    assert "i_m4" not in derived
    assert "a_m2" not in derived
    assert "self_weight" not in derived
    assert derived["section_reason"].evidence == "beam section properties must be finite and positive"


@pytest.mark.parametrize(("scale_y", "area"), [(2.0, 0.6), (1.0, None)])
def test_mapped_profile_requires_uniform_scale(scale_y: float, area: float | None) -> None:
    model, beam = _beam_model()
    body = beam.Representation.Representations[0]
    origin = model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))
    mapping = model.create_entity(
        "IfcRepresentationMap",
        MappingOrigin=model.create_entity("IfcAxis2Placement3D", Location=origin),
        MappedRepresentation=body,
    )
    target = model.create_entity(
        "IfcCartesianTransformationOperator3DnonUniform", LocalOrigin=origin, Scale=2.0, Scale2=scale_y
    )
    item = model.create_entity("IfcMappedItem", MappingSource=mapping, MappingTarget=target)
    beam.Representation.Representations = [
        model.create_entity(
            "IfcShapeRepresentation",
            ContextOfItems=body.ContextOfItems,
            RepresentationIdentifier="Body",
            RepresentationType="MappedRepresentation",
            Items=[item],
        )
    ]

    derived = derive_beam_inputs(model, beam)

    if area is None:
        assert "a_m2" not in derived
        assert "i_m4" not in derived
        assert derived["section_reason"].evidence == "non-uniform or invalid mapped scale not supported"
    else:
        assert derived["a_m2"].value == pytest.approx(area)
        assert derived["i_m4"].value == pytest.approx(0.05)


def test_material_modulus_uses_project_pressure_unit_when_property_has_no_unit() -> None:
    model, beam = _beam_model()
    material = get_material(beam)
    _material_properties(model, material)
    prop = next(pset for pset in material.HasProperties if pset.Name == "Pset_MaterialMechanical").Properties[
        0
    ]
    units = model.by_type("IfcProject")[0].UnitsInContext
    units.Units = (*units.Units, prop.Unit)
    prop.Unit = None

    assert derive_beam_inputs(model, beam)["e_pa"].value == pytest.approx(200e9)


def test_material_values_without_a_unit_stay_missing() -> None:
    model, beam = _beam_model()
    material = get_material(beam)
    _material_properties(model, material)
    for pset in material.HasProperties:
        for prop in pset.Properties:
            prop.Unit = None

    derived = derive_beam_inputs(model, beam)

    assert "a_m2" in derived
    assert "e_pa" not in derived
    assert "self_weight" not in derived


def test_missing_profile_dimension_stays_missing() -> None:
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcRectangleProfileDef", ProfileType="AREA", XDim=300.0
    )

    derived = derive_beam_inputs(model, beam)

    assert "i_m4" not in derived
    assert derived["section_reason"].evidence == "beam profile has missing or invalid dimensions"


def test_no_profile_is_reported() -> None:
    model, beam = _beam_model()
    beam.Representation = None

    derived = derive_beam_inputs(model, beam)

    assert "a_m2" not in derived
    assert derived["section_reason"].evidence == "beam has no single Body representation"


def test_several_body_solids_are_reported() -> None:
    model, beam = _beam_model()
    body = next(r for r in beam.Representation.Representations if r.RepresentationIdentifier == "Body")
    body.Items = [*body.Items, body.Items[0]]

    derived = derive_beam_inputs(model, beam)

    assert "a_m2" not in derived
    assert derived["section_reason"].evidence.startswith("beam body has several solids")


def test_mesh_body_is_reported() -> None:
    model, beam = _beam_model()
    body = next(r for r in beam.Representation.Representations if r.RepresentationIdentifier == "Body")
    points = model.create_entity(
        "IfcCartesianPointList3D", CoordList=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    )
    face = model.create_entity("IfcIndexedPolygonalFace", CoordIndex=(1, 2, 3))
    body.Items = [model.create_entity("IfcPolygonalFaceSet", Coordinates=points, Faces=[face])]

    derived = derive_beam_inputs(model, beam)

    assert (
        derived["section_reason"].evidence
        == "beam body is IfcPolygonalFaceSet, not an extruded constant section"
    )


def test_non_area_profile_reason_reaches_analysis_run() -> None:
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea.ProfileType = "CURVE"
    inputs = {
        "e_pa": 30e9,
        "support_start": "pin",
        "support_end": "roller",
        "idealization_confirmed": True,
        "loads": [{"udl_n_per_m": 10e3, "factor": 1.0}],
    }

    run = _evaluate(model, beam.GlobalId, inputs)

    assert run["outcome"] == "insufficient_data"
    assert run["missing_json"] == ["i_m4"]
    assert run["reason"] == "beam profile type is not AREA"


def test_user_inertia_resolves_the_section_diagnostic() -> None:
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea.ProfileType = "CURVE"
    inputs = {
        "e_pa": 30e9,
        "i_m4": 8e-5,
        "support_start": "pin",
        "support_end": "roller",
        "idealization_confirmed": True,
        "loads": [{"udl_n_per_m": 10e3, "factor": 1.0}],
    }

    run = _evaluate(model, beam.GlobalId, inputs)

    assert run["outcome"] == "done"
    assert not run.get("reason")


def test_no_project_length_unit_is_reported() -> None:
    model, beam = _beam_model()
    units = model.by_type("IfcProject")[0].UnitsInContext
    units.Units = [u for u in units.Units if u.UnitType != "LENGTHUNIT"]

    derived = derive_beam_inputs(model, beam)
    run = _evaluate(model, beam.GlobalId, {})

    assert "a_m2" not in derived
    assert derived["section_reason"].evidence == "the file declares no length unit"
    assert run["reason"] == "the file declares no length unit"


def test_invalid_project_length_scale_is_reported() -> None:
    model, beam = _beam_model()
    units = model.by_type("IfcProject")[0].UnitsInContext
    base = next(u for u in units.Units if u.UnitType == "LENGTHUNIT")
    conversion = model.create_entity("IfcMeasureWithUnit", model.create_entity("IfcLengthMeasure", 0.0), base)
    bad_unit = model.create_entity("IfcConversionBasedUnit", None, "LENGTHUNIT", "zero length", conversion)
    units.Units = [bad_unit if u == base else u for u in units.Units]

    derived = derive_beam_inputs(model, beam)

    assert "a_m2" not in derived
    assert derived["section_reason"].evidence == "invalid project length scale"


def test_unsupported_profile_shape_is_reported() -> None:
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcEllipseProfileDef", ProfileType="AREA", SemiAxis1=300.0, SemiAxis2=150.0
    )

    derived = derive_beam_inputs(model, beam)

    assert "i_m4" not in derived
    assert derived["section_reason"].evidence == "beam profile shape is not supported"


@pytest.mark.parametrize("degrees", [2.0, 3.0])
def test_section_reason_preserves_horizontal_tolerance(degrees: float) -> None:
    model, beam = _beam_model()
    angle = radians(degrees)
    _swept_solid(beam).Position.Axis.DirectionRatios = (0.0, sin(angle), cos(angle))

    derived = derive_beam_inputs(model, beam)

    assert "a_m2" in derived
    if degrees == 2.0:
        assert "i_m4" in derived
        assert "section_reason" not in derived
    else:
        assert "i_m4" not in derived
        assert derived["section_reason"].evidence == "the beam is not horizontal"
        run = _evaluate(model, beam.GlobalId, {})
        assert "span_m" in run["missing_json"]
        assert run["reason"] == "the beam is not horizontal"


def test_analysis_run_explains_missing_user_inputs() -> None:
    model, beam = _beam_model()

    run = _evaluate(model, beam.GlobalId, {})

    assert run["outcome"] == "insufficient_data"
    assert run["reason"] == "required beam inputs are missing"


def test_ifc2x3_extended_material_pset_supplies_modulus() -> None:
    model = ifcopenshell.file(schema="IFC2X3")
    project = model.create_entity("IfcProject")
    pascal = model.create_entity("IfcSIUnit", UnitType="PRESSUREUNIT", Name="PASCAL")
    project.UnitsInContext = model.create_entity("IfcUnitAssignment", Units=[pascal])
    beam = model.create_entity("IfcBeam")
    material = model.create_entity("IfcMaterial", Name="Fixture steel")
    model.create_entity("IfcRelAssociatesMaterial", RelatedObjects=[beam], RelatingMaterial=material)
    prop = model.create_entity(
        "IfcPropertySingleValue",
        Name="YoungModulus",
        NominalValue=model.create_entity("IfcModulusOfElasticityMeasure", 200e9),
    )
    model.create_entity(
        "IfcExtendedMaterialProperties",
        Name="Pset_MaterialMechanical",
        ExtendedProperties=[prop],
        Material=material,
    )

    assert derive_beam_inputs(model, beam)["e_pa"].value == pytest.approx(200e9)


def test_rectangular_polygon_outline_matches_rectangle_profile_shear() -> None:
    # G-17: RV 1.2 writers send rectangles as IfcIndexedPolyCurve outlines; the shear check must survive
    rect, _ = _beam_model()
    poly = build(replace(CLEAN, length_unit="mm"))
    by_rect, by_poly = (
        derive_beam_inputs(m, next(b for b in m.by_type("IfcBeam") if b.Name == "B1")) for m in (rect, poly)
    )
    assert _swept_solid(next(b for b in poly.by_type("IfcBeam") if b.Name == "B1")).SweptArea.is_a(
        "IfcArbitraryClosedProfileDef"
    )
    for key in ("a_m2", "i_m4", "shear_area_m2"):
        assert by_poly[key].value == pytest.approx(by_rect[key].value), key
