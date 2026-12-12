"""Advisory accessibility checks for СП РК 3.06-101-2012, Annex Б.1 item 18 of СП РК 1.02-117."""

from __future__ import annotations

import logging
import math
from collections import Counter
from pathlib import Path

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_aggregate, get_parts, get_pset
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import get_project_unit, get_unit_scale

from axiom.findings import Category, CheckStatus, Finding, Severity
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, Rule, RuleMeta, Scope, ruleset_version
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

MGN_PACK_ID = "kz-itz-template-buildings"
STANDARD = "СП РК 3.06-101-2012"
SOURCE_URL = "https://new-shop.ksm.kz/media/egfntd/ntdgo/SP_RK_3.06-101-2012.pdf"
DOOR_CLAUSE = "4.3.2.4, 4.3.2.14"
WIDTH_CLAUSE = "4.3.2.22"
SLOPE_CLAUSE = "4.3.2.30"
DOOR_MIN_M = 0.9  # §§4.3.2.4, 4.3.2.14
RAMP_MIN_M = 1.2  # §4.3.2.22
MAX_GRADE = 0.05  # §4.3.2.30, ordinary longitudinal slope (rise / horizontal run)
EXCEPTION_GRADE = 0.08  # §4.3.2.30, stated percentage for constrained sites
EXCEPTION_RISE_M = 0.8  # §4.3.2.30, maximum rise per flight for that exception
DOOR_PSET = "Pset_DoorCommon"
DOOR_QTO = "Qto_DoorBaseQuantities"
RAMP_PSET = "Pset_RampFlightCommon"
RAMP_QTO = "Qto_RampFlightBaseQuantities"
PASS = CheckResult(CheckStatus.PASS)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _scaled(value: object, unit: entity_instance | None, unit_type: str) -> float | None:
    if (
        type(value) not in (int, float)
        or unit is None
        or unit.is_a() not in {"IfcSIUnit", "IfcConversionBasedUnit"}
        or unit.UnitType != unit_type
    ):
        return None
    scale = get_unit_scale(unit)
    result = value * scale
    return result if scale > 0 and math.isfinite(result) else None


def _measure(element: entity_instance, set_name: str, name: str, unit_type: str) -> float | None:
    data = get_pset(element, set_name, name, verbose=True)
    if not data:
        return None
    if data["class"] == "IfcPropertySingleValue":
        allowed = (
            {"IfcLengthMeasure", "IfcPositiveLengthMeasure", "IfcNonNegativeLengthMeasure"}
            if unit_type == "LENGTHUNIT"
            else {"IfcPlaneAngleMeasure"}
        )
        if data["value_type"] not in allowed:
            return None
    elif data["class"] != "IfcQuantityLength" or unit_type != "LENGTHUNIT":
        return None
    model = element.file
    unit = model.by_id(data["id"]).Unit or get_project_unit(model, unit_type, use_cache=True)
    return _scaled(data["value"], unit, unit_type)


def _width(element: entity_instance, name: str, *sets: str) -> tuple[float | None, str]:
    for set_name in sets:
        width = _measure(element, set_name, name, "LENGTHUNIT")
        if width is not None and width > 0:
            return width, f"{set_name}.{name}"
    return None, ""


def _greater(value: float, limit: float) -> bool:
    # Round-off from unit and angle conversions at the exact regulatory limit.
    return value > limit and not math.isclose(value, limit, rel_tol=1e-12)


def _result(
    status: CheckStatus,
    clause: str,
    key: str,
    expected: str,
    message: str,
    *,
    actual: str | None = None,
    input_name: str = "",
) -> CheckResult:
    evidence = {"clause": clause, **({"measurement_source": input_name} if input_name else {})}
    return CheckResult(status, key, expected, actual, f"{STANDARD} §{clause}. {message}", evidence)


