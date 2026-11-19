"""Apply one typed operation to a transient IFC4 model."""

from __future__ import annotations

from dataclasses import dataclass

import ifcopenshell
import ifcopenshell.api.classification as classification_api
import ifcopenshell.api.pset as pset_api
import ifcopenshell.guid
import ifcopenshell.util.classification as classification_util
import ifcopenshell.util.element as element_util
import ifcopenshell.util.pset as pset_util
from ifcopenshell import entity_instance

from axiom.edit.operations import Operation, SetClassification, SetProperty
from axiom.extract.snapshot import Scalar


@dataclass(frozen=True)
class FieldDiff:
    step_id: int
    global_id: str
    path: str
    before: Scalar
    after: Scalar


@dataclass(frozen=True)
class EditResult:
    new_bytes: bytes
    diff: FieldDiff
    schema_name: str


class PreconditionError(ValueError):
    """The target or its expected value did not match the IFC."""


class UnsupportedEdit(ValueError):
    """The source or field is outside the supported writer subset."""


def preview(source: bytes, op: Operation) -> FieldDiff:
    _, diff = _edit(source, op)
    return diff


def apply(source: bytes, op: Operation) -> EditResult:
    model, diff = _edit(source, op)
    return EditResult(model.to_string().encode(), diff, model.schema)


def _edit(source: bytes, op: Operation) -> tuple[ifcopenshell.file, FieldDiff]:
    try:
        model = ifcopenshell.file.from_string(source.decode())
        schema = model.schema
    except (UnicodeError, RuntimeError) as exc:
        raise UnsupportedEdit("Source must be UTF-8 IFC STEP bytes") from exc
    if schema != "IFC4":
        raise UnsupportedEdit(f"Expected IFC4, found {schema}")

    try:
        element = model.by_id(op.step_id)
    except (RuntimeError, OverflowError) as exc:
        raise PreconditionError(f"No IfcElement at STEP #{op.step_id}") from exc
    if element is None or not element.is_a("IfcElement"):
        raise PreconditionError(f"No IfcElement at STEP #{op.step_id}")
    if (
        element.GlobalId != op.global_id
    ):  # the reviewer saw this GlobalId; a moved STEP id must not edit another element
        raise PreconditionError(f"STEP #{op.step_id} is {element.GlobalId}, not {op.global_id}")

    if isinstance(op, SetProperty):
        path = f"property:{op.pset}.{op.name}"
        before, after = _set_property(model, element, op, path)
    else:
        path = f"classification:{op.system}"
        before, after = _set_classification(model, element, op, path)
    return model, FieldDiff(element.id(), element.GlobalId, path, before, after)


def _expect(path: str, expected: Scalar, current: Scalar) -> None:
    if current != expected:
        raise PreconditionError(f"{path}: expected {expected!r}, found {current!r}")


def _check_text(path: str, *values: str | None) -> None:
    for value in values:
        if value is not None:
            try:
                encoded = value.encode()
            except UnicodeError as exc:
                raise UnsupportedEdit(f"{path}: IFC strings must be valid UTF-8") from exc
            if b"\x00" in encoded:
                raise UnsupportedEdit(f"{path}: IFC strings cannot contain a null character")


def _isolate_definition(
    model: ifcopenshell.file,
    element: entity_instance,
    relation: entity_instance,
    attribute: str,
) -> entity_instance:
    definition = getattr(relation, attribute)
    others = tuple(obj for obj in relation.RelatedObjects if obj != element)
    if not others and model.get_total_inverses(definition) == 1:
        return definition

    if definition.is_a("IfcPropertySet"):
        for inverse in model.get_inverse(definition):
            if not (inverse.is_a("IfcRelDefinesByProperties") or inverse.is_a("IfcTypeObject")):
                raise UnsupportedEdit(
                    f"Cannot split property set #{definition.id()} linked by {inverse.is_a()}"
                )

    if others:
        if model.get_total_inverses(relation):
            raise UnsupportedEdit(f"Cannot split referenced relationship #{relation.id()}")
        # Keep the original relation and definition on the siblings.
        isolated_relation = element_util.copy(model, relation)
        isolated_relation.RelatedObjects = (element,)
        relation.RelatedObjects = others
        relation = isolated_relation
    isolated_definition = element_util.copy(model, definition)
    setattr(relation, attribute, isolated_definition)
    return isolated_definition


