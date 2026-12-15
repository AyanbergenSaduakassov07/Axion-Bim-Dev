"""Stair, guard, ramp and accessible cabin checks from the wave-6 register."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_aggregate, get_parts, get_predefined_type, get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _greater, _length
from axiom.rules.kz_mgn import _measure

from .common import (
    ACCESS_STANDARD,
    HEALTHCARE_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    Measurement,
    dimension,
    missing,
    rule,
)
from .doors import FIRE_STANDARD
from .geometry5 import ACCESS_TYPES, ADMIN_STANDARD
from .measure import INPUTS, checks, declared_bool, declared_length
from .residential import STANDARD as RESIDENTIAL_STANDARD
from .stairs import STAIR_PSET, STAIR_QTO

# Exported step values carry rounding noise (3000/17 mm vs 176.4706 mm); 1 mm is the
# precision of the source data, not a norm allowance.
STEP_ROUNDING_TOLERANCE_M = 0.001

type Check = Callable[[entity_instance], CheckResult]


def _scoped(flag: str, check: Check, element: entity_instance) -> CheckResult:
    scope = declared_bool(element, flag)
    if scope is None:
        return UNMATCHED
    return check(element) if scope else NOT_APPLICABLE


def _declared(element: entity_instance, key: str) -> Measurement:
    value = _measure(element, INPUTS, key, "LENGTHUNIT")
    return value if value is not None and value >= 0 else None, f"{INPUTS}.{key}"


def _condition(element: entity_instance, key: str, expected: bool = True) -> CheckResult:
    value = declared_bool(element, key)
    source = f"{INPUTS}.{key}"
    if value is None:
        return missing("property:unknown", source)
    if value is expected:
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "property:condition",
        f"{source} = {expected}",
        str(value),
        "Заявленное условие не соответствует требованию нормы.",
        {"property_source": source, "measured": value},
    )


def _step_bounds(flight: entity_instance, key: str, *, require_range: bool) -> tuple[float, float] | None:
    low_key, high_key = f"Min{key}", f"Max{key}"
    declarations = get_pset(flight, INPUTS) or {}
    if require_range or low_key in declarations or high_key in declarations:
        low, _ = declared_length(flight, low_key)
        high, _ = declared_length(flight, high_key)
        return (low, high) if low is not None and high is not None and not _greater(low, high) else None
    value, _ = _length(flight, key, STAIR_PSET, STAIR_QTO)
    return (value, value) if value is not None else None


def _step_consistency(key: str, stair: entity_instance) -> CheckResult:
    flights = [part for part in get_parts(stair) if part.is_a("IfcStairFlight")]
    bounds = [_step_bounds(flight, key, require_range=len(flights) == 1) for flight in flights]
    known = [bound for bound in bounds if bound is not None]
    if not known or len(known) != len(flights):
        source = f"{key} каждого марша или пары {INPUTS}.Min{key}/Max{key}"
        return missing("flight_dimensions:unknown", source)
    low = min(lo for lo, _ in known)
    high = max(hi for _, hi in known)
    result = dimension((high, f"{key} по маршам IfcStair"), "м", maximum=low + STEP_ROUNDING_TOLERANCE_M)
    if result.status == CheckStatus.FAIL:
        note = f" Допуск на округление экспортированных значений: {STEP_ROUNDING_TOLERANCE_M:g} м."
        return replace(result, message=result.message + note)
    return result


def _landing_width(landing: entity_instance) -> CheckResult:
    flight_width, source = declared_length(landing, "AdjoiningFlightClearWidth")
    if flight_width is None:
        return missing("measurement:unknown", source)
    width = declared_length(landing, "ClearWidth", "Pset_SlabCommon", "Qto_SlabBaseQuantities")
    return dimension(width, "м", minimum=flight_width)


def _egress_landing(landing: entity_instance) -> CheckResult:
    if get_predefined_type(landing) != "LANDING":
        return NOT_APPLICABLE
    return _scoped("OnEgressRoute", _landing_width, landing)


def _child_guard(guard: entity_instance) -> CheckResult:
    use = get_pset(guard, INPUTS, "ChildGuardCase")
    height = _declared(guard, "GuardHeight")
    if use == "porch":
        count = get_pset(guard, INPUTS, "PorchStepCount")
        if type(count) is not int or count < 0:
            return missing("property:unknown", f"{INPUTS}.PorchStepCount")
        return dimension(height, "м", minimum=0.8) if count >= 3 else NOT_APPLICABLE
    if use not in ("stair", "special_preschool_stair"):
        return NOT_APPLICABLE if use == "other" else UNMATCHED
    minimum = 1.2
    if use == "special_preschool_stair":
        mesh = declared_bool(guard, "HasContinuousGuardMesh")
        if mesh is None:
            return missing("property:unknown", f"{INPUTS}.HasContinuousGuardMesh")
        minimum = 1.5 if mesh else 1.8
    return checks(
        dimension(height, "м", minimum=minimum),
        dimension(_declared(guard, "VerticalGuardGap"), "м", maximum=0.1),
        _condition(guard, "HasHorizontalGuardDivisions", False),
    )


def _level_guard(space: entity_instance) -> CheckResult:
    drop, source = _declared(space, "FloorLevelDifference")
    stage = declared_bool(space, "StageAudienceEdge")
    if stage is True or (drop is not None and not _greater(drop, 1.0)):
        return NOT_APPLICABLE
    if drop is None or stage is None:
        source = source if drop is None else f"{INPUTS}.StageAudienceEdge"
        return missing("measurement:unknown", source)
    alternative = declared_bool(space, "EquivalentFallProtection")
    if alternative is True:
        return PASS
    children = declared_bool(space, "ChildrenUseLevelEdge")
    if children is None or alternative is None:
        key = "ChildrenUseLevelEdge" if children is None else "EquivalentFallProtection"
        return missing("property:unknown", f"{INPUTS}.{key}")
    if children:
        return missing("guard_limit:unknown", "уточнение требования «до 1,1 м» для помещений с детьми")
    return dimension(_declared(space, "GuardHeight"), "м", minimum=0.9)


def _ramp_kerbs(flight: entity_instance) -> CheckResult:
    height = dimension(_declared(flight, "LongitudinalKerbHeight"), "м", minimum=0.05)
    drop, source = _declared(flight, "TransverseEdgeDrop")
    if drop is None:
        return checks(height, missing("measurement:unknown", source))
    return checks(height, _condition(flight, "HasTransverseKerb")) if _greater(drop, 0.45) else height


def _edge_handrail(space: entity_instance) -> CheckResult:
    drop, source = _declared(space, "FloorLevelDifference")
    if drop is None:
        return missing("measurement:unknown", source)
    return _condition(space, "HasGuardHandrail") if _greater(drop, 0.45) else NOT_APPLICABLE


def _guard_handrails(element: entity_instance) -> CheckResult:
    if element.is_a("IfcSpace"):
        return _scoped("AccessibleLevelEdge", _edge_handrail, element)
    flag = "AccessibleRamp" if element.is_a("IfcRamp") else "AccessibleStair"
    return _scoped(flag, partial(_condition, key="GuardHandrailsBothSides"), element)


def _step_edges(flight: entity_instance) -> CheckResult:
    exposed = declared_bool(flight, "HasExposedStepEdges")
    if exposed is None:
        return missing("property:unknown", f"{INPUTS}.HasExposedStepEdges")
    value, source = _declared(flight, "MaxNosingRadius")
    radius = dimension((value, source), "м", maximum=0.05)
    if value == 0:
        radius = CheckResult(
            CheckStatus.FAIL,
            "nosing:sharp",
            "Закруглённая кромка ступени",
            "0 м",
            "Нулевой радиус означает отсутствие закругления.",
            {"measurement_source": source, "measured": value},
        )
    if not exposed:
        return radius
    return checks(radius, dimension(_declared(flight, "ExposedStepKerbHeight"), "м", minimum=0.02))


def _accessible_step_edges(flight: entity_instance) -> CheckResult:
    scope = declared_bool(flight, "AccessibleStair")
    if scope is None:
        parent = get_aggregate(flight)
        scope = declared_bool(parent, "AccessibleStair") if parent is not None else None
    if scope is None:
        return UNMATCHED
    return _step_edges(flight) if scope else NOT_APPLICABLE


def _ramp_returns(ramp: entity_instance) -> CheckResult:
    returns = _condition(ramp, "HasFourRoundedHorizontalReturns")
    if returns.status != CheckStatus.PASS:
        return returns
    shortest = _declared(ramp, "ShortestHandrailReturn")
    longest = _declared(ramp, "LongestHandrailReturn")
    return checks(
        dimension(shortest, "м", minimum=0.3),
        dimension(longest, "м", minimum=0.3),
    )


def _cabin_dimensions(lift: entity_instance, width: float, depth: float) -> CheckResult:
    return checks(
        dimension(_declared(lift, "CabinClearWidth"), "м", minimum=width),
        dimension(_declared(lift, "CabinClearDepth"), "м", minimum=depth),
    )


def _typed_lift(flag: str, check: Check, lift: entity_instance) -> CheckResult:
    kind = get_predefined_type(lift)
    if kind is not None and kind not in ("ELEVATOR", "USERDEFINED"):
        return NOT_APPLICABLE
    return _scoped(flag, check, lift)


def _wheelchair_lift(element: entity_instance) -> CheckResult:
    if element.is_a("IfcBuilding"):
        return _scoped(
            "HasRoomsBeyondEntryStorey", partial(_condition, key="LiftServesNonEntryRooms"), element
        )
    return _typed_lift("WheelchairLift", partial(_cabin_dimensions, width=1.3, depth=2.1), element)


def _call_point(space: entity_instance) -> CheckResult:
    width, width_source = _declared(space, "CallClearWidth")
    depth, depth_source = _declared(space, "CallClearDepth")
    if width is None or depth is None:
        return missing("measurement:unknown", width_source if width is None else depth_source)
    source = f"{width_source}, {depth_source}"
    return checks(
        dimension((min(width, depth), source), "м", minimum=0.9),
        dimension((max(width, depth), source), "м", minimum=1.2),
        dimension(_declared(space, "CallButtonHeight"), "м", minimum=0.9, maximum=1.2),
    )


def _cabin_rails(lift: entity_instance) -> CheckResult:
    sides = _condition(lift, "HasHandrailsOnThreeSides")
    if sides.status != CheckStatus.PASS:
        return sides
    return checks(
        dimension(_declared(lift, "LowestCabinHandrail"), "м", minimum=0.8, maximum=0.9),
        dimension(_declared(lift, "HighestCabinHandrail"), "м", minimum=0.8, maximum=0.9),
        dimension(_declared(lift, "MaxCabinHandrailGap"), "м", maximum=0.15),
    )


def _staff_lift(lift: entity_instance) -> CheckResult:
    return checks(
        _cabin_dimensions(lift, 1.1, 1.4),
        dimension(_declared(lift, "CabinDoorClearWidth"), "м", minimum=0.9),
    )


def _lobby_width(space: entity_instance) -> CheckResult:
    rows = get_pset(space, INPUTS, "LiftRowCount")
    if type(rows) is not int or rows not in (1, 2):
        return missing("lift_rows:unknown", f"{INPUTS}.LiftRowCount (1 или 2)")
    shallow, shallow_source = declared_length(space, "ShallowestCabinDepth")
    deep, deep_source = declared_length(space, "DeepestCabinDepth")
    if shallow is None or deep is None:
        return missing("measurement:unknown", shallow_source if shallow is None else deep_source)
    if _greater(shallow, deep):
        return missing("cabin_depths:inconsistent", f"{shallow_source}, {deep_source}")
    minimum = shallow * (1.3 if rows == 1 else 2)
    if not _greater(2.1, deep):
        minimum = max(minimum, 2.5)
    return dimension(_declared(space, "LobbyClearWidth"), "м", minimum=minimum)


def _wc_cabin(space: entity_instance) -> CheckResult:
    return checks(
        dimension(_declared(space, "WcCabinClearWidth"), "м", minimum=1.65),
        dimension(_declared(space, "WcCabinClearDepth"), "м", minimum=1.8),
        _condition(space, "HasWallMountedGrabBars"),
    )


def _sanitary_cabin(space: entity_instance) -> CheckResult:
    wc = declared_bool(space, "WheelchairWcCabin")
    shower = declared_bool(space, "AccessibleShower")
    bath = declared_bool(space, "AccessibleBath")
    if not any((wc, shower, bath)):
        return UNMATCHED if None in (wc, shower, bath) else NOT_APPLICABLE

    def fixture(flag: str, value: bool | None, check: Callable[[], CheckResult]) -> CheckResult:
        if value is None:  # an unknown fixture is never counted as compliant
            return missing("property:unknown", f"{INPUTS}.{flag}")
        return check() if value else PASS

    return checks(
        fixture("WheelchairWcCabin", wc, lambda: _wc_cabin(space)),
        fixture(
            "AccessibleShower",
            shower,
            lambda: dimension(
                _declared(space, "ShowerVerticalHandrailHeight"), "м", minimum=0.9, maximum=1.3
            ),
        ),
        fixture("AccessibleBath", bath, lambda: _condition(space, "HasHorizontalBathHandrails")),
    )


def _consultation_room(space: entity_instance) -> CheckResult:
    return checks(
        dimension(_declared(space, "DeskApproachClearWidth"), "м", minimum=1.2),
        dimension(_declared(space, "WheelchairTurningDiameter"), "м", minimum=1.4),
    )


def _wc_door_clearance(space: entity_instance) -> CheckResult:
    return dimension(_declared(space, "WcFrontToDoorClearance"), "м", minimum=1.2)


RULES = (
    rule(
        FIRE_STANDARD,
        "5.3.8",
        "Одинаковая ширина проступей эвакуационной лестницы",
        ACCESS_TYPES,
        "IfcStair",
        ("OnEgressRoute", "IfcStairFlight.TreadLength", "MinTreadLength", "MaxTreadLength"),
        partial(_scoped, "OnEgressRoute", partial(_step_consistency, "TreadLength")),
    ),
    rule(
        FIRE_STANDARD,
        "5.3.9",
        "Одинаковая высота ступеней эвакуационной лестницы",
        ACCESS_TYPES,
        "IfcStair",
        ("OnEgressRoute", "IfcStairFlight.RiserHeight", "MinRiserHeight", "MaxRiserHeight"),
        partial(_scoped, "OnEgressRoute", partial(_step_consistency, "RiserHeight")),
    ),
    rule(
        FIRE_STANDARD,
        "5.3.20",
        "Ширина площадки эвакуационной лестницы",
        tuple(use for use in ACCESS_TYPES if use not in PUBLIC_TYPES),
        "IfcSlab",
        ("OnEgressRoute", "ClearWidth", "AdjoiningFlightClearWidth"),
        _egress_landing,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.3",
        "Ограждения лестниц и крылец для детей",
        ("school", "preschool"),
        "IfcRailing",
        (
            "ChildGuardCase",
            "PorchStepCount",
            "HasContinuousGuardMesh",
            "GuardHeight",
            "VerticalGuardGap",
            "HasHorizontalGuardDivisions",
        ),
        _child_guard,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.57",
        "Защита у перепада уровней пола",
        PUBLIC_TYPES,
        "IfcSpace",
        (
            "OpenLevelEdge",
            "StageAudienceEdge",
            "FloorLevelDifference",
            "ChildrenUseLevelEdge",
            "EquivalentFallProtection",
            "GuardHeight",
        ),
        partial(_scoped, "OpenLevelEdge", _level_guard),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.24",
        "Бортики доступного пандуса",
        ACCESS_TYPES,
        "IfcRampFlight",
        ("AccessibleRamp", "LongitudinalKerbHeight", "TransverseEdgeDrop", "HasTransverseKerb"),
        partial(_scoped, "AccessibleRamp", _ramp_kerbs),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.25",
        "Ограждения с поручнями на доступных путях",
        ACCESS_TYPES,
        ("IfcStair", "IfcRamp", "IfcSpace"),
        (
            "AccessibleStair",
            "AccessibleRamp",
            "GuardHandrailsBothSides",
            "AccessibleLevelEdge",
            "FloorLevelDifference",
            "HasGuardHandrail",
        ),
        _guard_handrails,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.29",
        "Закругления и бортики ступеней",
        ACCESS_TYPES,
        "IfcStairFlight",
        ("AccessibleStair", "HasExposedStepEdges", "MaxNosingRadius", "ExposedStepKerbHeight"),
        _accessible_step_edges,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.36",
        "Вылеты поручней пандуса",
        ACCESS_TYPES,
        "IfcRamp",
        (
            "AccessibleRamp",
            "HasFourRoundedHorizontalReturns",
            "ShortestHandrailReturn",
            "LongestHandrailReturn",
        ),
        partial(_scoped, "AccessibleRamp", _ramp_returns),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.4.1",
        "Наличие лифта и габариты кабины для кресла-коляски",
        ACCESS_TYPES,
        ("IfcBuilding", "IfcTransportElement"),
        (
            "HasRoomsBeyondEntryStorey",
            "LiftServesNonEntryRooms",
            "WheelchairLift",
            "CabinClearWidth",
            "CabinClearDepth",
        ),
        _wheelchair_lift,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.4.3",
        "Свободная зона и высота кнопки вызова лифта",
        ACCESS_TYPES,
        "IfcSpace",
        ("LiftCallPoint", "CallClearWidth", "CallClearDepth", "CallButtonHeight"),
        partial(_scoped, "LiftCallPoint", _call_point),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.4.5",
        "Поручни доступной кабины лифта",
        ACCESS_TYPES,
        "IfcTransportElement",
        (
            "MgnLift",
            "HasHandrailsOnThreeSides",
            "LowestCabinHandrail",
            "HighestCabinHandrail",
            "MaxCabinHandrailGap",
        ),
        partial(_typed_lift, "MgnLift", _cabin_rails),
    ),
    rule(
        ADMIN_STANDARD,
        "4.4.3.1",
        "Габариты кабины и двери лифта для сотрудников",
        ("administrative",),
        "IfcTransportElement",
        ("StaffWheelchairLift", "CabinClearWidth", "CabinClearDepth", "CabinDoorClearWidth"),
        partial(_typed_lift, "StaffWheelchairLift", _staff_lift),
    ),
    rule(
        ADMIN_STANDARD,
        "4.4.3.4",
        "Ширина лифтового холла",
        ("administrative",),
        "IfcSpace",
        ("LiftLobby", "LiftRowCount", "ShallowestCabinDepth", "DeepestCabinDepth", "LobbyClearWidth"),
        partial(_scoped, "LiftLobby", _lobby_width),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.6.12",
        "Доступные санитарные кабины и поручни",
        ("healthcare",),
        "IfcSpace",
        (
            "WheelchairWcCabin",
            "WcCabinClearWidth",
            "WcCabinClearDepth",
            "HasWallMountedGrabBars",
            "AccessibleShower",
            "ShowerVerticalHandrailHeight",
            "AccessibleBath",
            "HasHorizontalBathHandrails",
        ),
        _sanitary_cabin,
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.6.13",
        "Подъезд к столу и разворот кресла-коляски",
        ("healthcare",),
        "IfcSpace",
        ("WheelchairConsultationRoom", "DeskApproachClearWidth", "WheelchairTurningDiameter"),
        partial(_scoped, "WheelchairConsultationRoom", _consultation_room),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.5.6.6",
        "Свободный проход каталки через лифт",
        ("healthcare",),
        "IfcTransportElement",
        ("TrolleyLift", "FreePassageForTrolley1mBy2m"),
        partial(_typed_lift, "TrolleyLift", partial(_condition, key="FreePassageForTrolley1mBy2m")),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.6.8",
        "Свободное расстояние от унитаза до двери",
        ("residential",),
        "IfcSpace",
        ("ResidentialWc", "WcFrontToDoorClearance"),
        partial(_scoped, "ResidentialWc", _wc_door_clearance),
    ),
)
