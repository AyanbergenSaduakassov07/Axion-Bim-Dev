"""buildingSMART validation rules (S2), ported from buildingSMART/ifc-gherkin-rules (MIT).

Each rule implements only what its .feature file states, at the pinned commit. They read the IFC file
(relationships and non-element IfcRoot entities are not in the snapshot), so they run next to the IDS and
schema layers, not in the snapshot rule registry. Not ported (see docs/standards/plan.md S2 note):
PJS000 (activation scenario, no checkable statement), SPS004 and SPS006 (@disabled upstream).
SPS002 spatial classes without a table row are NOT_APPLICABLE.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.util.unit

from axiom.findings import Category, CheckStatus, Finding, Severity, identity_key
from axiom.rules.anchor import Anchors
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, Rule, RuleMeta, Scope, ruleset_version
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

PINNED_SHA = "981a20665ea362847b6e8c68d38038a32daef5ae"
_BASE = f"https://github.com/buildingSMART/ifc-gherkin-rules/blob/{PINNED_SHA}/features/rules"
PASS = CheckResult(CheckStatus.PASS)

# the feature's character set string also contains ",", which is sentence punctuation, not an encoding char
GUID_CHARS = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$")
GUID_LENGTH = 22
GUID_FIRST = frozenset("0123")

# features/resources/valid_ConversionBasedUnits.csv: lower-case name -> (UnitType, factor, SI prefix, SI name)
CONVERSION_TABLE = {
    "inch": ("LENGTHUNIT", 25.4, "MILLI", "METRE"),
    "foot": ("LENGTHUNIT", 304.8, "MILLI", "METRE"),
    "us survey foot": ("LENGTHUNIT", 304.80060960122, "MILLI", "METRE"),
    "yard": ("LENGTHUNIT", 914.4, "MILLI", "METRE"),
    "mile": ("LENGTHUNIT", 1609.344, None, "METRE"),
    "square inch": ("AREAUNIT", 0.00064516, None, "SQUARE_METRE"),
    "square foot": ("AREAUNIT", 0.09290304, None, "SQUARE_METRE"),
    "square yard": ("AREAUNIT", 0.83612736, None, "SQUARE_METRE"),
    "acre": ("AREAUNIT", 4046.873, None, "SQUARE_METRE"),
    "square mile": ("AREAUNIT", 2589988.0, None, "SQUARE_METRE"),
    "cubic inch": ("VOLUMEUNIT", 0.00001638706, None, "CUBIC_METRE"),
    "cubic foot": ("VOLUMEUNIT", 0.028316846592, None, "CUBIC_METRE"),
    "cubic yard": ("VOLUMEUNIT", 0.7645549, None, "CUBIC_METRE"),
    "litre": ("VOLUMEUNIT", 0.001, None, "CUBIC_METRE"),
    "fluid ounce uk": ("VOLUMEUNIT", 0.0000284130625, None, "CUBIC_METRE"),
    "fluid ounce us": ("VOLUMEUNIT", 0.00002957353, None, "CUBIC_METRE"),
    "pint uk": ("VOLUMEUNIT", 0.000568, None, "CUBIC_METRE"),
    "pint us": ("VOLUMEUNIT", 0.0004731765, None, "CUBIC_METRE"),
    "gallon uk": ("VOLUMEUNIT", 0.004546, None, "CUBIC_METRE"),
    "gallon us": ("VOLUMEUNIT", 0.003785412, None, "CUBIC_METRE"),
    "degree": ("PLANEANGLEUNIT", 0.017453292519943295, None, "RADIAN"),
    "ounce": ("MASSUNIT", 28.349523125, None, "GRAM"),
    "pound": ("MASSUNIT", 0.45359237, "KILO", "GRAM"),
    "ton uk": ("MASSUNIT", 1016.0469088, "KILO", "GRAM"),
    "ton us": ("MASSUNIT", 907.18474, "KILO", "GRAM"),
    "lbf": ("FORCEUNIT", 4.4482216153, None, "NEWTON"),
    "kip": ("FORCEUNIT", 4448.2216153, None, "NEWTON"),
    "psi": ("PRESSUREUNIT", 6894.7572932, None, "PASCAL"),
    "ksi": ("PRESSUREUNIT", 6894757.2932, None, "PASCAL"),
    "minute": ("TIMEUNIT", 60.0, None, "SECOND"),
    "hour": ("TIMEUNIT", 3600.0, None, "SECOND"),
    "day": ("TIMEUNIT", 86400.0, None, "SECOND"),
    "btu": ("ENERGYUNIT", 1055.056, None, "JOULE"),
}  # fmt: skip
FACTOR_REL_TOL = 1e-6  # step code: math.isclose(rel_tol=1e-06, abs_tol=0)
SI_UNIT_FOR = {  # PJS001 scenario outline examples
    "AREAUNIT": "SQUARE_METRE",
    "LENGTHUNIT": "METRE",
    "VOLUMEUNIT": "CUBIC_METRE",
    "PLANEANGLEUNIT": "RADIAN",
}
# features/resources/<schema>/valid_ProjectDeclaration.csv (identical in IFC2X3, IFC4, IFC4X3)
VALID_DECLARED = (
    "IfcActor", "IfcControl", "IfcGroup", "IfcProcess", "IfcProjectLibrary", "IfcPropertySetTemplate",
    "IfcResource", "IfcTypeObject",
)  # fmt: skip
# features/resources/spatial_CompositionTable.csv rows (ApplicableEntity, RelatingObject)
_COMPOSITION_ROWS = (
    ("IfcBridgePart", "IfcBridge"), ("IfcBridgePart", "IfcBridgePart"),
    ("IfcBridge", "IfcProject"), ("IfcBridge", "IfcSite"), ("IfcBridge", "IfcBridge"),
    ("IfcBuilding", "IfcProject"), ("IfcBuilding", "IfcSite"), ("IfcBuilding", "IfcBuilding"),
    ("IfcBuildingStorey", "IfcBuilding"), ("IfcBuildingStorey", "IfcBuildingStorey"),
    ("IfcExternalSpatialElement", "IfcProject"), ("IfcExternalSpatialElement", "IfcSite"),
    ("IfcExternalSpatialElement", "IfcExternalSpatialElement"),
    ("IfcFacilityPartCommon", "IfcFacility"), ("IfcFacilityPartCommon", "IfcFacilityPartCommon"),
    ("IfcFacility", "IfcProject"), ("IfcFacility", "IfcSite"), ("IfcFacility", "IfcFacility"),
    ("IfcMarineFacility", "IfcProject"), ("IfcMarineFacility", "IfcSite"),
    ("IfcMarineFacility", "IfcMarineFacility"),
    ("IfcMarinePart", "IfcMarineFacility"), ("IfcMarinePart", "IfcMarinePart"),
    ("IfcRailwayPart", "IfcRailway"), ("IfcRailwayPart", "IfcRailwayPart"),
    ("IfcRailway", "IfcProject"), ("IfcRailway", "IfcSite"), ("IfcRailway", "IfcRailway"),
    ("IfcRoadPart", "IfcRoad"), ("IfcRoadPart", "IfcRoadPart"),
    ("IfcRoad", "IfcProject"), ("IfcRoad", "IfcSite"), ("IfcRoad", "IfcRoad"),
    ("IfcSite", "IfcProject"), ("IfcSite", "IfcSite"),
    *(("IfcSpace", p) for p in (
        "IfcProject", "IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace", "IfcFacility", "IfcBridge",
        "IfcMarineFacility", "IfcRailway", "IfcRoad", "IfcFacilityPartCommon", "IfcBridgePart",
        "IfcMarinePart", "IfcRailwayPart", "IfcRoadPart",
    )),
    ("IfcAlignment", "IfcProject"),
)  # fmt: skip


def _by_column(rows: Iterable[tuple[str, str]]) -> dict[str, tuple[str, ...]]:
    table: dict[str, list[str]] = {}
    for key, value in rows:
        table.setdefault(key, []).append(value)
    return {k: tuple(v) for k, v in table.items()}


COMPOSITION_PARTS = _by_column(_COMPOSITION_ROWS)  # part class -> allowed wholes
COMPOSITION_WHOLES = _by_column((whole, part) for part, whole in _COMPOSITION_ROWS)  # whole -> allowed parts


def _meta(
    rule_id: str, feature: str, name: str, description: str, *, category: Category, warning: bool = False
) -> RuleMeta:
    return RuleMeta(
        id=f"bSI-{rule_id}",
        version="2",  # 2: identity anchored to survive re-export (anchor.py)
        name=name,
        category=category,
        severity=Severity.MEDIUM if warning else Severity.HIGH,  # industry-practice vs implementer-agreement
        dimension=category,
        scope=Scope.MODEL,
        applies_to=(),
        description=description,
        source=RuleSource(
            kind="ifc_spec",
            reference=f"buildingSMART/ifc-gherkin-rules features/rules/{feature} (MIT)",
            edition=PINNED_SHA,
            clause=rule_id,
            uri=f"{_BASE}/{feature}",
        ),
        required_inputs=("IFC file",),
    )


def _schema(model: ifcopenshell.file) -> str:
    s = model.schema.upper()
    return "IFC4X3" if s.startswith("IFC4X3") else s


def _get(inst: Any, attr: str) -> Any:  # noqa: ANN401 - ifcopenshell entity attribute, absent in some schemas
    try:
        return getattr(inst, attr)
    except AttributeError:
        return None


def _is(inst: Any, cls: str) -> bool:  # noqa: ANN401
    """is_a that tolerates an unset ($) attribute and a class the schema does not define."""
    try:
        return inst is not None and inst.is_a(cls)
    except RuntimeError:
        return False


def _has_entity(model: ifcopenshell.file, name: str) -> bool:
    try:
        ifcopenshell.schema_by_name(model.schema_identifier).declaration_by_name(name)
    except RuntimeError:
        return False
    return True


def _fail(key: str, expected: str, actual: str, message: str, warning: bool = False) -> CheckResult:
    status = CheckStatus.WARNING if warning else CheckStatus.FAIL
    return CheckResult(status, key, expected=expected, actual=actual, message=message)


# --- PJS -------------------------------------------------------------------------------------------


def pjs003(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    for el in model.by_type("IfcRoot"):
        guid = el.GlobalId or ""
        bad = []
        if len(guid) != GUID_LENGTH:
            bad.append(("length", "22 characters", f"{len(guid)} characters"))
        if not set(guid) <= GUID_CHARS:
            bad.append(("charset", "official encoding character set", guid))
        if guid[:1] not in GUID_FIRST:
            bad.append(("first_char", "starts with 0, 1, 2 or 3", guid[:1] or "empty"))
        if not bad:
            yield el, PASS
        for key, expected, actual in bad:
            yield (
                el,
                _fail(f"guid:{key}", expected, actual, f"GlobalId {guid!r} violates the {key} constraint"),
            )


def pjs101(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    n = len(model.by_type("IfcProject"))
    if n == 1:
        yield None, PASS
        return
    yield (
        None,
        _fail("project:count", "exactly 1 IfcProject", str(n), f"{n} IfcProject instances", warning=True),
    )


def _conversion_units(model: ifcopenshell.file) -> Iterable[tuple[Any, Any]]:
    """(project, unit): the project anchors the finding, so equal units in two projects stay distinct."""
    for project in model.by_type("IfcProject"):
        context = project.UnitsInContext
        for unit in (context.Units or ()) if context else ():
            if unit.is_a() == "IfcConversionBasedUnit":  # exact: IfcConversionBasedUnitWithOffset is not it
                yield project, unit


def _expected_factor(row: tuple, si_unit: Any) -> float | None:  # noqa: ANN401
    """Table factor expressed in the unit's own SI unit and prefix (step: ifcopenshell.util.unit.convert)."""
    try:
        return ifcopenshell.util.unit.convert(
            row[1], row[2], row[3], _get(si_unit, "Prefix"), _get(si_unit, "Name")
        )
    except (KeyError, ValueError, TypeError):  # SI unit not convertible: reported by the SI scenarios
        return None