def _pset_relation(element: entity_instance, name: str, path: str) -> entity_instance | None:
    element_type = element_util.get_type(element)
    if element_type and name in element_util.get_psets(element_type, psets_only=True):
        raise UnsupportedEdit(f"{path}: inherited property set")

    matches = []
    for relation in element.IsDefinedBy:
        definition = relation.RelatingPropertyDefinition
        if definition.is_a("IfcPropertySetDefinitionSet"):
            if any(member.Name == name for member in definition.wrappedValue):
                raise UnsupportedEdit(f"{path}: grouped property set definitions")
        elif (definition.is_a("IfcPropertySet") or definition.is_a("IfcPreDefinedPropertySet")) and (
            definition.Name == name
        ):
            matches.append(relation)
    if len(matches) > 1:
        raise UnsupportedEdit(f"{path}: multiple matching property sets")
    if matches and not matches[0].RelatingPropertyDefinition.is_a("IfcPropertySet"):
        raise UnsupportedEdit(f"{path}: predefined property set")
    return matches[0] if matches else None


def _property(pset: entity_instance | None, name: str, path: str) -> entity_instance | None:
    matches = [prop for prop in (pset.HasProperties or ()) if prop.Name == name] if pset else []
    if len(matches) > 1:
        raise UnsupportedEdit(f"{path}: multiple matching properties")
    if matches and not matches[0].is_a("IfcPropertySingleValue"):
        raise UnsupportedEdit(f"{path}: expected IfcPropertySingleValue")
    return matches[0] if matches else None


def _nominal_type(model: ifcopenshell.file, prop: entity_instance | None, op: SetProperty, path: str) -> str:
    if prop is not None and prop.NominalValue is not None:
        return prop.NominalValue.is_a()

    pset_template = pset_util.get_template(model.schema_identifier).get_by_name(op.pset)
    if pset_template:
        for template in pset_template.HasPropertyTemplates:
            if template.Name == op.name:
                if template.TemplateType != "P_SINGLEVALUE":
                    raise UnsupportedEdit(f"{path}: template is not single-value")
                return template.PrimaryMeasureType or "IfcLabel"
    return "IfcLabel" if isinstance(op.value, str) else "IfcReal"


def _nominal_value(
    model: ifcopenshell.file, prop: entity_instance | None, op: SetProperty, path: str
) -> entity_instance:
    nominal_type = _nominal_type(model, prop, op, path)
    nominal = model.create_entity(nominal_type)
    kind = nominal.attribute_type(0)
    value = op.value
    if kind == "INT" and isinstance(value, float) and value.is_integer():
        value = int(value)
    valid = (
        (kind == "STRING" and isinstance(value, str))
        or (kind == "DOUBLE" and isinstance(value, float))
        or (kind == "INT" and isinstance(value, int))
    )
    message = f"{path}: value {op.value!r} cannot be represented as {nominal_type}"
    if not valid:
        raise UnsupportedEdit(message)
    try:
        nominal[0] = value
        if nominal.wrappedValue == op.value:
            return nominal
    except (TypeError, ValueError, RuntimeError, OverflowError) as exc:
        raise UnsupportedEdit(message) from exc
    raise UnsupportedEdit(message)


