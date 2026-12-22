"""Property and quantity set checks from the pinned buildingSMART features (MIT)."""

from __future__ import annotations

import csv
import logging
import re
from ast import literal_eval
from collections.abc import Iterable
from functools import cache, partial
from importlib.resources import files
from typing import NotRequired, TypedDict

from ifcopenshell import entity_instance, file
from ifcopenshell.util.element import get_type

from axiom.findings import Category, CheckStatus
from axiom.rules.bsi import PASS, _Check, _fail, _get, _has_entity, _is, _meta, _schema
from axiom.rules.engine import CheckResult, RuleMeta

log = logging.getLogger(__name__)

_PSET_SCHEMAS = frozenset({"IFC2X3", "IFC4", "IFC4X3"})
_QTO_SCHEMAS = frozenset({"IFC4", "IFC4X3"})
_PSET_PREFIX = re.compile(r"^[Pp][Ss][Ee][Tt]")
# Type roots are named differently, and IFC2X3 door and window styles derive from IfcTypeProduct.
_TYPE_ALIASES = {
    "IfcProduct": ("IfcTypeProduct",),
    "IfcObject": ("IfcTypeObject",),
    "IfcElement": ("IfcDoorStyle", "IfcWindowStyle"),
    "IfcBuildingElement": ("IfcDoorStyle", "IfcWindowStyle"),
}
_TYPE_EXCLUDED = {
    "PSET_OCCURRENCEDRIVEN": "IfcObject",
    "PSET_PERFORMANCEDRIVEN": "IfcPerformanceHistory",
    "QTO_OCCURRENCEDRIVEN": "IfcObject",
}


class _DataType(TypedDict):
    instance: str
    values: NotRequired[list[object]]


class _Member(TypedDict):
    property_name: str
    property_type: str | None
    data_type: NotRequired[_DataType | None]


@cache
def _definitions(schema: str, table: str) -> dict[str, dict[str, str]]:
    resource = files("axiom.rules").joinpath("data", "bsi", schema, f"{table}_definitions.csv")
    with resource.open("r", encoding="utf-8", newline="") as stream:
        return {row["Name"]: row for row in csv.DictReader(stream)}


@cache
def _members(schema: str, name: str, raw: str) -> dict[str, _Member] | None:
    try:
        definitions: list[_Member] = literal_eval(raw or "[]")
    except (SyntaxError, ValueError):
        log.error("Malformed pinned buildingSMART definition for %s in %s", name, schema)
        return None
    return {entry["property_name"]: entry for entry in definitions}


@cache
def _applicability(entities: str, type_value: str) -> tuple[tuple[str, str | None], ...]:
    _, _, ifc2x3_type = type_value.partition(".PredefinedType=")
    result = []
    for entry in literal_eval(entities or "[]"):
        cls, _, predefined = entry.partition("/")
        result.append((cls, (ifc2x3_type or predefined).upper() or None))
    return tuple(result)


def _owners(inst: entity_instance) -> Iterable[entity_instance]:
    # IFC2X3 uses PropertyDefinitionOf where IFC4+ uses DefinesOccurrence.
    relations = _get(inst, "PropertyDefinitionOf") or _get(inst, "DefinesOccurrence") or ()
    for relation in relations:
        yield from (obj for obj in (_get(relation, "RelatedObjects") or ()) if obj is not None)
    yield from (obj for obj in (_get(inst, "DefinesType") or ()) if obj is not None)


def _predefined_type(owner: entity_instance) -> str | None:
    # The upstream step checks the occurrence first, then falls back to the assigned type.
    if not owner.is_a("IfcTypeObject") and (value := _get(owner, "PredefinedType")):
        return _get(owner, "ObjectType") if value == "USERDEFINED" else value
    type_obj = get_type(owner)
    value = _get(type_obj, "PredefinedType")
    return _get(type_obj, "ElementType") if value == "USERDEFINED" else value


def _attachment_checks(inst: entity_instance, definition: dict[str, str]) -> Iterable[CheckResult]:
    template = definition.get("template_type", "")
    applicability = _applicability(definition["applicable_entities"], definition["applicable_type_value"])
    for owner in dict.fromkeys(_owners(inst)):
        typed = owner.is_a("IfcTypeObject")
        cls = owner.is_a()
        key = f"attachment:{_get(owner, 'GlobalId') or owner.id()}"
        expected = (
            _TYPE_EXCLUDED.get(template)
            if typed
            else ("IfcTypeObject" if template == "PSET_TYPEDRIVENONLY" else None)
        )
        if expected:
            yield _fail(f"{key}:template", expected, cls, "Set assigned against its template type")
        matches = {
            predefined
            for allowed, predefined in applicability
            if _is(owner, allowed)
            or (
                typed
                and any(
                    _is(owner, name)
                    for name in (f"{allowed}Type", f"{allowed}Style", *_TYPE_ALIASES.get(allowed, ()))
                )
            )
        }
        if not matches:
            yield _fail(
                f"{key}:entity",
                ", ".join(sorted({c for c, _ in applicability})),
                cls,
                "Set assigned to an inapplicable IFC entity",
            )
        elif None not in matches:
            observed = (_predefined_type(owner) or "").upper()
            if observed not in matches:
                yield _fail(
                    f"{key}:predefined_type",
                    ", ".join(sorted(t for t in matches if t)),
                    observed or "unset",
                    "Set assigned to an inapplicable predefined type",
                )


