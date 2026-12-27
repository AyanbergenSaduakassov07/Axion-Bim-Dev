"""Wave 15: declared-scope checks from СП РК 3.02-109-2012 (lifts, room height) and 2.02-01 5.2.2 exits.

Every input is declared in Axiom_KzNorm; nothing here invents a threshold the register quote lacks.
"""

from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_predefined_type, get_pset, get_type

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE

from .common import (
    UNMATCHED,
    NormRule,
    declared_value,
    dimension,
    labels,
    matches,
    missing,
    note_input,
    room_height,
    rule,
    undecided,
)
from .geometry6 import _condition
from .geometry10 import _count, _flagged, _len, _number
from .geometry11 import EVAC_STANDARD, EVAC_TYPES
from .measure import INPUTS, checks, declared_bool, measurement_missing

MULTI_STANDARD = ("СП РК 3.02-109-2012", "Астана 2024, официальное издание")
MULTI = ("multifunctional",)
OFFICE_HEIGHT = 2.7  # м, 4.4.1.9
LIFT_SPEED = (1.6, 7.0)  # м/с, 4.4.3.3
FIRE_LIFT_HEIGHT = 50  # м, 4.3.26 and 4.3.15
FIRE_LIFT_DISTANCE = 60  # м, 4.3.15
CONTROL_PANEL_DISTANCE = 3  # м, 4.4.3.14
OFFICE_WORDS = ("офис", "office", "комната для перерыва", "break room")
# 5.2.2: sliding, lifting (подъёмно-опускные), rolling and revolving doors; IFC4 spellings included
BLOCKED_OPERATIONS = ("SLIDING", "LIFTING", "ROLLINGUP", "REVOLVING")  # as substrings: DOUBLE_DOOR_*, IFC4.3


def _office_height(space: entity_instance) -> CheckResult:
    scope = declared_bool(space, "MultiUseOfficeScope")
    if scope is None and not matches(labels(space), OFFICE_WORDS):
        return UNMATCHED
    if scope is False:
        return NOT_APPLICABLE
    height = room_height(space)
    return measurement_missing(height) if height[0] is None else dimension(height, "м", minimum=OFFICE_HEIGHT)


def _passenger_lift_speed(lift: entity_instance) -> CheckResult:
    kind = get_predefined_type(lift)
    if kind in (None, "NOTDEFINED", "USERDEFINED"):
        return missing("property:unknown", "IfcTransportElement.PredefinedType")
    if kind != "ELEVATOR":
        return NOT_APPLICABLE
    use = declared_value(lift, "LiftUse")  # 4.4.3.3 covers passenger lifts, not freight or fire lifts
    if use not in ("passenger", "freight", "fire"):
        return missing("property:unknown", f"{INPUTS}.LiftUse")
    if use != "passenger":
        return NOT_APPLICABLE
    note_input("LiftUse")
    return dimension(_number(lift, "RatedSpeedMps"), "м/с", minimum=LIFT_SPEED[0], maximum=LIFT_SPEED[1])


def _underground_gate(building: entity_instance, result: CheckResult) -> CheckResult:
    underground, source = _count(building, "UndergroundStoreyCount")
    if underground is None:
        return missing("property:unknown", source)
    if underground >= 2:  # a multi-storey underground space needs a fire lift of its own
        return undecided(
            "пожарный лифт многоэтажного подземного пространства", "fire lift count of the underground space"
        )
    return result


def _fire_lift_count(building: entity_instance) -> CheckResult:
    height, source = _number(building, "BuildingHeightM")
    if height is None:
        return missing("property:unknown", source)
    # 4.3.26 asks for the count per fire compartment (and per underground space): one building-wide
    # total decides only a single-compartment building.
    compartments, source = _count(building, "FireCompartmentCount")
    if compartments is None:
        return missing("property:unknown", source)
    if compartments != 1:
        return undecided("число пожарных лифтов в каждом пожарном отсеке", "per-compartment fire lift count")
    required = 2 if height > FIRE_LIFT_HEIGHT else 1
    result = dimension(_count(building, "FireLiftCount"), "", minimum=required)
    if result.status != CheckStatus.PASS:
        return result
    return _underground_gate(building, result)