def _door_width(door: entity_instance) -> CheckResult:
    accessible = get_pset(door, DOOR_PSET, "HandicapAccessible")
    if accessible is False:
        return NOT_APPLICABLE
    external = get_pset(door, DOOR_PSET, "IsExternal")
    clause = "4.3.2.4" if external is True else "4.3.2.14" if external is False else DOOR_CLAUSE
    expected = f"Clear door width ≥ {DOOR_MIN_M:.2f} m"
    if accessible is not True:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "door:route_unknown",
            expected,
            "Pset_DoorCommon.HandicapAccessible is unknown. "
            "Confirm whether this door serves an accessible route.",
        )
    clear, source = _width(door, "ClearWidth", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is not None:
        if not _greater(DOOR_MIN_M, clear):
            return PASS
        return _result(
            CheckStatus.FAIL,
            clause,
            "door:width",
            expected,
            f"{source} is below the minimum clear door width.",
            actual=f"{clear:g} m",
            input_name=source,
        )
    return _overall_door_width(door, clause, expected)


def _overall_door_width(door: entity_instance, clause: str, expected: str) -> CheckResult:
    source = "IfcDoor.OverallWidth"
    unit = get_project_unit(door.file, "LENGTHUNIT", use_cache=True)
    overall = _scaled(door.OverallWidth, unit, "LENGTHUNIT")
    if overall is None or overall <= 0:
        overall, source = _width(door, "Width", DOOR_QTO, "BaseQuantities")
    if overall is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "door:width_unknown",
            expected,
            "Provide an explicit clear width or an overall door width.",
        )
    if _greater(DOOR_MIN_M, overall):
        return _result(
            CheckStatus.FAIL,
            clause,
            "door:width",
            expected,
            f"Only overall width ({source}) is available. Even that upper bound is below the minimum.",
            actual=f"{overall:g} m overall",
            input_name=source,
        )
    return _result(
        CheckStatus.INSUFFICIENT_DATA,
        clause,
        "door:width_unknown",
        expected,
        f"Only overall width ({source}) is available. Provide the clear width.",
        actual=f"{overall:g} m overall",
        input_name=source,
    )


def _accessible_ramp(ramp: entity_instance) -> bool:
    parent = get_aggregate(ramp)
    carrier = parent if parent is not None and parent.is_a("IfcRamp") else ramp
    return get_pset(carrier, "Pset_RampCommon", "HandicapAccessible") is not False


def _ramp_width(flight: entity_instance) -> CheckResult:
    if not _accessible_ramp(flight):
        return NOT_APPLICABLE
    expected = f"Clear ramp width ≥ {RAMP_MIN_M:.2f} m"
    width, source = _width(flight, "ClearWidth", RAMP_PSET, RAMP_QTO, "BaseQuantities")
    if width is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            WIDTH_CLAUSE,
            "ramp:width_unknown",
            expected,
            "Provide the ramp flight's ClearWidth property or quantity.",
        )
    if _greater(RAMP_MIN_M, width):
        return _result(
            CheckStatus.FAIL,
            WIDTH_CLAUSE,
            "ramp:width",
            expected,
            f"{source} is below the minimum ramp width.",
            actual=f"{width:g} m",
            input_name=source,
        )
    return PASS


def _axis_slope(ramp: entity_instance) -> tuple[float, float | None] | None:
    # shortcut: only a two-point 3D polyline Axis is supported; extend for other explicit path formats.
    reps = getattr(ramp.Representation, "Representations", ())
    axes = [rep for rep in reps if rep.RepresentationIdentifier == "Axis"]
    if len(axes) != 1 or len(axes[0].Items) != 1:
        return None
    axis = axes[0].Items[0]
    if not axis.is_a("IfcPolyline") or len(axis.Points) != 2:
        return None
    start, end = (p.Coordinates for p in axis.Points)
    placement = ramp.ObjectPlacement
    if len(start) != 3 or len(end) != 3 or (placement and not placement.is_a("IfcLocalPlacement")):
        return None
    delta = tuple(b - a for a, b in zip(start, end, strict=True))
    dx, dy, dz = get_local_placement(placement)[:3, :3] @ delta
    run = math.hypot(dx, dy)
    if run <= 0 or not all(math.isfinite(v) for v in (run, dz)):
        return None
    grade = abs(float(dz)) / run
    if not math.isfinite(grade):
        return None
    unit = get_project_unit(ramp.file, "LENGTHUNIT", use_cache=True)
    rise = _scaled(abs(float(dz)), unit, "LENGTHUNIT")
    return grade, rise


