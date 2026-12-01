"""buildingSMART validation rules (S2), ported from buildingSMART/ifc-gherkin-rules (MIT).

Each rule implements only what its .feature file states, at the pinned commit. They read the IFC file
(relationships and non-element IfcRoot entities are not in the snapshot), so they run next to the IDS and
schema layers, not in the snapshot rule registry. Not ported (see docs/standards/plan.md S2 note):
PJS000 (activation scenario, no checkable statement), PJS001 scenario 2 (table lookup of
ConversionFactor, comparison semantics not stated), SPS002 IfcProject scenario and spatial classes
without a table row, SPS003/SPS006/SPS008 (outside the T17 list), SPS004 (@disabled upstream).
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import ifcopenshell

from axiom.findings import CheckStatus, Finding, identity_key
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, RuleMeta, Scope
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

PINNED_SHA = "893f8275049b8960c3ce0c7379b4b57aefeaa8f9"
_BASE = f"https://github.com/buildingSMART/ifc-gherkin-rules/blob/{PINNED_SHA}/features/rules"
PASS = CheckResult(CheckStatus.PASS)

GUID_CHARS = frozenset(
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
)  # feature lists ','; see below
GUID_CHARS = GUID_CHARS | {","}  # the feature's character set string ends with ",", kept verbatim
GUID_LENGTH = 22
GUID_FIRST = frozenset("0123")

# features/resources/valid_ConversionBasedUnits.csv, column Name (all rows)
VALID_CONVERSION_NAMES = frozenset({
    "inch", "foot", "US survey foot", "yard", "mile", "square inch", "square foot", "square yard", "acre",
    "square mile", "cubic inch", "cubic foot", "cubic yard", "litre", "fluid ounce UK", "fluid ounce US",
    "pint UK", "pint US", "gallon UK", "gallon US", "degree", "ounce", "pound", "ton UK", "ton US", "lbf",
    "kip", "psi", "ksi", "minute", "hour", "day", "btu",
})  # fmt: skip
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
# features/resources/spatial_CompositionTable.csv: applicable entity -> allowed RelatingObject classes
_FACILITIES = ("IfcBridge", "IfcMarineFacility", "IfcRailway", "IfcRoad", "IfcFacility")
_SPACE_PARENTS = (
    "IfcProject", "IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace", "IfcFacility", "IfcBridge",
    "IfcMarineFacility", "IfcRailway", "IfcRoad", "IfcFacilityPartCommon", "IfcBridgePart", "IfcMarinePart",
    "IfcRailwayPart", "IfcRoadPart",
)  # fmt: skip
COMPOSITION = {
    "IfcBridgePart": ("IfcBridge", "IfcBridgePart"),
    "IfcBuilding": ("IfcProject", "IfcSite", "IfcBuilding"),
    "IfcBuildingStorey": ("IfcBuilding", "IfcBuildingStorey"),
    "IfcExternalSpatialElement": ("IfcProject", "IfcSite", "IfcExternalSpatialElement"),
    "IfcFacilityPartCommon": ("IfcFacility", "IfcFacilityPartCommon"),
    "IfcMarinePart": ("IfcMarineFacility", "IfcMarinePart"),
    "IfcRailwayPart": ("IfcRailway", "IfcRailwayPart"),
    "IfcRoadPart": ("IfcRoad", "IfcRoadPart"),
    "IfcSite": ("IfcProject", "IfcSite"),
    "IfcSpace": _SPACE_PARENTS,
    **{f: ("IfcProject", "IfcSite", f) for f in _FACILITIES},
}


def _meta(
    rule_id: str, feature: str, name: str, description: str, *, category: str, warning: bool = False
) -> RuleMeta:
    return RuleMeta(
        id=f"bSI-{rule_id}",
        version="1",
        name=name,
        category=category,
        severity="medium"
        if warning
        else "high",  # @industry-practice = warning, @implementer-agreement = error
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


def _conversion_units(model: ifcopenshell.file) -> Iterable[Any]:
    for project in model.by_type("IfcProject"):
        context = project.UnitsInContext
        for unit in (context.Units or ()) if context else ():
            if unit.is_a("IfcConversionBasedUnit"):
                yield unit


def pjs001(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    """Scenarios 1, 3 and 4. Scenario 2 (ConversionFactor table lookup) is not implemented."""
    for unit in _conversion_units(model):
        problems = []
        checked = unit.UnitType in SI_UNIT_FOR
        if checked and unit.Name not in VALID_CONVERSION_NAMES:
            problems.append(("name", "a name from valid_ConversionBasedUnits", str(unit.Name)))
        component = unit.ConversionFactor.UnitComponent if unit.ConversionFactor else None
        if component is None or not component.is_a("IfcSIUnit"):
            problems.append(("si_based", "IfcSIUnit", component.is_a() if component else "none"))
        if checked and _get(component, "Name") != SI_UNIT_FOR[unit.UnitType]:
            problems.append(("si_unit", SI_UNIT_FOR[unit.UnitType], str(_get(component, "Name"))))
        if not problems:
            yield None, PASS
        for key, expected, actual in problems:
            msg = f"IfcConversionBasedUnit {unit.Name!r} ({unit.UnitType}): {key}"
            yield None, _fail(f"units:{unit.UnitType}:{unit.Name}:{key}", expected, actual, msg)


def pjs002(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    for rel in model.by_type("IfcRelDeclares"):
        if not rel.RelatingContext.is_a("IfcProject"):
            continue
        for item in rel.RelatedDefinitions:
            if any(item.is_a(c) for c in VALID_DECLARED):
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


def sps001(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    views = " ".join(model.header.file_description.description)
    if _schema(model) != "IFC2X3" or "CoordinationView_V2.0" not in views:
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
        if any(r.RelatingObject.is_a(parent) for r in rels):
            yield b, PASS
            continue
        found = sorted({r.RelatingObject.is_a() for r in rels})
        msg = f"IfcBuilding is not assigned to the {parent}"
        yield b, _fail("building:assignment", f"assigned to the {parent}", ",".join(found) or "none", msg)


def sps002(model: ifcopenshell.file) -> Iterable[tuple[Any, CheckResult]]:
    if _schema(model) not in {"IFC4", "IFC4X3"}:
        yield None, CheckResult(CheckStatus.NOT_APPLICABLE, "schema:not_selected")
        return
    for el in model.by_type("IfcSpatialElement"):
        allowed = COMPOSITION.get(el.is_a())
        if allowed is None:  # no row in the table: the feature states no outcome
            yield el, CheckResult(CheckStatus.NOT_APPLICABLE, "table:no_row")
            continue
        rels = [r for r in (_get(el, "Decomposes") or ()) if r.is_a("IfcRelAggregates")]
        parents = {r.RelatingObject.is_a() for r in rels}
        if parents and parents <= set(allowed):
            yield el, PASS
        else:
            yield (
                el,
                _fail(
                    f"aggregation:{el.is_a()}",
                    "aggregated by " + " or ".join(allowed),
                    ",".join(sorted(parents)) or "not aggregated",
                    f"{el.is_a()} is not aggregated as per the spatial composition table",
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
    return any(r.RelatingStructure.is_a("IfcSpatialStructureElement") for r in rels)


def _parents(inst: Any, rel_attr: str, rel_class: str) -> list[Any]:  # noqa: ANN401
    return [r.RelatingObject for r in (_get(inst, rel_attr) or ()) if r.is_a(rel_class)]


def _sps007_one(el: Any) -> tuple[str, bool] | None:  # noqa: ANN401, PLR0911
    """(scenario key, passed) for one product, or None when no scenario applies."""
    cls = el.is_a()
    if cls == "IfcGrid":
        return "grid", _contained_by_structure(el)
    if cls == "IfcAnnotation":
        if any(p.is_a("IfcAnnotation") for p in _parents(el, "Nests", "IfcRelNests")):
            return None
        return "annotation", _contained_by_structure(el)
    if el.is_a("IfcElement"):
        if any(p.is_a("IfcElement") for p in _parents(el, "Decomposes", "IfcRelAggregates")):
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


# --- registry and runner ---------------------------------------------------------------------------

_Check = Callable[[ifcopenshell.file], Iterable[tuple[Any, CheckResult]]]
# id -> (feature file stem, category, description); PJS101 is the only @industry-practice (warning) rule
_PORTED = {
    "PJS001": (
        "Correct-conversion-based-units",
        "metadata",
        "Default-unit IfcConversionBasedUnit names (area, length, volume, plane angle) are in the table of "
        "recommended names and are based on the matching IfcSIUnit. The ConversionFactor table scenario "
        "is not implemented.",
    ),
    "PJS002": (
        "Correct-elements-related-to-project",
        "identity",
        "IfcRelDeclares from the IfcProject only declares types listed in valid_ProjectDeclaration.",
    ),
    "PJS003": (
        "Globally-Unique-Identifiers",
        "identity",
        "IfcRoot.GlobalId has 22 characters from the official character set, first character 0, 1, 2 or 3.",
    ),
    "PJS101": (
        "Project-presence",
        "identity",
        "Exactly one IfcProject (industry practice: a warning, not an invalid model).",
    ),
    "SPS001": (
        "Basic-spatial-structure-for-buildings",
        "spatial",
        "IFC2X3 Coordination View 2.0: at most one IfcSite, at least one IfcBuilding, each assigned to "
        "the IfcSite (or the IfcProject when there is no site).",
    ),
    "SPS002": (
        "Correct-spatial-breakdown",
        "spatial",
        "IFC4 and IFC4X3: each spatial element in the composition table is aggregated by an allowed "
        "parent. The IfcProject scenario and classes without a table row are not evaluated.",
    ),
    "SPS005": (
        "Simultaneous-spatial-relationships",
        "spatial",
        "Each IfcElement has exactly one non-empty relationship of Nests, Decomposes, "
        "ContainedInStructure, AdheresToElement, VoidsElements.",
    ),
    "SPS007": (
        "Spatial-containment",
        "spatial",
        "IfcRelContainedInSpatialStructure follows the Spatial Containment concept template: grids, "
        "annotations and elements are contained; aggregated parts and other products are not.",
    ),
}
_CHECKS: dict[str, _Check] = {
    "PJS001": pjs001, "PJS002": pjs002, "PJS003": pjs003, "PJS101": pjs101,
    "SPS001": sps001, "SPS002": sps002, "SPS005": sps005, "SPS007": sps007,
}  # fmt: skip
BSI_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rid,
            f"{rid[:3]}/{rid}_{stem}.feature",
            stem.replace("-", " "),
            desc,
            category=cat,
            warning=rid == "PJS101",
        ),
        _CHECKS[rid],
    )
    for rid, (stem, cat, desc) in _PORTED.items()
)


def run_bsi(ifc_path: Path, model_id: int) -> AuditOutput:
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    for meta, fn in BSI_RULES:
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
        for inst, res in results:
            tally[res.status.value] += 1
            if res.status in REPORTED:
                findings.append(_finding(model_id, meta, inst, res))
        counts[meta.id] = dict(tally)
    version = f"bsi@{PINNED_SHA[:12]}"
    return AuditOutput(tuple(findings), counts, version, tuple(m for m, _ in BSI_RULES))


def _finding(model_id: int, meta: RuleMeta, inst: Any, res: CheckResult) -> Finding:  # noqa: ANN401
    gid = _get(inst, "GlobalId") if inst is not None else None
    return Finding(
        identity_key=identity_key(model_id, meta.id, gid, res.issue_key),
        rule_id=meta.id,
        rule_version=meta.version,
        status=res.status,
        severity=meta.severity,
        category=meta.category,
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