def _factor_problem(unit: Any, row: tuple) -> tuple[str, str, str] | None:  # noqa: ANN401
    """Scenario 2: the factor must equal the table factor within a relative tolerance of 1e-6."""
    measure = _get(unit.ConversionFactor, "ValueComponent")
    actual = getattr(measure, "wrappedValue", None)
    expected = _expected_factor(row, _get(unit.ConversionFactor, "UnitComponent"))
    if expected is None or isinstance(actual, bool) or not isinstance(actual, int | float):
        return None
    if math.isclose(actual, expected, rel_tol=FACTOR_REL_TOL, abs_tol=0.0):
        return None
    return "factor", f"conversion factor {expected:g}", f"conversion factor {actual:g}"


def _unit_problems(unit: Any) -> list[tuple[str, str, str]]:  # noqa: ANN401
    row = CONVERSION_TABLE.get(str(unit.Name).lower())
    row = row if row and row[0] == unit.UnitType else None  # table is looked up per UnitType
    problems = []
    checked = unit.UnitType in SI_UNIT_FOR
    if checked and row is None:
        problems.append(("name", f"a {unit.UnitType} name from valid_ConversionBasedUnits", str(unit.Name)))
    component = _get(unit.ConversionFactor, "UnitComponent")
    if component is None or not component.is_a("IfcSIUnit"):
        problems.append(("si_based", "IfcSIUnit", component.is_a() if component else "none"))
    if checked and _get(component, "Name") != SI_UNIT_FOR[unit.UnitType]:
        problems.append(("si_unit", SI_UNIT_FOR[unit.UnitType], str(_get(component, "Name"))))
    if row is not None and (problem := _factor_problem(unit, row)):
        problems.append(problem)
    return problems


