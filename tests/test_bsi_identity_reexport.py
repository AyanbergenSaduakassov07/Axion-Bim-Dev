"""bSI finding identity survives a re-export: shifted STEP ids, regenerated set/relationship GlobalIds."""

import re
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
from ifcopenshell import file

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
    for xyz in ((1.0, 2.0, 3.0), (5.0, 5.0, 5.0), (5.0, 5.0, 5.0)):  # bSI-IFC106: unreferenced, two identical
        model.create_entity("IfcCartesianPoint", Coordinates=xyz)
    return model


def _reexport(source: Path, target: Path) -> None:
    """What Revit does on every export: new STEP ids, new GlobalIds for sets and relationships."""
    text = re.sub(r"#(\d+)", lambda m: f"#{int(m.group(1)) + STEP_SHIFT}", source.read_text())
    target.write_text(text)
    model = ifcopenshell.open(str(target))
    for inst in (*model.by_type("IfcPropertyDefinition"), *model.by_type("IfcRelationship")):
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
    assert len([f for f in findings if f.rule_id == "bSI-IFC106" and f.ifc_class == "IfcCartesianPoint"]) == 3
    assert len(before) == len(set(before)), "identical entities must keep distinct identities"
    assert before == after


def test_changed_content_is_a_different_identity(tmp_path: Path) -> None:
    first, second = tmp_path / "r1.ifc", tmp_path / "r2.ifc"
    _model().write(str(first))
    model = ifcopenshell.open(str(first))
    model.by_type("IfcCartesianPoint")[0].Coordinates = (9.0, 9.0, 9.0)
    model.write(str(second))

    before, after = set(_keys(first, {"bSI-IFC106"})), set(_keys(second, {"bSI-IFC106"}))

    assert len(before - after) == 1
    assert len(after - before) == 1
