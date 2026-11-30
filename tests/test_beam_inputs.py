from dataclasses import replace
from pathlib import Path

import ifcopenshell
import pytest
from ifcopenshell.util.element import get_material

from axiom.beam_inputs import derive_beam_inputs
from tests.fixtures.factory import CLEAN, build


def _beam_model(*, with_material: bool = True) -> tuple[ifcopenshell.file, ifcopenshell.entity_instance]:
    model = build(
        replace(CLEAN, length_unit="mm", no_material=frozenset() if with_material else frozenset({"B1"}))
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

    assert "i_m4" not in derive_beam_inputs(model, beam)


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