def pjs001(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    """All four scenarios: names per UnitType (case-insensitive), factor table, SI based, SI unit."""
    for project, unit in _conversion_units(model):
        problems = _unit_problems(unit)
        if not problems:
            yield project, PASS
        for key, expected, actual in problems:
            msg = f"IfcConversionBasedUnit {unit.Name!r} ({unit.UnitType}): {key}"
            yield project, _fail(f"units:{unit.UnitType}:{unit.Name}:{key}", expected, actual, msg)


def pjs002(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    if not _has_entity(model, "IfcRelDeclares"):  # IFC2X3 has no IfcRelDeclares
        yield None, CheckResult(CheckStatus.NOT_APPLICABLE, "schema:no_ifcreldeclares")
        return
    for rel in model.by_type("IfcRelDeclares"):
        if not _is(rel.RelatingContext, "IfcProject"):
            continue
        for item in rel.RelatedDefinitions or ():
            if any(_is(item, c) for c in VALID_DECLARED):
                yield item, PASS
                continue
            yield (
                item,
                _fail(
                    f"declares:{item.is_a()}",
                    "a type listed in valid_ProjectDeclaration",
                    item.is_a(),
                    f"{item.is_a()} must not be declared by the IfcProject",
                ),
            )


# --- SPS -------------------------------------------------------------------------------------------


def declared_mvd(model: ifcopenshell.file) -> str | None:
    """Step code (utils/ifc.get_mvd): the text in [..] of the first FILE_DESCRIPTION entry."""
    descriptions = model.header.file_description.description
    match = re.search(r"\[(.*?)\]", descriptions[0]) if descriptions else None
    return match.group(1) if match else None


def sps001(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    mvd = declared_mvd(model)
    if _schema(model) != "IFC2X3" or (mvd or "").lower() != "coordinationview_v2.0":
        yield None, CheckResult(CheckStatus.NOT_APPLICABLE, "mvd:not_selected")
        return
    sites, buildings = model.by_type("IfcSite"), model.by_type("IfcBuilding")
    if len(sites) > 1:
        yield (
            None,
            _fail("site:count", "at most 1 IfcSite", str(len(sites)), f"{len(sites)} IfcSite instances"),
        )
    if not buildings:
        yield None, _fail("building:none", "at least 1 IfcBuilding", "0", "no IfcBuilding")
    parent = "IfcSite" if sites else "IfcProject"
    for b in buildings:
        rels = [r for r in (_get(b, "Decomposes") or ()) if r.is_a("IfcRelAggregates")]
        if not rels or any(_is(r.RelatingObject, parent) for r in rels):  # step checks existing rels only
            yield b, PASS
            continue
        found = sorted({r.RelatingObject.is_a() for r in rels if r.RelatingObject is not None})
        msg = f"IfcBuilding is not assigned to the {parent}"
        yield b, _fail("building:assignment", f"assigned to the {parent}", ",".join(found) or "none", msg)


def _expected_classes(inst: Any, table: dict[str, tuple[str, ...]]) -> list[str]:  # noqa: ANN401
    """Union over every table key the instance is_a (subtype aware, e.g. IfcRoad -> IfcFacility)."""
    return sorted({c for key, values in table.items() if _is(inst, key) for c in values})


def _aggregation_problems(el: Any) -> list[tuple[str, str]]:  # noqa: ANN401
    """(key, observed) per violation, over both IfcRelAggregates directions.

    Like the bSI step (thens/relations.py), only the first relationship per direction is checked,
    so a later aggregation is not evaluated (upstream behaviour at the pinned sha).
    """
    problems = []
    wholes = _expected_classes(el, COMPOSITION_PARTS)
    if wholes:  # the part side: must be aggregated by an allowed whole
        rels = [r for r in (_get(el, "Decomposes") or ()) if r.is_a("IfcRelAggregates")]
        if not rels:
            problems.append(("part:not_aggregated", "not aggregated"))
        for rel in rels[:1]:
            whole = rel.RelatingObject
            if whole is not None and not any(_is(whole, c) for c in wholes):
                problems.append((f"part:{whole.is_a()}", whole.is_a()))
    parts = _expected_classes(el, COMPOSITION_WHOLES)
    if parts:  # the whole side: every aggregated part must be an allowed part
        rels = [r for r in (_get(el, "IsDecomposedBy") or ()) if r.is_a("IfcRelAggregates")]
        for rel in rels[:1]:
            for part in rel.RelatedObjects or ():
                if part is None or _expected_classes(part, COMPOSITION_PARTS):
                    continue  # a part with its own table row reports the violation itself
                if not any(_is(part, c) for c in parts):
                    # the part GlobalId keeps one finding per part (issue state and BCF GUID are per key)
                    problems.append((f"whole:{part.is_a()}:{_get(part, 'GlobalId')}", part.is_a()))
    return problems


def sps002(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    if _schema(model) not in {"IFC4", "IFC4X3"}:
        yield None, CheckResult(CheckStatus.NOT_APPLICABLE, "schema:not_selected")
        return
    for el in [*model.by_type("IfcSpatialElement"), *model.by_type("IfcProject")]:
        if not (_expected_classes(el, COMPOSITION_PARTS) or _expected_classes(el, COMPOSITION_WHOLES)):
            yield el, CheckResult(CheckStatus.NOT_APPLICABLE, "table:no_row")  # the step imposes nothing
            continue
        problems = _aggregation_problems(el)
        if not problems:
            yield el, PASS
        for key, observed in problems:
            yield (
                el,
                _fail(
                    f"aggregation:{el.is_a()}:{key}",
                    "as per the spatial composition table",
                    observed,
                    f"{el.is_a()} aggregation ({key}) is not allowed by the spatial composition table",
                ),
            )


SPS005_RELATIONSHIPS = ("Nests", "Decomposes", "ContainedInStructure", "AdheresToElement", "VoidsElements")


def sps005(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    for el in model.by_type("IfcElement"):
        present = [a for a in SPS005_RELATIONSHIPS if _get(el, a)]
        if len(present) == 1:
            yield el, PASS
        else:
            yield (
                el,
                _fail(
                    "relationships:count",
                    "exactly 1 of " + ", ".join(SPS005_RELATIONSHIPS),
                    ",".join(present) or "none",
                    f"{len(present)} of the spatial relationships are non-empty",
                ),
            )


def _contained_by_structure(inst: Any) -> bool:  # noqa: ANN401
    rels = _get(inst, "ContainedInStructure") or ()
    return any(_is(r.RelatingStructure, "IfcSpatialStructureElement") for r in rels)


def _parents(inst: Any, rel_attrs: tuple[str, ...], rel_class: str) -> list[Any]:  # noqa: ANN401
    rels = (r for attr in rel_attrs for r in (_get(inst, attr) or ()) if r.is_a(rel_class))
    return [r.RelatingObject for r in rels if r.RelatingObject is not None]


def _sps007_one(el: Any) -> tuple[str, bool] | None:  # noqa: ANN401, PLR0911
    """(scenario key, passed) for one product, or None when no scenario applies."""
    cls = el.is_a()
    if cls == "IfcGrid":
        return "grid", _contained_by_structure(el)
    if cls == "IfcAnnotation":
        if any(p.is_a("IfcAnnotation") for p in _parents(el, ("Nests", "Decomposes"), "IfcRelNests")):
            return None
        return "annotation", _contained_by_structure(el)
    if el.is_a("IfcElement"):
        if any(p.is_a("IfcElement") for p in _parents(el, ("Decomposes",), "IfcRelAggregates")):
            return "aggregated_part", not _get(el, "ContainedInStructure")
        if el.is_a("IfcFeatureElement") or _get(el, "Decomposes"):
            return None
        return "element", _contained_by_structure(el)
    return "other", not _get(el, "ContainedInStructure")


_SPS007_EXPECTED = {
    "grid": ("contained in a spatial structure", "IfcGrid is not contained in an IfcSpatialStructureElement"),
    "annotation": (
        "contained in a spatial structure",
        "IfcAnnotation is not contained in a spatial structure",
    ),
    "element": ("contained in a spatial structure", "IfcElement is not contained in a spatial structure"),
    "aggregated_part": (
        "not contained",
        "an aggregated part of an IfcElement must not be spatially contained",
    ),
    "other": ("not contained", "this IfcProduct must not be contained in a spatial structure"),
}


def sps007(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    for el in model.by_type("IfcProduct"):
        outcome = _sps007_one(el)
        if outcome is None:
            continue
        key, ok = outcome
        if ok:
            yield el, PASS
            continue
        expected, message = _SPS007_EXPECTED[key]
        actual = "contained" if key in {"aggregated_part", "other"} else "not contained"
        yield el, _fail(f"containment:{key}", expected, actual, message)


def sps003(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    for el in model.by_type("IfcElement"):
        if not _get(el, "Decomposes"):
            continue
        if not _get(el, "ContainedInStructure"):
            yield el, PASS
        else:
            yield (
                el,
                _fail(
                    "containment:aggregated",
                    "ContainedInStructure empty",
                    "contained",
                    "an aggregated IfcElement must not also be spatially contained",
                ),
            )


# scenario schemas: storeys in any schema, sites in IFC4/IFC4X3, infrastructure facilities in IFC4X3
_SPS008_CLASSES = (
    ("IfcBuildingStorey", ("IFC2X3", "IFC4", "IFC4X3")),
    ("IfcSite", ("IFC4", "IFC4X3")),
    *((cls, ("IFC4X3",)) for cls in ("IfcBridge", "IfcMarineFacility", "IfcRailway", "IfcRoad")),
)


def sps008(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    schema = _schema(model)
    for cls, schemas in _SPS008_CLASSES:
        if schema not in schemas or not _has_entity(model, cls):
            continue
        for el in model.by_type(cls, include_subtypes=False):
            if el.Representation is None:
                yield el, PASS
            else:
                yield (
                    el,
                    _fail(
                        "representation:present",
                        "Representation empty",
                        el.Representation.is_a(),
                        f"{cls} is a container and should not have its own representation",
                        warning=True,
                    ),
                )


# --- registry and runner ---------------------------------------------------------------------------

_Check = Callable[[ifcopenshell.file], Iterable[tuple[Any, CheckResult]]]
# id -> (feature file stem, category, description); WARNING_RULES are @industry-practice
WARNING_RULES = {"PJS101", "SPS008"}
_PORTED = {
    "PJS001": (
        "Correct-conversion-based-units",
        Category.METADATA,
        "Default-unit IfcConversionBasedUnit names (area, length, volume, plane angle) are in the table of "
        "recommended names, are based on the matching IfcSIUnit and have the table conversion factor "
        "(relative tolerance 1e-6).",
    ),
    "PJS002": (
        "Correct-elements-related-to-project",
        Category.IDENTITY,
        "IfcRelDeclares from the IfcProject only declares types listed in valid_ProjectDeclaration.",
    ),
    "PJS003": (
        "Globally-Unique-Identifiers",
        Category.IDENTITY,
        "IfcRoot.GlobalId has 22 characters from the official character set, first character 0, 1, 2 or 3.",
    ),
    "PJS101": (
        "Project-presence",
        Category.IDENTITY,
        "Exactly one IfcProject (industry practice: a warning, not an invalid model).",
    ),
    "SPS001": (
        "Basic-spatial-structure-for-buildings",
        Category.SPATIAL,
        "IFC2X3 Coordination View 2.0: at most one IfcSite, at least one IfcBuilding, each assigned to "
        "the IfcSite (or the IfcProject when there is no site).",
    ),
    "SPS002": (
        "Correct-spatial-breakdown",
        Category.SPATIAL,
        "IFC4 and IFC4X3: each spatial element in the composition table is aggregated by an allowed "
        "parent and aggregates only allowed parts (Decomposes and IsDecomposedBy, including the IfcProject). "
        "Classes without a table row are not applicable.",
    ),
    "SPS003": (
        "Correct-containment-of-assemblies",
        Category.SPATIAL,
        "An IfcElement aggregated in another object (Decomposes non-empty) is not contained with "
        "IfcRelContainedInSpatialStructure.",
    ),
    "SPS005": (
        "Simultaneous-spatial-relationships",
        Category.SPATIAL,
        "Each IfcElement has exactly one non-empty relationship of Nests, Decomposes, "
        "ContainedInStructure, AdheresToElement, VoidsElements.",
    ),
    "SPS007": (
        "Spatial-containment",
        Category.SPATIAL,
        "IfcRelContainedInSpatialStructure follows the Spatial Containment concept template: grids, "
        "annotations and elements are contained; aggregated parts and other products are not.",
    ),
    "SPS008": (
        "Spatial-container-representations",
        Category.SPATIAL,
        "IfcBuildingStorey (all schemas), IfcSite (IFC4, IFC4X3) and IfcBridge, IfcMarineFacility, "
        "IfcRailway, IfcRoad (IFC4X3) have no representation of their own (industry practice: a warning).",
    ),
}
_CHECKS: dict[str, _Check] = {
    "PJS001": pjs001, "PJS002": pjs002, "PJS003": pjs003, "PJS101": pjs101,
    "SPS001": sps001, "SPS002": sps002, "SPS003": sps003, "SPS005": sps005, "SPS007": sps007,
    "SPS008": sps008,
}  # fmt: skip
BSI_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rid,
            f"{rid[:3]}/{rid}_{stem}.feature",
            stem.replace("-", " "),
            desc,
            category=cat,
            warning=rid in WARNING_RULES,
        ),
        _CHECKS[rid],
    )
    for rid, (stem, cat, desc) in _PORTED.items()
)


def run_bsi(ifc_path: Path, model_id: int) -> AuditOutput:
    from axiom.rules.bsi_alignment import BSI_ALIGNMENT_RULES  # noqa: PLC0415 - shares this module's helpers
    from axiom.rules.bsi_georef import BSI_GEOREF_RULES  # noqa: PLC0415 - shares this module's helpers
    from axiom.rules.bsi_psets import BSI_PSET_RULES  # noqa: PLC0415 - shares this module's helpers
    from axiom.rules.bsi_representation import BSI_REPRESENTATION_RULES  # noqa: PLC0415 - shares this module's helpers
    from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES  # noqa: PLC0415 - shares this module's helpers

    try:
        model = ifcopenshell.open(str(ifc_path))
    except ifcopenshell.SchemaError:
        if (output := _run_unsupported_schema(ifc_path, model_id)) is not None:
            return output
        raise
    rules = (
        *BSI_RULES,
        *BSI_GEOREF_RULES,
        *BSI_SEMANTICS_RULES,
        *BSI_PSET_RULES,
        *BSI_REPRESENTATION_RULES,
        *(BSI_ALIGNMENT_RULES if _schema(model) == "IFC4X3" else ()),
    )
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    anchors = Anchors()
    for meta, fn in rules:
        seen: Counter = Counter()
        tally: Counter = Counter()
        try:
            results = list(fn(model))
        except Exception as e:  # noqa: BLE001 - a broken rule must not abort the audit
            log.exception("rule %s failed", meta.id)
            results = [
                (None, CheckResult(CheckStatus.ERROR, "rule:error", message=f"{type(e).__name__}: {e}"))
            ]
        if not results:  # explicit applicability: an empty rule is not proof it ran
            results = [(None, CheckResult(CheckStatus.NOT_APPLICABLE, "population:empty"))]
        for inst, raw in results:
            res = as_rule_severity(meta, raw)
            tally[res.status.value] += 1
            if res.status in REPORTED:
                anchor = anchors.key(inst)
                seen[(anchor, res.issue_key)] += 1
                if (n := seen[(anchor, res.issue_key)]) > 1:  # identical content: tell apart by order
                    anchor = f"{anchor}#{n}"
                findings.append(_finding(model_id, meta, inst, res, anchor))
        counts[meta.id] = dict(tally)
    version = ruleset_version(Rule(meta, fn) for meta, fn in rules)
    return AuditOutput(tuple(findings), counts, version, tuple(m for m, _ in rules))


def _run_unsupported_schema(ifc_path: Path, model_id: int) -> AuditOutput | None:
    from axiom.conformance import _header_schema  # noqa: PLC0415 - only needed if the schema cannot load
    from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES, _ifc101  # noqa: PLC0415 - shares helpers

    schema_identifier = _header_schema(str(ifc_path))
    if schema_identifier is None:
        return None
    _, result = next(iter(_ifc101(schema_identifier)))
    if result.status != CheckStatus.FAIL:
        return None
    rule = next(Rule(meta, fn) for meta, fn in BSI_SEMANTICS_RULES if fn is _ifc101)
    meta = rule.meta
    return AuditOutput(
        (_finding(model_id, meta, None, result),),
        {meta.id: {result.status.value: 1}},
        ruleset_version((rule,)),
        (meta,),
    )


def as_rule_severity(meta: RuleMeta, res: CheckResult) -> CheckResult:
    """An industry-practice rule (MEDIUM, bSI @industry-practice) reports WARNING, never FAIL."""
    if meta.severity == Severity.MEDIUM and res.status == CheckStatus.FAIL:
        return replace(res, status=CheckStatus.WARNING)
    return res


def _finding(
    model_id: int,
    meta: RuleMeta,
    inst: Any,  # noqa: ANN401
    res: CheckResult,
    anchor: str | None = None,
) -> Finding:
    gid = _get(inst, "GlobalId") if inst is not None else None
    return Finding(
        identity_key=identity_key(model_id, meta.id, anchor or gid, res.issue_key),
        rule_id=meta.id,
        rule_version=meta.version,
        status=res.status,
        severity=Severity(meta.severity),
        category=Category(meta.category),
        dimension=meta.dimension,
        issue_key=res.issue_key,
        global_id=gid,
        step_id=inst.id() if inst is not None else None,
        ifc_class=inst.is_a() if inst is not None else None,
        element_name=_get(inst, "Name") if inst is not None else None,
        expected=res.expected,
        actual=res.actual,
        message=res.message or meta.name,
        evidence=res.evidence,
    )
