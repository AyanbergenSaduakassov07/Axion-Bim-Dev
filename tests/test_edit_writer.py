from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.classification as classification_api
import ifcopenshell.api.pset as pset_api
import ifcopenshell.api.type as type_api
import ifcopenshell.util.classification as classification_util
import ifcopenshell.util.element
import pytest
from pydantic import TypeAdapter, ValidationError

from axiom.edit.operations import Operation, SetClassification, SetProperty
from axiom.edit.writer import FieldDiff, PreconditionError, UnsupportedEdit, apply, preview
from axiom.extract.extractor import extract
from axiom.extract.snapshot import ClassificationRef, Element, PropertyValue
from tests.fixtures.factory import CLEAN, SPECS, build

COLUMN_PSET = "Pset_ColumnCommon"
SYSTEM = "Uniclass 2015"
COLUMN_CODE = "Ss_20_10_75_35"
NEW_CODE = "Ss_20_10_75_99"


def _element(model: ifcopenshell.file, name: str) -> ifcopenshell.entity_instance:
    return next(element for element in model.by_type("IfcElement") if element.Name == name)


def _column_pset(model: ifcopenshell.file, name: str) -> ifcopenshell.entity_instance:
    return next(
        relation.RelatingPropertyDefinition
        for relation in _element(model, name).IsDefinedBy
        if relation.RelatingPropertyDefinition.Name == COLUMN_PSET
    )


def _property(
    model: ifcopenshell.file, *, expected: str | float | None = None, **overrides: object
) -> SetProperty:
    element = _element(model, "C1")
    return SetProperty.model_validate(
        {
            "kind": "set_property",
            "step_id": element.id(),
            "global_id": element.GlobalId,
            "pset": COLUMN_PSET,
            "name": "FireRating",
            "value": "REI 120",
            "expected": expected,
            **overrides,
        }
    )


def _classification(
    model: ifcopenshell.file, *, expected: str | None, **overrides: object
) -> SetClassification:
    element = _element(model, "C1")
    return SetClassification.model_validate(
        {
            "kind": "set_classification",
            "step_id": element.id(),
            "global_id": element.GlobalId,
            "system": SYSTEM,
            "identification": NEW_CODE,
            "name": "Replacement column class",
            "expected_identification": expected,
            **overrides,
        }
    )


def _bytes(model: ifcopenshell.file) -> bytes:
    return model.to_string().encode()


def _extract(path: Path, source: bytes) -> tuple[Element, ...]:
    path.write_bytes(source)
    return extract(path).elements


def _rated_model() -> ifcopenshell.file:
    return build(replace(CLEAN, pset_overrides=(("C1", COLUMN_PSET, "FireRating", "REI 60"),)))


def test_set_property_changes_only_target(tmp_path: Path) -> None:
    model = _rated_model()
    source = _bytes(model)
    op = _property(model, expected="REI 60")
    result = apply(source, op)

    assert (
        result.diff
        == preview(source, op)
        == FieldDiff(op.step_id, op.global_id, f"property:{COLUMN_PSET}.FireRating", "REI 60", "REI 120")
    )
    assert result.schema_name == "IFC4"
    assert source == _bytes(model)
    assert result.new_bytes != source
    before = _extract(tmp_path / "before.ifc", source)
    after = _extract(tmp_path / "after.ifc", result.new_bytes)
    assert tuple(e for e in after if e.name in ("C2", "C3", "C4")) == tuple(
        e for e in before if e.name in ("C2", "C3", "C4")
    )
    column = next(e for e in after if e.step_id == op.step_id)
    assert PropertyValue(pset=COLUMN_PSET, name="FireRating", value="REI 120") in column.properties


@pytest.mark.parametrize("writer", [preview, apply])
def test_set_property_precondition_mismatch_rejected(writer) -> None:
    model = _rated_model()
    with pytest.raises(PreconditionError, match=r"expected 'REI 90'.*found 'REI 60'"):
        writer(_bytes(model), _property(model, expected="REI 90"))


@pytest.mark.parametrize("state", ["absent_property", "unset_property", "absent_pset"])
def test_set_property_absent_precondition(state: str) -> None:
    model = build(CLEAN)
    pset_name = COLUMN_PSET
    if state == "unset_property":
        prop = model.create_entity("IfcPropertySingleValue", Name="FireRating")
        pset = _column_pset(model, "C1")
        pset.HasProperties = (*pset.HasProperties, prop)
    if state == "absent_pset":
        pset_name = "Custom_Pset"
    source = _bytes(model)

    with pytest.raises(PreconditionError, match="expected 'x'.*found None"):
        apply(source, _property(model, expected="x", pset=pset_name))

    result = apply(source, _property(model, pset=pset_name))
    updated = ifcopenshell.file.from_string(result.new_bytes.decode())
    assert result.diff.before is None
    assert result.diff.after == "REI 120"
    assert ifcopenshell.util.element.get_psets(_element(updated, "C1"))[pset_name]["FireRating"] == "REI 120"


