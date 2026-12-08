"""Advisory fire-safety checks for СП РК 2.02-101-2022 (evacuation exits and stairs), on IFC data only.

The model inputs used here do not establish occupant load or functional fire class. The exit width
screen checks the 0.9 m floor of §5.2.2. Stair dimensions are screened against evacuation limits;
the reviewer confirms which flights serve evacuation.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import get_project_unit

from axiom.findings import Category, CheckStatus, Finding, Severity
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, Rule, RuleMeta, Scope, ruleset_version
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _greater, _scaled, _width
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

STANDARD = "СП РК 2.02-101-2022"
SOURCE_URL = "https://new-shop.ksm.kz/media/egfntd/ntdgo/C%D0%9F_%D0%A0%D0%9A_2.02-101.pdf"
EXIT_MIN_WIDTH_M = 0.9  # §5.2.2, "во всех остальных случаях"; 1.2 m applies above occupancy thresholds
EXIT_MIN_HEIGHT_M = 2.0  # §5.2.1, except exits to a technical floor (§5.2.3, 1.8 m)
TECHNICAL_EXIT_MIN_HEIGHT_M = 1.8  # §5.2.3
TREAD_MIN_M = 0.25  # §5.3.11, strictly "более 0,25 м"
RISER_MAX_M = 0.22  # §5.3.12, "не более 0,22 м"
STAIR_PSET = "Pset_StairFlightCommon"
PASS = CheckResult(CheckStatus.PASS)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _result(
    status: CheckStatus,
    clause: str,
    key: str,
    expected: str,
    message: str,
    *,
    actual: str | None = None,
    source: str = "",
) -> CheckResult:
    evidence = {"clause": clause, **({"measurement_source": source} if source else {})}
    return CheckResult(status, key, expected, actual, f"{STANDARD} §{clause}. {message}", evidence)


def _length(
    element: entity_instance, attribute: str, *fallback_sets: str, quantity: str = ""
) -> tuple[float | None, str]:
    """An IFC attribute in project units, else the property `quantity` (default: same name), own unit."""
    unit = get_project_unit(element.file, "LENGTHUNIT", use_cache=True)
    value = _scaled(getattr(element, attribute, None), unit, "LENGTHUNIT")
    if value is not None and value > 0:
        return value, f"{element.is_a()}.{attribute}"
    return _width(element, quantity or attribute, *fallback_sets)


def _is_exit(door: entity_instance) -> bool:
    # Unknown FireExit is not applicable: flagging every door would bury the real failures (audit item 5).
    return get_pset(door, DOOR_PSET, "FireExit") is True


def _exit_width(door: entity_instance) -> CheckResult:
    if not _is_exit(door):
        return NOT_APPLICABLE
    expected = f"Clear exit width ≥ {EXIT_MIN_WIDTH_M:.2f} m"
    clear, source = _width(door, "ClearWidth", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is None:
        overall, source = _length(door, "OverallWidth", DOOR_QTO, "BaseQuantities", quantity="Width")
        if overall is not None and _greater(EXIT_MIN_WIDTH_M, overall):
            return _result(
                CheckStatus.FAIL,
                "5.2.2",
                "exit:width",
                expected,
                f"Even the overall width ({source}) is below the minimum clear width.",
                actual=f"{overall:g} m overall",
                source=source,
            )
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.2.2",
            "exit:width_unknown",
            expected,
            "Provide Pset_DoorCommon.ClearWidth for this evacuation exit.",
        )
    if _greater(EXIT_MIN_WIDTH_M, clear):
        return _result(
            CheckStatus.FAIL,
            "5.2.2",
            "exit:width",
            expected,
            f"{source} is below the minimum clear width of an evacuation exit.",
            actual=f"{clear:g} m",
            source=source,
        )
    return PASS


def _exit_height(door: entity_instance) -> CheckResult:
    if not _is_exit(door):
        return NOT_APPLICABLE
    clause = "5.2.1, 5.2.3"
    expected = (
        f"Clear exit height ≥ {EXIT_MIN_HEIGHT_M:g} m ({TECHNICAL_EXIT_MIN_HEIGHT_M:g} m on technical floors)"
    )
    clear, source = _width(door, "ClearHeight", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is not None and not _greater(EXIT_MIN_HEIGHT_M, clear):
        return PASS
    height, kind = clear, "clear"
    if clear is None:
        height, source = _length(door, "OverallHeight", DOOR_QTO, "BaseQuantities", quantity="Height")
        kind = "overall"
    actual = f"{height:g} m {kind}" if height is not None else None
    if height is not None and _greater(TECHNICAL_EXIT_MIN_HEIGHT_M, height):
        return _result(
            CheckStatus.FAIL,
            clause,
            "exit:height",
            expected,
            f"{source} is below the minimum even for a technical-floor exit.",
            actual=actual,
            source=source,
        )
    return _result(
        CheckStatus.INSUFFICIENT_DATA,
        clause,
        "exit:height_unknown",
        expected,
        "Confirm whether this exit serves a technical floor."
        if clear is not None
        else "Provide the clear height and confirm whether this exit serves a technical floor.",
        actual=actual,
        source=source,
    )


def _stair_check(attribute: str, clause: str, key: str, expected: str, ok: Callable[[float], bool]):
    def check(flight: entity_instance) -> CheckResult:
        # IFC4 moved the stair dimensions from attributes to Pset_StairFlightCommon.
        value, source = _width(flight, attribute, STAIR_PSET)
        if value is None:
            value, source = _length(flight, attribute)
        if value is None:
            return _result(
                CheckStatus.INSUFFICIENT_DATA,
                clause,
                f"stair:{key}_unknown",
                expected,
                f"Provide {attribute} on the stair flight (attribute or {STAIR_PSET}).",
            )
        if ok(value):
            return PASS
        return _result(
            CheckStatus.FAIL,
            clause,
            f"stair:{key}",
            expected,
            f"{source} is outside the evacuation limit. Confirm that the flight serves evacuation.",
            actual=f"{value:g} m",
            source=source,
        )

    return check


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
        RuleSource(kind="project_rule", reference=STANDARD, edition="2022", clause=clause, uri=SOURCE_URL),
        inputs,
    )


FIRE_RULES = (
    Rule(
        _meta(
            "KZ-FIRE-001",
            "Evacuation exit clear width (0.90 m floor)",
            "5.2.2",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearWidth or IfcDoor.OverallWidth"),
        ),
        _exit_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-002",
            "Evacuation exit height",
            "5.2.1, 5.2.3",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearHeight or IfcDoor.OverallHeight"),
        ),
        _exit_height,
    ),
    Rule(
        _meta(
            "KZ-FIRE-003",
            "Stair tread screening for evacuation",
            "5.3.11",
            ("IfcStairFlight",),
            ("TreadLength",),
        ),
        _stair_check(
            "TreadLength",
            "5.3.11",
            "tread",
            f"Tread > {TREAD_MIN_M:g} m on evacuation stairs",
            lambda v: _greater(v, TREAD_MIN_M),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-004",
            "Stair riser screening for evacuation",
            "5.3.12",
            ("IfcStairFlight",),
            ("RiserHeight",),
        ),
        _stair_check(
            "RiserHeight",
            "5.3.12",
            "riser",
            f"Riser ≤ {RISER_MAX_M:g} m on evacuation stairs",
            lambda v: not _greater(v, RISER_MAX_M),
        ),
    ),
)
FIRE_RULE_IDS = frozenset(r.meta.id for r in FIRE_RULES)


def run_fire(ifc_path: Path, model_id: int) -> AuditOutput:
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    for meta, check in FIRE_RULES:
        tally: Counter = Counter()
        for ifc_class in meta.applies_to:
            for element in model.by_type(ifc_class):
                try:
                    result = check(element)
                except Exception as exc:  # noqa: BLE001 - isolate malformed evidence to this element
                    log.warning("rule %s failed on #%s: %s", meta.id, element.id(), exc)
                    result = _result(
                        CheckStatus.ERROR,
                        meta.source.clause or "",
                        "rule:error",
                        meta.name,
                        "Could not read the IFC measurement.",
                    )
                tally[result.status.value] += 1
                if result.status in REPORTED:
                    findings.append(_finding(model_id, meta, element, result))
        counts[meta.id] = dict(tally) or {CheckStatus.NOT_APPLICABLE.value: 1}
    return AuditOutput(
        tuple(findings), counts, ruleset_version(FIRE_RULES), tuple(r.meta for r in FIRE_RULES)
    )