def _value_checks(member: entity_instance, key: str, data: _DataType) -> Iterable[CheckResult]:
    if member.is_a("IfcPropertySingleValue"):
        value = _get(member, "NominalValue")
        if not (expected := (data.get("instance") or "").strip()):  # the bSI step raises here (None.strip())
            # no data type is defined, so no value-type requirement applies; an error here left the gate
            # undecided on every IFC4 export carrying Pset_*.Reference (pilot e2e 2026-12-02, 45 on Revit ARC)
            yield CheckResult(
                CheckStatus.NOT_APPLICABLE,
                f"{key}:definition",
                message="bSI definition sets no data type for this property; value type not checked",
            )
            return
        if value is not None and not _is(value, expected):
            yield _fail(f"{key}:value", expected, value.is_a(), "Invalid property value type")
    elif member.is_a("IfcPropertyEnumeratedValue"):
        allowed = data.get("values", [])
        for index, value in enumerate(_get(member, "EnumerationValues") or ()):
            actual = _get(value, "wrappedValue")
            if value is not None and actual not in allowed:
                yield _fail(f"{key}:value:{index}", str(allowed), str(actual), "Invalid enumeration value")


def _member_checks(
    inst: entity_instance, members: dict[str, _Member], attr: str, *, quantity: bool
) -> Iterable[CheckResult]:
    for member in _get(inst, attr) or ():
        if member is None:
            continue
        name = _get(member, "Name")
        key = f"member:{name}"
        if name not in members:
            yield _fail(
                f"{key}:name",
                "A member in the standard set definition",
                str(name),
                "Unknown property or quantity name",
            )
            continue
        entry = members[name]
        expected = entry["property_type"]
        if expected and not _is(member, expected):
            yield _fail(f"{key}:class", expected, member.is_a(), "Invalid property or quantity entity type")
        elif not quantity and (data := entry.get("data_type")):
            yield from _value_checks(member, key, data)


def _standard_checks(
    inst: entity_instance, name: str, schema: str, table: dict[str, dict[str, str]], *, quantity: bool
) -> Iterable[CheckResult]:
    if (definition := table.get(name)) is None:
        yield _fail(
            "set:name",
            "A set name in the schema's standard definitions",
            name,
            "Unknown standard property or quantity set",
        )
    else:
        yield from _attachment_checks(inst, definition)
        members = _members(schema, name, definition["property_definitions"])
        if members is None:
            yield CheckResult(
                CheckStatus.ERROR, "set:definition", message=f"Malformed bSI definition for {name}"
            )
        else:
            attr = "Quantities" if quantity else "HasProperties"
            yield from _member_checks(inst, members, attr, quantity=quantity)
    if quantity and (method := _get(inst, "MethodOfMeasurement")) != "BaseQuantities":
        yield _fail(
            "set:method", "BaseQuantities", str(method), "Invalid standard quantity measurement method"
        )


def _standard_sets(model: file, *, quantity: bool) -> Iterable[tuple[entity_instance, CheckResult]]:
    schema = _schema(model)
    entity, prefix, table = (
        ("IfcElementQuantity", "Qto_", "qto") if quantity else ("IfcPropertySet", "Pset_", "pset")
    )
    if schema not in (_QTO_SCHEMAS if quantity else _PSET_SCHEMAS) or not _has_entity(model, entity):
        return
    for inst in model.by_type(entity):
        if (name := _get(inst, "Name")) and name.startswith(prefix):
            results = tuple(
                _standard_checks(inst, name, schema, _definitions(schema, table), quantity=quantity)
            )
            yield from ((inst, result) for result in results or (PASS,))


def _custom_sets(model: file) -> Iterable[tuple[entity_instance, CheckResult]]:
    if _schema(model) not in _PSET_SCHEMAS or not _has_entity(model, "IfcPropertySet"):
        return
    for inst in model.by_type("IfcPropertySet"):
        name = _get(inst, "Name")
        if name is None or name.startswith("Pset_"):
            continue
        if _PSET_PREFIX.match(name):
            yield (
                inst,
                _fail(
                    "set:prefix",
                    "A name without the reserved Pset prefix",
                    name,
                    "Custom property set uses the reserved Pset prefix",
                    warning=True,
                ),
            )
        else:
            yield inst, PASS


BSI_PSET_RULES: tuple[tuple[RuleMeta, _Check], ...] = (
    (
        _meta(
            "PSE001",
            "PSE/PSE001_Standard-properties-and-property-sets-validation.feature",
            "Standard properties and property sets validation",
            "Check standard property set names, placement, member names, IFC classes and values.",
            category=Category.METADATA,
        ),
        partial(_standard_sets, quantity=False),
    ),
    (
        _meta(
            "PSE002",
            "PSE/PSE002_Custom-properties-and-property-sets-validation.feature",
            "Custom properties and property sets validation",
            "Custom property sets avoid all case variants of the reserved Pset prefix.",
            category=Category.METADATA,
            warning=True,
        ),
        _custom_sets,
    ),
    (
        _meta(
            "QTY001",
            "QTY/QTY001_Standard-quantities-and-quantity-sets-validation.feature",
            "Standard quantities and quantity sets validation",
            "Check standard quantity set names, placement, member names, IFC classes and measurement method.",
            category=Category.QUANTITY,
        ),
        partial(_standard_sets, quantity=True),
    ),
)