@pytest.mark.parametrize("shared_relation", [True, False])
def test_shared_pset_copy_on_write(tmp_path: Path, shared_relation: bool) -> None:
    model = _rated_model()
    sibling = _element(model, "C2")
    pset_api.remove_pset(model, product=sibling, pset=_column_pset(model, "C2"))
    shared = _column_pset(model, "C1")
    if shared_relation:
        pset_api.assign_pset(model, products=[sibling], pset=shared)
    else:
        model.create_entity(
            "IfcRelDefinesByProperties",
            GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=[sibling],
            RelatingPropertyDefinition=shared,
        )
    source = _bytes(model)
    sibling_steps = [(entity.id(), str(entity)) for entity in [sibling, shared, *shared.HasProperties]]

    result = apply(source, _property(model, expected="REI 60"))
    after = ifcopenshell.file.from_string(result.new_bytes.decode())
    assert _column_pset(after, "C1") != _column_pset(after, "C2")
    assert all(str(after.by_id(step_id)) == original for step_id, original in sibling_steps)
    _assert_property_roundtrip(tmp_path, source, result.new_bytes, _element(model, "C1").id())


def _assert_property_roundtrip(tmp_path: Path, source: bytes, output: bytes, target_id: int) -> None:
    before = _extract(tmp_path / "before.ifc", source)
    after = _extract(tmp_path / "after.ifc", output)
    expected = []
    for element in before:
        if element.step_id == target_id:
            props = tuple(
                prop.model_copy(update={"value": "REI 120"})
                if (prop.pset, prop.name) == (COLUMN_PSET, "FireRating")
                else prop
                for prop in element.properties
            )
            expected.append(element.model_copy(update={"properties": props}))
        else:
            expected.append(element)
    assert after == tuple(expected)


def test_duplicate_guid_selected_by_step_id(tmp_path: Path) -> None:
    model = build(SPECS["duplicate_guid"])
    first, target = _element(model, "W1"), _element(model, "W2")
    assert first.GlobalId == target.GlobalId
    source = _bytes(model)
    op = _property(
        model, step_id=target.id(), global_id=target.GlobalId, pset="Pset_WallCommon", expected="REI60"
    )

    result = apply(source, op)
    before = {e.step_id: e for e in _extract(tmp_path / "before.ifc", source)}
    after = {e.step_id: e for e in _extract(tmp_path / "after.ifc", result.new_bytes)}
    assert after[first.id()] == before[first.id()]
    assert PropertyValue(pset=op.pset, name=op.name, value=op.value) in after[target.id()].properties
    assert result.diff.step_id == target.id()


def test_set_classification_adds_and_replaces(tmp_path: Path) -> None:
    model = build(CLEAN)
    first = _classification(model, system="Fixture system", expected=None)
    source = _bytes(model)

    added = apply(source, first)
    assert (
        added.diff
        == preview(source, first)
        == FieldDiff(first.step_id, first.global_id, "classification:Fixture system", None, NEW_CODE)
    )
    assert ClassificationRef(system=first.system, identification=NEW_CODE, name=first.name) in next(
        e.classifications
        for e in _extract(tmp_path / "added.ifc", added.new_bytes)
        if e.step_id == first.step_id
    )
    later = _classification(
        model, system=first.system, identification="C-2", expected=NEW_CODE, name="Updated"
    )
    replaced = apply(added.new_bytes, later)
    assert (
        replaced.diff
        == preview(added.new_bytes, later)
        == FieldDiff(first.step_id, first.global_id, "classification:Fixture system", NEW_CODE, "C-2")
    )
    target = next(
        e for e in _extract(tmp_path / "replaced.ifc", replaced.new_bytes) if e.step_id == first.step_id
    )
    assert target.classifications == (
        ClassificationRef(system=SYSTEM, identification=COLUMN_CODE, name="Column"),
        ClassificationRef(system=first.system, identification="C-2", name="Updated"),
    )
    with pytest.raises(PreconditionError, match=rf"expected '{NEW_CODE}'.*found 'C-2'"):
        apply(replaced.new_bytes, later)