def _set_property(
    model: ifcopenshell.file, element: entity_instance, op: SetProperty, path: str
) -> tuple[Scalar, Scalar]:
    _check_text(path, op.pset, op.name, op.value if isinstance(op.value, str) else None)
    if not op.pset or not op.name or op.name == "id":
        raise UnsupportedEdit(f"{path}: invalid property set or property name")

    relation = _pset_relation(element, op.pset, path)
    pset = relation.RelatingPropertyDefinition if relation is not None else None
    prop = _property(pset, op.name, path)
    current = element_util.get_psets(element, psets_only=True).get(op.pset, {}).get(op.name)
    if current is not None and type(current) not in (str, float, int):
        raise UnsupportedEdit(f"{path}: current value is not a string or number")
    _expect(path, op.expected, current)
    nominal = _nominal_value(model, prop, op, path)
    after = nominal.wrappedValue
    if current == after:
        return current, after

    if relation is not None:
        pset = _isolate_definition(model, element, relation, "RelatingPropertyDefinition")
    else:
        pset = pset_api.add_pset(model, product=element, name=op.pset)
    if prop is not None and model.get_total_inverses(prop) > 1:
        # Retain the original position, description, and unit of the shared property.
        original = prop
        prop = element_util.copy(model, original)
        pset.HasProperties = tuple(prop if entry == original else entry for entry in pset.HasProperties)
    pset_api.edit_pset(model, pset=pset, properties={op.name: nominal})
    return current, after


def _classification_relation(
    element: entity_instance, system: entity_instance, path: str
) -> entity_instance | None:
    try:
        references = [
            ref
            for ref in classification_util.get_references(element)
            if classification_util.get_classification(ref) == system
        ]
    except RecursionError as exc:
        raise UnsupportedEdit(f"{path}: cyclic classification reference") from exc
    if not references:
        return None
    reference = references[0]
    if (
        len(references) != 1
        or not reference.is_a("IfcClassificationReference")
        or not reference.Identification
    ):
        raise UnsupportedEdit(f"{path}: expected one identified classification reference")
    relations = [
        relation
        for relation in element.HasAssociations
        if relation.is_a("IfcRelAssociatesClassification") and relation.RelatingClassification == reference
    ]
    if len(relations) != 1:
        raise UnsupportedEdit(f"{path}: inherited or multiply associated classification")
    return relations[0]


def _add_classification_reference(
    model: ifcopenshell.file, element: entity_instance, system: entity_instance, op: SetClassification
) -> None:
    if any(ref.Identification == op.identification for ref in model.by_type("IfcClassificationReference")):
        # The pinned API reuses codes across systems and ignores the supplied name on reuse.
        reference = model.create_entity(
            "IfcClassificationReference",
            Identification=op.identification,
            Name=op.name,
            ReferencedSource=system,
        )
        model.create_entity(
            "IfcRelAssociatesClassification",
            GlobalId=ifcopenshell.guid.new(),
            RelatedObjects=(element,),
            RelatingClassification=reference,
        )
    else:
        classification_api.add_reference(
            model, products=[element], classification=system, identification=op.identification, name=op.name
        )


def _set_classification(
    model: ifcopenshell.file, element: entity_instance, op: SetClassification, path: str
) -> tuple[str | None, str]:
    _check_text(path, op.system, op.identification, op.name)
    if not op.system or not op.identification:
        raise UnsupportedEdit(f"{path}: system and identification must be non-empty")
    systems = [system for system in model.by_type("IfcClassification") if system.Name == op.system]
    if len(systems) > 1:
        raise UnsupportedEdit(f"{path}: multiple matching classification systems")
    system = systems[0] if systems else None
    relation = _classification_relation(element, system, path) if system is not None else None
    current = relation.RelatingClassification.Identification if relation is not None else None
    _expect(path, op.expected_identification, current)

    if relation is not None:
        reference = relation.RelatingClassification
        if current == op.identification and (op.name is None or op.name == reference.Name):
            return current, op.identification
        reference = _isolate_definition(model, element, relation, "RelatingClassification")
        attributes = {"Identification": op.identification}
        if op.name is not None:
            attributes["Name"] = op.name
        classification_api.edit_reference(model, reference=reference, attributes=attributes)
    else:
        if system is None:
            if len(model.by_type("IfcProject")) != 1:
                raise UnsupportedEdit(f"{path}: adding a classification system requires one IfcProject")
            system = classification_api.add_classification(model, classification=op.system)
        _add_classification_reference(model, element, system, op)
    return current, op.identification