def _fire_lift_distance(storey: entity_instance) -> CheckResult:
    level, _ = _number(storey, "LevelAboveGradeM")
    if level is None:
        return UNMATCHED
    parent = next((r.RelatingObject for r in storey.Decomposes), None)
    siblings = [
        s
        for r in getattr(parent, "IsDecomposedBy", ())
        for s in r.RelatedObjects
        if s.is_a("IfcBuildingStorey")
    ]
    levels = [_number(s, "LevelAboveGradeM")[0] for s in siblings] or [level]
    known = [x for x in levels if x is not None]
    parts = (
        [_len(storey, "MaxDistanceToFireLiftM", maximum=FIRE_LIFT_DISTANCE)]
        if level >= FIRE_LIFT_HEIGHT
        else []
    )
    if level <= min(known):  # the first storey carries the street-exit requirement
        if None in levels:
            parts.append(missing("property:unknown", "Axiom_KzNorm.LevelAboveGradeM of every storey"))
        elif max(known) >= FIRE_LIFT_HEIGHT:
            parts.append(_condition(storey, "FireLiftLobbyExitsToStreet"))
    return checks(*parts) if parts else NOT_APPLICABLE


def _control_panel(lift: entity_instance) -> CheckResult:
    return checks(
        _len(lift, "ShaftToControlPanelM", maximum=CONTROL_PANEL_DISTANCE),
        _condition(lift, "NoUnrelatedDevicesInControlRoom"),
    )


def _operation(door: entity_instance) -> str | None:
    operation = getattr(door, "OperationType", None)
    if operation in (None, "NOTDEFINED"):
        operation = getattr(get_type(door), "OperationType", None)
    return None if operation in (None, "NOTDEFINED", "USERDEFINED") else operation


_NOT_AN_EXIT = CheckResult(
    CheckStatus.NOT_EVALUATED,
    "door:fire_exit_unknown",
    expected="Pset_DoorCommon.FireExit",
    message="Не проверено: у двери не указано, что она эвакуационный выход (Pset_DoorCommon.FireExit).",
)


def _exit_door(door: entity_instance) -> CheckResult:
    exit_flag = get_pset(door, "Pset_DoorCommon", "FireExit")
    if exit_flag is False:
        return NOT_APPLICABLE
    operation = _operation(door)
    blocked = declared_bool(door, "Turnstile") is True or bool(
        operation and any(word in operation for word in BLOCKED_OPERATIONS)
    )
    if exit_flag is not True:
        # only a door that would break 5.2.2 if it were an exit needs the flag; the rest is not evaluated
        return missing("property:unknown", "Pset_DoorCommon.FireExit") if blocked else _NOT_AN_EXIT
    if blocked:
        return CheckResult(
            CheckStatus.FAIL,
            "door:operation",
            "не раздвижная, подъёмно-опускная, вращающаяся дверь и не турникет",
            operation or "Turnstile",
            "В проёме эвакуационного выхода такая дверь или турникет не допускаются.",
            {"operation": operation},
        )
    if operation is None:
        return missing("property:unknown", "OperationType")
    return undecided(
        "предметы, препятствующие проходу, и другие устройства", "обмер проёма и обстановки в модели"
    )


RULES: tuple[NormRule, ...] = (
    rule(
        MULTI_STANDARD,
        "4.4.1.9",
        "Высота офисных помещений и комнат для перерыва",
        MULTI,
        "IfcSpace",
        ("FinishCeilingHeight", "MultiUseOfficeScope"),
        _office_height,
    ),
    rule(
        MULTI_STANDARD,
        "4.4.3.3",
        "Скорость пассажирских лифтов в высотных зданиях",
        MULTI,
        "IfcTransportElement",
        ("HighRiseBuilding", "RatedSpeedMps", "LiftUse"),
        _flagged("HighRiseBuilding", _passenger_lift_speed),
    ),
    rule(
        MULTI_STANDARD,
        "4.3.26",
        "Число пожарных лифтов в пожарном отсеке",
        MULTI,
        "IfcBuilding",
        ("BuildingHeightM", "FireLiftCount", "FireCompartmentCount", "UndergroundStoreyCount"),
        _fire_lift_count,
    ),
    rule(
        MULTI_STANDARD,
        "4.3.15",
        "Расстояние до пожарного лифта на уровне 50 м и выше",
        MULTI,
        "IfcBuildingStorey",
        ("LevelAboveGradeM", "MaxDistanceToFireLiftM", "FireLiftLobbyExitsToStreet"),
        _fire_lift_distance,
    ),
    rule(
        MULTI_STANDARD,
        "4.4.3.14",
        "Расстояние от шахты до пульта управления лифтом",
        MULTI,
        "IfcTransportElement",
        ("ShaftToControlPanelM", "NoUnrelatedDevicesInControlRoom"),
        _control_panel,
    ),
    rule(
        EVAC_STANDARD,
        "5.2.2",
        "Двери и турникеты в проёмах эвакуационных выходов",
        EVAC_TYPES,
        "IfcDoor",
        ("Pset_DoorCommon.FireExit", "OperationType", "Turnstile"),
        _exit_door,
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["RULES", "rules_for"]