@pytest.mark.parametrize("shared_relation", [True, False])
def test_shared_classification_copy_on_write(tmp_path: Path, shared_relation: bool) -> None:
    model = build(CLEAN)
    target = _element(model, "C1")
    relation = next(rel for rel in target.HasAssociations if rel.is_a("IfcRelAssociatesClassification"))
    reference = relation.RelatingClassification
    assert {e.Name for e in relation.RelatedObjects} == {"C1", "C2", "C3", "C4"}
    if not shared_relation:
        relation.RelatedObjects = tuple(e for e in relation.RelatedObjects if e != target)
        model.create_entity(
            "IfcRelAssociatesClassification",
            GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=[target],
            RelatingClassification=reference,
        )
    source = _bytes(model)
    sibling_steps = [(e.id(), str(e)) for e in relation.RelatedObjects if e != target]

    op = _classification(model, expected=COLUMN_CODE)
    result = apply(source, op)
    updated = ifcopenshell.file.from_string(result.new_bytes.decode())
    assert str(updated.by_id(reference.id())) == str(reference)
    assert all(str(updated.by_id(step_id)) == original for step_id, original in sibling_steps)
    before = _extract(tmp_path / "before.ifc", source)
    after = _extract(tmp_path / "after.ifc", result.new_bytes)
    replacement = ClassificationRef(system=SYSTEM, identification=NEW_CODE, name=op.name)
    assert after == tuple(
        e.model_copy(update={"classifications": (replacement,)}) if e.step_id == target.id() else e
        for e in before
    )


def test_classification_code_collision_is_scoped_to_system() -> None:
    model = build(CLEAN)
    first = _element(model, "C1")
    other = classification_api.add_classification(model, classification="Fixture system")
    result = apply(
        _bytes(model), _classification(model, system=other.Name, identification=COLUMN_CODE, expected=None)
    )
    updated = ifcopenshell.file.from_string(result.new_bytes.decode())
    refs = classification_util.get_references(updated.by_id(first.id()))
    assert {(r.ReferencedSource.Name, r.Identification, r.Name) for r in refs} == {
        (SYSTEM, COLUMN_CODE, "Column"),
        (other.Name, COLUMN_CODE, "Replacement column class"),
    }


def test_classification_replacement_preserves_omitted_name() -> None:
    model = build(CLEAN)
    op = _classification(model, expected=COLUMN_CODE, name=None)
    updated = ifcopenshell.file.from_string(apply(_bytes(model), op).new_bytes.decode())
    (reference,) = classification_util.get_references(updated.by_id(op.step_id))
    assert (reference.Identification, reference.Name) == (NEW_CODE, "Column")


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4X3"])
def test_non_ifc4_rejected(schema: str) -> None:
    with pytest.raises(UnsupportedEdit, match=schema):
        apply(_bytes(ifcopenshell.file(schema=schema)), _property(build(CLEAN)))


def test_roundtrip_preserves_unrelated_elements(tmp_path: Path) -> None:
    model = _rated_model()
    source = _bytes(model)
    op = _property(model, expected="REI 60")
    _assert_property_roundtrip(tmp_path, source, apply(source, op).new_bytes, op.step_id)


@pytest.mark.parametrize("ifc_type, old, new", [("IfcLengthMeasure", 1.25, 2.5), ("IfcInteger", 1, 2)])
def test_preserves_existing_ifc_nominal_type_and_unit(ifc_type: str, old: float, new: float) -> None:
    model = build(CLEAN)
    pset = _column_pset(model, "C1")
    sibling = _column_pset(model, "C2")
    unit = model.by_type("IfcProject")[0].UnitsInContext.Units[0]
    prop = model.create_entity(
        "IfcPropertySingleValue",
        Name="Size",
        Description="Keep me",
        NominalValue=model.create_entity(ifc_type, old),
        Unit=unit,
    )
    pset.HasProperties = (prop, *pset.HasProperties)
    sibling.HasProperties = (*sibling.HasProperties, prop)
    source = _bytes(model)

    op = _property(model, name="Size", value=new, expected=old)
    result = apply(source, op)
    after = ifcopenshell.file.from_string(result.new_bytes.decode())
    updated = _column_pset(after, "C1").HasProperties[0]
    assert (updated.Description, updated.Unit.id()) == (prop.Description, unit.id())
    assert updated.NominalValue.is_a() == ifc_type
    assert updated.NominalValue.wrappedValue == new
    assert str(after.by_id(prop.id())) == str(prop)
    assert preview(source, op) == result.diff


