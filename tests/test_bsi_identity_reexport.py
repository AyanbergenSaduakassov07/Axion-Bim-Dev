"""bSI finding identity survives a re-export: shifted STEP ids, regenerated set/relationship GlobalIds."""

import re
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
from ifcopenshell import file

from axiom.rules.anchor import Anchors
from axiom.rules.bsi import run_bsi

STEP_SHIFT = 1000


def _model() -> file:
    model = file(schema="IFC4")
    model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), Name="P")
    wall = model.create_entity("IfcWall", GlobalId=ifcopenshell.guid.new(), Name="W1")
    length = model.create_entity("IfcQuantityLength", Name="Length", LengthValue=3.0)
    qto = model.create_entity(
        "IfcElementQuantity",
        GlobalId=ifcopenshell.guid.new(),
        Name="Qto_WallBaseQuantities",
        MethodOfMeasurement="Revit",  # bSI-QTY001: not BaseQuantities
        Quantities=[length],
    )
    model.create_entity(
        "IfcRelDefinesByProperties",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=[wall],
        RelatingPropertyDefinition=qto,
    )
    for x in (1.0, 2.0):  # two openings in one wall, told apart by placement
        place = model.create_entity(
            "IfcAxis2Placement3D", Location=model.createIfcCartesianPoint((x, 0.0, 0.0))
        )
        opening = model.create_entity(
            "IfcOpeningElement",
            GlobalId=ifcopenshell.guid.new(),
            Name="W1",
            ObjectPlacement=model.create_entity("IfcLocalPlacement", RelativePlacement=place),
        )
        model.create_entity(
            "IfcRelVoidsElement",
            GlobalId=ifcopenshell.guid.new(),
            RelatingBuildingElement=wall,
            RelatedOpeningElement=opening,
        )
        model.create_entity(
            "IfcRelDefinesByProperties",
            GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=[opening],
            RelatingPropertyDefinition=model.create_entity(
                "IfcElementQuantity",
                GlobalId=ifcopenshell.guid.new(),
                Name="Qto_OpeningElementBaseQuantities",
                MethodOfMeasurement="Revit",
                Quantities=[model.create_entity("IfcQuantityLength", Name="Width", LengthValue=x)],
            ),
        )
    for xyz in ((1.0, 2.0, 3.0), (5.0, 5.0, 5.0), (5.0, 5.0, 5.0)):  # bSI-IFC106: unreferenced, two identical
        model.create_entity("IfcCartesianPoint", Coordinates=xyz)
    return model


def _reexport(source: Path, target: Path) -> None:
    """What Revit does on every export: new STEP ids, new GlobalIds for sets and relationships."""
    text = re.sub(r"#(\d+)", lambda m: f"#{int(m.group(1)) + STEP_SHIFT}", source.read_text())
    target.write_text(text)
    model = ifcopenshell.open(str(target))
    regenerated = ("IfcPropertyDefinition", "IfcRelationship", "IfcOpeningElement")
    for inst in (inst for cls in regenerated for inst in model.by_type(cls)):
        inst.GlobalId = ifcopenshell.guid.new()
    model.write(str(target))


def _keys(path: Path, rules: set[str]) -> list[str]:
    return sorted(f.identity_key for f in run_bsi(path, 1).findings if f.rule_id in rules)


def test_identity_keys_survive_reexport(tmp_path: Path) -> None:
    first, second = tmp_path / "r1.ifc", tmp_path / "r2.ifc"
    _model().write(str(first))
    _reexport(first, second)
    rules = {"bSI-IFC106", "bSI-QTY001"}

    before, after = _keys(first, rules), _keys(second, rules)

    findings = run_bsi(first, 1).findings
    assert {f.rule_id for f in findings} >= rules
    assert len([f for f in findings if f.issue_key == "set:method"]) == 3  # wall + two openings
    assert len([f for f in findings if f.rule_id == "bSI-IFC106" and f.ifc_class == "IfcCartesianPoint"]) == 3
    assert len(before) == len(set(before)), "identical entities must keep distinct identities"
    assert before == after


def test_changed_content_is_a_different_identity(tmp_path: Path) -> None:
    first, second = tmp_path / "r1.ifc", tmp_path / "r2.ifc"
    _model().write(str(first))
    model = ifcopenshell.open(str(first))
    loose = next(p for p in model.by_type("IfcCartesianPoint") if not model.get_inverse(p))
    loose.Coordinates = (9.0, 9.0, 9.0)
    model.write(str(second))

    before, after = set(_keys(first, {"bSI-IFC106"})), set(_keys(second, {"bSI-IFC106"}))

    assert len(before - after) == 1
    assert len(after - before) == 1


def test_anchor_ignores_material_list_order_and_added_related_objects() -> None:
    from axiom.rules.anchor import Anchors  # noqa: PLC0415

    model = file(schema="IFC4")
    glass, alu = (model.create_entity("IfcMaterial", Name=n) for n in ("Glass", "Aluminium"))
    forward, reverse = (
        model.create_entity("IfcMaterialList", Materials=m) for m in ([glass, alu], [alu, glass])
    )
    storey = model.create_entity("IfcBuildingStorey", GlobalId=ifcopenshell.guid.new())
    walls = [model.create_entity("IfcWall", GlobalId=ifcopenshell.guid.new()) for _ in range(2)]
    rel = model.create_entity(
        "IfcRelContainedInSpatialStructure",
        GlobalId=ifcopenshell.guid.new(),
        RelatedElements=walls[:1],
        RelatingStructure=storey,
    )
    anchors = Anchors(model)
    before = anchors.key(rel)
    rel.RelatedElements = walls

    assert anchors.key(forward) == anchors.key(reverse)
    assert Anchors(model).key(rel) == before


def test_unreferenced_finding_has_no_step_id_in_compared_fields(tmp_path: Path) -> None:
    first, second = tmp_path / "r1.ifc", tmp_path / "r2.ifc"
    _model().write(str(first))
    _reexport(first, second)

    def compared(path: Path) -> list[tuple]:
        return sorted(
            (f.identity_key, f.status, f.actual, str(f.evidence))
            for f in run_bsi(path, 1).findings
            if f.rule_id == "bSI-IFC106"
        )

    assert compared(first) == compared(second)


def test_objects_without_a_globalid_get_a_content_key_instead_of_crashing() -> None:
    # bSI test file fail-ifc102-ifc2x3_incorrect_pset.ifc writes `$` for every GlobalId
    model = file(schema="IFC4")
    wall = model.create_entity("IfcWall", Name="W1")
    pset = model.create_entity("IfcPropertySet", Name="Pset_Draughting")
    model.create_entity("IfcRelDefinesByProperties", RelatedObjects=[wall], RelatingPropertyDefinition=pset)
    anchors = Anchors(model)
    assert anchors.key(wall).startswith("fp:")
    assert anchors.key(pset).startswith("fp:")