def _ramp_slope(ramp: entity_instance) -> CheckResult:
    if not _accessible_ramp(ramp) or (
        ramp.is_a("IfcRamp") and any(p.is_a("IfcRampFlight") for p in get_parts(ramp))
    ):
        return NOT_APPLICABLE
    expected = f"Longitudinal slope ≤ {MAX_GRADE:.0%} under ordinary conditions"
    axis = _axis_slope(ramp)
    if axis is not None:
        grade, rise = axis
        source = "3D Axis rise/horizontal run"
    else:
        angle = _measure(ramp, RAMP_PSET, "Slope", "PLANEANGLEUNIT")
        if angle is None or abs(angle) >= math.pi / 2:
            return _result(
                CheckStatus.INSUFFICIENT_DATA,
                SLOPE_CLAUSE,
                "ramp:slope_unknown",
                expected,
                "Provide a plane-angle Slope with units or a straight 3D Axis.",
            )
        grade, rise = math.tan(abs(angle)), None
        source = f"{RAMP_PSET}.Slope"
    if not _greater(grade, MAX_GRADE):
        return PASS
    if _greater(grade, EXCEPTION_GRADE) or (rise is not None and _greater(rise, EXCEPTION_RISE_M)):
        return _result(
            CheckStatus.FAIL,
            SLOPE_CLAUSE,
            "ramp:slope",
            expected,
            f"Slope from {source} exceeds {MAX_GRADE:.0%} and is outside the constrained-site allowance "
            f"(≤ {EXCEPTION_GRADE:.0%} and rise ≤ {EXCEPTION_RISE_M:g} m per flight).",
            actual=f"{100 * grade:.6g}%",
            input_name=source,
        )
    return _result(
        CheckStatus.INSUFFICIENT_DATA,
        SLOPE_CLAUSE,
        "ramp:exception_unknown",
        expected,
        f"Slope from {source} exceeds {MAX_GRADE:.0%}. Confirm constrained-site eligibility and a rise "
        f"of at most {EXCEPTION_RISE_M:g} m per flight for the {EXCEPTION_GRADE:.0%} allowance.",
        actual=f"{100 * grade:.6g}%",
        input_name=source,
    )


def _meta(id: str, name: str, clause: str, applies_to: tuple[str, ...], inputs: tuple[str, ...]) -> RuleMeta:
    return RuleMeta(
        id,
        "1",
        name,
        Category.GEOMETRY,
        Severity.MEDIUM,
        Category.GEOMETRY,
        Scope.ELEMENT,
        applies_to,
        f"Advisory dimensional check against {STANDARD} §{clause}.",
        RuleSource(
            kind="project_rule",
            reference=STANDARD,
            edition="2012",
            clause=clause,
            uri=SOURCE_URL,
            review="draft",
        ),
        inputs,
    )


MGN_RULES = (
    Rule(
        _meta(
            "KZ-MGN-001",
            "Accessible door clear width",
            DOOR_CLAUSE,
            ("IfcDoor",),
            (f"{DOOR_PSET}.HandicapAccessible", "ClearWidth or IfcDoor.OverallWidth"),
        ),
        _door_width,
    ),
    Rule(
        _meta(
            "KZ-MGN-002",
            "Ramp longitudinal slope",
            SLOPE_CLAUSE,
            ("IfcRamp", "IfcRampFlight"),
            (f"{RAMP_PSET}.Slope or straight 3D Axis",),
        ),
        _ramp_slope,
    ),
    Rule(
        _meta(
            "KZ-MGN-003",
            "Ramp flight clear width",
            WIDTH_CLAUSE,
            ("IfcRampFlight",),
            (f"{RAMP_PSET}.ClearWidth or a ClearWidth quantity",),
        ),
        _ramp_width,
    ),
)
MGN_RULE_IDS = frozenset(r.meta.id for r in MGN_RULES)


def run_mgn(ifc_path: Path, model_id: int) -> AuditOutput:
    """Read raw IFC measurements, using the same result contract as the built-in rules."""
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    for meta, check in MGN_RULES:
        tally: Counter = Counter()
        for ifc_class in meta.applies_to:
            for element in model.by_type(ifc_class):
                try:
                    result = check(element)
                except Exception as exc:  # noqa: BLE001 - isolate malformed evidence to this element
                    log.warning("rule %s failed on #%s: %s", meta.id, element.id(), exc)
                    result = _result(
                        CheckStatus.ERROR,
                        meta.source.clause,
                        "rule:error",
                        meta.name,
                        "Could not read the IFC measurement.",
                    )
                tally[result.status.value] += 1
                if result.status in REPORTED:
                    findings.append(_finding(model_id, meta, element, result))
        counts[meta.id] = dict(tally) or {CheckStatus.NOT_APPLICABLE.value: 1}
    return AuditOutput(tuple(findings), counts, ruleset_version(MGN_RULES), tuple(r.meta for r in MGN_RULES))