def test_rejects_non_integral_value_for_existing_ifc_integer() -> None:
    model = build(CLEAN)
    pset = _column_pset(model, "C1")
    pset_api.edit_pset(model, pset=pset, properties={"Count": model.createIfcInteger(3)})

    with pytest.raises(UnsupportedEdit, match="IfcInteger"):
        preview(_bytes(model), _property(model, name="Count", expected=3, value=3.5))


def test_rejects_edit_that_would_detach_a_pset_template() -> None:
    model = _rated_model()
    pset = _column_pset(model, "C1")
    template = model.create_entity("IfcPropertySetTemplate", GlobalId=ifcopenshell.guid.new(), Name=pset.Name)
    model.create_entity(
        "IfcRelDefinesByTemplate",
        GlobalId=ifcopenshell.guid.new(),
        RelatedPropertySets=[pset],
        RelatingTemplate=template,
    )

    with pytest.raises(UnsupportedEdit, match="IfcRelDefinesByTemplate"):
        apply(_bytes(model), _property(model, expected="REI 60"))


def test_unchanged_classification_keeps_shared_reference() -> None:
    model = build(CLEAN)
    source = _bytes(model)
    op = _classification(model, expected=COLUMN_CODE, identification=COLUMN_CODE, name=None)
    result = apply(source, op)
    assert result.diff.before == result.diff.after == COLUMN_CODE
    assert result.new_bytes == source


@pytest.mark.parametrize(
    "case", ["duplicate_property", "duplicate_pset", "inherited_pset", "enumerated", "boolean"]
)
def test_unsupported_property_shape_is_rejected(case: str) -> None:
    model = _rated_model()
    element = _element(model, "C1")
    pset = _column_pset(model, "C1")
    if case == "duplicate_property":
        pset.HasProperties = (
            *pset.HasProperties,
            model.create_entity("IfcPropertySingleValue", Name="FireRating"),
        )
    elif case == "duplicate_pset":
        duplicate = model.create_entity(
            "IfcPropertySet",
            GlobalId=ifcopenshell.guid.new(),
            Name=pset.Name,
            HasProperties=pset.HasProperties,
        )
        pset_api.assign_pset(model, products=[element], pset=duplicate)
    elif case == "inherited_pset":
        element_type = model.create_entity(
            "IfcColumnType", GlobalId=ifcopenshell.guid.new(), PredefinedType="COLUMN"
        )
        type_api.assign_type(model, related_objects=[element], relating_type=element_type)
        pset_api.assign_pset(model, products=[element_type], pset=pset)
    elif case == "enumerated":
        pset.HasProperties = (model.create_entity("IfcPropertyEnumeratedValue", Name="FireRating"),)
    else:
        pset_api.edit_pset(model, pset=pset, properties={"FireRating": model.createIfcBoolean(True)})
    with pytest.raises(UnsupportedEdit):
        preview(_bytes(model), _property(model, expected="REI 60"))


def test_ambiguous_classification_is_rejected() -> None:
    model = build(CLEAN)
    classification_api.add_reference(
        model,
        products=[_element(model, "C1")],
        identification="duplicate",
        classification=model.by_type("IfcClassification")[0],
    )
    with pytest.raises(UnsupportedEdit, match=SYSTEM):
        preview(_bytes(model), _classification(model, expected=COLUMN_CODE))


def test_missing_or_non_element_target_is_rejected() -> None:
    model = build(CLEAN)
    for step_id in (1_000_000, model.by_type("IfcProject")[0].id()):
        with pytest.raises(PreconditionError, match=str(step_id)):
            apply(_bytes(model), _property(model, step_id=step_id))


def test_global_id_is_provenance_only() -> None:
    model = build(CLEAN)
    op = _property(model, global_id="stale-or-untrusted")
    assert preview(_bytes(model), op).global_id == _element(model, "C1").GlobalId


def test_operation_schema_is_discriminated_strict_and_frozen() -> None:
    op = _property(build(CLEAN))
    adapter = TypeAdapter(Operation)
    payload = op.model_dump()
    assert adapter.validate_python(payload) == op
    with pytest.raises(ValidationError, match="frozen"):
        op.value = "new"
    for invalid in ({"value": True}, {"value": float("inf")}, {"expected": False}, {"unexpected": "x"}):
        with pytest.raises(ValidationError):
            adapter.validate_python(payload | invalid)


def test_global_id_must_match_step_id() -> None:
    source = build(CLEAN).to_string().encode()
    model = ifcopenshell.file.from_string(source.decode())
    with pytest.raises(PreconditionError, match="not 0000000000000000000000"):
        preview(source, _property(model, expected="REI60", global_id="0000000000000000000000"))
