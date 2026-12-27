"""Wave 17 (W69): the remaining register clauses whose quoted text decides something from declared inputs.

Every threshold is in the clause quote. A clause part the quote does not fix returns `undecided`, never PASS.
"""

from __future__ import annotations

from collections.abc import Callable

from ifcopenshell import entity_instance

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _containing_building, _greater

from .common import (
    ACCESS_STANDARD,
    HEALTHCARE_STANDARD,
    PRESCHOOL_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    NormRule,
    declared_value,
    dimension,
    floor_area,
    missing,
    resolve_building_use,
    rule,
    undecided,
)
from .measure import (
    INPUTS,
    condition,
    declared_bool,
    declared_count,
    declared_length,
    declared_number,
    table_id,
)

SCHOOL_STANDARD = ("СН РК 3.02-11-2011", "Астана 2024, официальное издание")
EVACUATION_STANDARD = ("СН РК 2.02-01-2023", "Астана 2023, официальное издание")
DAYLIGHT_STANDARD = ("СН РК 2.04-01-2011", "Астана 2024, официальное издание")
LIGHTING_STANDARD = ("СП РК 2.04-104-2012", "Астана 2024, официальное издание")
WATER_STANDARD = ("СП РК 4.01-101-2012", "Астана 2025, официальное издание")
HVAC_STANDARD = ("СП РК 4.02-101-2012", "Астана 2024, официальное издание")

PUBLIC_AND_MIXED = (*PUBLIC_TYPES, "multifunctional")
ALL_USES = (*PUBLIC_AND_MIXED, "residential")

# СП РК 3.02-107 4.2.2.28: persons per 1 m of exit width. The source prints "I, I" for the first group,
# so degree II is not decided.
PERSONS_PER_METRE = {"I": 165, "III": 115, "IV": 115, "IIIb": 115, "V": 80, "IIIa": 80, "IVa": 80}
# СП РК 3.02-107 table 15: m² of assembly hall per pupil (general school, boarding school)
HALL_AREA_PER_PUPIL = (0.7, 0.32)
# СП РК 3.02-110 4.4.2.6: minimum m² per group-cell room (general type, small type)
CLOAKROOM_AREA = (18, 15)
PANTRY_AREA = 3.8
ROOM_50 = 50
PER_CHILD = (2.5, 2.0)  # development centre playroom: nursery group, preschool group


def _scoped(
    flag: str, decide: Callable[[entity_instance], CheckResult]
) -> Callable[[entity_instance], CheckResult]:
    def check(element: entity_instance) -> CheckResult:
        scope = declared_bool(element, flag)
        if scope is None:
            return UNMATCHED
        return decide(element) if scope else NOT_APPLICABLE

    return check


def _unknown(source: str) -> CheckResult:
    return missing("property:unknown", source)


def _fail(expected: str, actual: str, status: CheckStatus = CheckStatus.FAIL) -> CheckResult:
    return CheckResult(
        status,
        "property:requirement",
        expected=expected,
        actual=actual,
        message="Указанные в модели значения не соответствуют требованиям пункта.",
    )


def _partial(result: CheckResult, not_checked: str, decidable_after: str) -> CheckResult:
    return undecided(not_checked, decidable_after) if result.status == CheckStatus.PASS else result


def _toilet_cabins(space: entity_instance) -> CheckResult:
    cabins = condition(space, "ToiletsInClosedCabins")
    if cabins.status != CheckStatus.PASS:
        return cabins
    return condition(space, "SeparateAccessibleToiletsProvided")


def _classroom_count(building: entity_instance) -> CheckResult:
    groups, group_source = declared_count(building, "TeachingGroupCount", minimum=1)
    rooms, room_source = declared_count(building, "MainClassroomCount")
    if groups is None or rooms is None:
        return _unknown(group_source if groups is None else room_source)
    # extra rooms per parallel are permitted, so only a shortfall is a violation
    return dimension((rooms, room_source), "", minimum=groups)


def _storey_height(storey: entity_instance) -> CheckResult:
    exception = declared_bool(storey, "NonstandardEquipmentHeight")
    if exception:
        return NOT_APPLICABLE  # 4.3.2.3 rooms follow the equipment
    height = declared_length(storey, "StoreyHeight")
    result = dimension(height, "м", maximum=3.6)
    if result.status == CheckStatus.FAIL and exception is None:
        return _unknown(f"{INPUTS}.NonstandardEquipmentHeight")
    return result


def _flight_width(flight: entity_instance) -> CheckResult:
    width = declared_length(flight, "ClearWidth")
    exit_width = declared_length(flight, "WidestStoreyExitWidth")
    if width[0] is None:
        return dimension(width, "м", minimum=1.35)
    if exit_width[0] is not None and _greater(exit_width[0], width[0]):
        return dimension(width, "м", minimum=exit_width[0])
    if exit_width[0] is None:
        return _unknown(exit_width[1])
    if not _greater(1.35, width[0]):
        return PASS
    return undecided(
        "минимальные значения 1,35 / 1,2 м по числу людей и назначению марша",
        "the rest of the 4.2.2.18 quote and the occupancy of the most populous floor",
    )


def _exit_flow(door: entity_instance) -> CheckResult:
    exempt = declared_bool(door, "CinemaClubTheatreOrSportsBuilding")
    if exempt:
        return NOT_APPLICABLE
    degree = declared_value(door, "FireResistanceDegree", tuple(PERSONS_PER_METRE))
    persons, source = declared_count(door, "EvacueeCount")
    width = declared_length(door, "ClearWidth", "Pset_DoorCommon", "Qto_DoorBaseQuantities")
    if exempt is None or degree not in PERSONS_PER_METRE:
        return _unknown(
            f"{INPUTS}.CinemaClubTheatreOrSportsBuilding и FireResistanceDegree "
            f"({' | '.join(PERSONS_PER_METRE)}; степень II в тексте пункта не читается)"
        )
    if persons is None or width[0] is None or width[0] <= 0:
        return _unknown(source if persons is None else width[1])
    return dimension(
        (persons / width[0], f"{source} / {width[1]}"), "чел/м", maximum=PERSONS_PER_METRE[degree]
    )


def _dead_end_capacity(space: entity_instance) -> CheckResult:
    persons, source = declared_count(space, "OccupantCapacity")
    if persons is None:
        return _unknown(source)
    result = dimension((persons, source), "чел", maximum=80)
    if result.status == CheckStatus.FAIL:
        building = _containing_building(space)
        if building is not None and resolve_building_use(building)["building_use"] == "school":
            return undecided(
                "вместимость свыше 80 чел. в общеобразовательном учреждении",
                "the 4.2.2.32 conditions (up to 125 persons), judged by KZ-NORM-3.02-107-2014-4.2.2.32",
            )
        return result
    return undecided("расстояния по таблице 9", "the Table 9 values in the register clause quote")


def _assembly_hall(space: entity_instance) -> CheckResult:
    pupils, source = declared_count(space, "PupilCount", minimum=1)
    boarding = declared_bool(space, "BoardingSchool")
    if pupils is None or boarding is None:
        return _unknown(source if pupils is None else f"{INPUTS}.BoardingSchool")
    return dimension(floor_area(space), "м²", minimum=HALL_AREA_PER_PUPIL[boarding] * pupils)


def _catchment(building: entity_instance) -> CheckResult:
    radius = declared_length(building, "PedestrianAccessRadius")
    return _partial(
        dimension(radius, "м", maximum=500),
        "размещение в соответствии с СП РК 3.01-101",
        "the placement requirements of СП РК 3.01-101",
    )


def _group_cell_area(space: entity_instance) -> CheckResult:  # noqa: PLR0911 - one return per quoted case
    rooms = ("cloakroom", "playroom", "pantry", "bedroom", "toilet", "other")
    room = declared_value(space, "GroupCellRoom", rooms)
    kind = declared_value(space, "PreschoolType", ("general", "small", "development_centre"))
    if room == "other":
        return NOT_APPLICABLE
    if room not in rooms:
        return UNMATCHED
    if room == "pantry":
        return dimension(floor_area(space), "м²", minimum=PANTRY_AREA)
    if kind not in ("general", "small", "development_centre"):
        return _unknown(f"{INPUTS}.PreschoolType (general | small | development_centre)")
    if room == "cloakroom" and kind != "development_centre":
        return dimension(floor_area(space), "м²", minimum=CLOAKROOM_AREA[kind == "small"])
    if room == "playroom" and kind == "general":
        return dimension(floor_area(space), "м²", minimum=ROOM_50)
    if room == "playroom" and kind == "development_centre":
        children, source = declared_count(space, "ChildCount", minimum=1)
        nursery = declared_bool(space, "NurseryGroup")
        if children is None or nursery is None:
            return _unknown(source if children is None else f"{INPUTS}.NurseryGroup")
        return dimension(floor_area(space), "м²", minimum=PER_CHILD[not nursery] * children)
    if room == "bedroom" and kind == "general" and declared_bool(space, "PreschoolAgeGroup"):
        return dimension(floor_area(space), "м²", minimum=ROOM_50)
    return undecided(
        f"площадь помещения {room} для типа {kind}", "the rest of the 4.4.2.6 text (quote cut off)"
    )


def _lift_door(lift: entity_instance) -> CheckResult:
    if getattr(lift, "PredefinedType", None) != "ELEVATOR":
        return NOT_APPLICABLE
    new = declared_bool(lift, "NewConstruction")
    if new is None:
        return _unknown(f"{INPUTS}.NewConstruction")
    if not new:
        return undecided("размер дверного проема лифта", "the design brief's lift door size")
    width = declared_length(lift, "LiftDoorOpeningWidth")
    result = dimension(width, "м", minimum=0.9)
    if result.status == CheckStatus.FAIL:  # "рекомендуется": a warning, never a failure
        return _fail("≥ 0,9 м (рекомендация)", result.actual or "", CheckStatus.WARNING)
    return result


def _daylight(space: entity_instance) -> CheckResult:
    daylight = declared_bool(space, "HasNaturalLight")
    if daylight is None:
        return _unknown(f"{INPUTS}.HasNaturalLight")
    # "как правило", with exceptions in 5.2.2: a missing window is a warning, not a failure
    return PASS if daylight else _fail("Естественное освещение (как правило)", "нет", CheckStatus.WARNING)


def _illuminance(space: entity_instance) -> CheckResult:
    lowest, low_source = declared_number(space, "MinWorkplaceIlluminanceLux")
    norm, norm_source = declared_number(space, "NormativeIlluminanceLux")
    if lowest is None or lowest < 0 or norm is None or norm <= 0:
        return _unknown(low_source if lowest is None or lowest < 0 else norm_source)
    return dimension((lowest, low_source), "лк", minimum=0.9 * norm)


def _cold_water(pipe: entity_instance) -> CheckResult:
    temperature, source = declared_number(pipe, "RoomAirTemperatureC")
    if temperature is None:
        return _unknown(source)
    if temperature > 2:  # noqa: PLR2004 - "выше 2 С"
        return PASS
    return condition(pipe, "FreezeProtection")


def _duct_crossing(element: entity_instance) -> CheckResult:
    result = condition(element, "RunsInsideOrCrossesDuct", expected=False)
    return _partial(
        result,
        "расстояние 100 мм от стенок воздуховодов и канализация в вентиляционных шахтах",
        "a specialist reading of the printed «не менее 100 мм» wording and shaft routing data",
    )


RULES: tuple[NormRule, ...] = (
    rule(
        SCHOOL_STANDARD,
        "5.4.3.15",
        "Входы в санузлы не напротив учебных помещений",
        ("school",),
        "IfcDoor",
        (f"{INPUTS}.ToiletEntrance", f"{INPUTS}.OppositeOrNearTeachingRoomEntrance"),
        _scoped(
            "ToiletEntrance",
            lambda d: condition(d, "OppositeOrNearTeachingRoomEntrance", expected=False),
        ),
    ),
    rule(
        SCHOOL_STANDARD,
        "5.4.3.16",
        "Унитазы для обучающихся в закрытых кабинах",
        ("school",),
        "IfcSpace",
        (
            f"{INPUTS}.PupilToilet",
            f"{INPUTS}.ToiletsInClosedCabins",
            f"{INPUTS}.SeparateAccessibleToiletsProvided",
        ),
        _scoped("PupilToilet", _toilet_cabins),
    ),
    rule(
        SCHOOL_STANDARD,
        "5.4.2.3",
        "Количество классов по числу учебных групп",
        ("school",),
        "IfcBuilding",
        (f"{INPUTS}.TeachingGroupCount", f"{INPUTS}.MainClassroomCount"),
        _classroom_count,
    ),
    rule(
        EVACUATION_STANDARD,
        "5.2.4",
        "Рассредоточенное расположение эвакуационных выходов",
        ALL_USES,
        "IfcBuilding",
        (f"{INPUTS}.HasTwoOrMoreEvacuationExits", f"{INPUTS}.EvacuationExitsDispersed"),
        _scoped("HasTwoOrMoreEvacuationExits", lambda b: condition(b, "EvacuationExitsDispersed")),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.2",
        "Высота надземного этажа",
        ("healthcare",),
        "IfcBuildingStorey",
        (
            f"{INPUTS}.AboveGroundStorey",
            f"{INPUTS}.StoreyHeight",
            f"{INPUTS}.NonstandardEquipmentHeight",
        ),
        _scoped("AboveGroundStorey", _storey_height),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.18",
        "Ширина лестничного марша не менее ширины выхода",
        PUBLIC_AND_MIXED,
        "IfcStairFlight",
        (f"{INPUTS}.ClearWidth", f"{INPUTS}.WidestStoreyExitWidth"),
        _flight_width,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.28",
        "Людей на 1 м ширины выхода на лестничную клетку",
        PUBLIC_AND_MIXED,
        "IfcDoor",
        (f"{INPUTS}.CorridorToStairExit", f"{INPUTS}.EvacueeCount", f"{INPUTS}.FireResistanceDegree"),
        _scoped("CorridorToStairExit", _exit_flow),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.31",
        "Вместимость помещений в тупиковый коридор",
        PUBLIC_AND_MIXED,
        "IfcSpace",
        (f"{INPUTS}.OpensToDeadEndCorridor", f"{INPUTS}.OccupantCapacity"),
        _scoped("OpensToDeadEndCorridor", _dead_end_capacity),
    ),
    table_id(
        rule(
            PUBLIC_STANDARD,
            "Таблица 15",
            "Площадь актового зала на учащегося",
            ("school",),
            "IfcSpace",
            (f"{INPUTS}.AssemblyHall", f"{INPUTS}.PupilCount", f"{INPUTS}.BoardingSchool"),
            _scoped("AssemblyHall", _assembly_hall),
        ),
        15,
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.2.4",
        "Радиус пешеходной доступности детского сада",
        ("preschool",),
        "IfcBuilding",
        (f"{INPUTS}.InResidentialDevelopment", f"{INPUTS}.PedestrianAccessRadius"),
        _scoped("InResidentialDevelopment", _catchment),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.4.2.6",
        "Площади помещений групповой ячейки",
        ("preschool",),
        "IfcSpace",
        (f"{INPUTS}.GroupCellRoom", f"{INPUTS}.PreschoolType"),
        _group_cell_area,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.4.2",
        "Ширина дверного проема лифта",
        PUBLIC_AND_MIXED,
        "IfcTransportElement",
        (f"{INPUTS}.NewConstruction", f"{INPUTS}.LiftDoorOpeningWidth"),
        _lift_door,
    ),
    rule(
        DAYLIGHT_STANDARD,
        "5.2.1",
        "Естественное освещение помещений с постоянным пребыванием",
        ALL_USES,
        "IfcSpace",
        (f"{INPUTS}.PermanentOccupancy", f"{INPUTS}.HasNaturalLight"),
        _scoped("PermanentOccupancy", _daylight),
    ),
    rule(
        LIGHTING_STANDARD,
        "4.1.2",
        "Минимальная освещенность рабочих мест",
        ALL_USES,
        "IfcSpace",
        (
            f"{INPUTS}.HasWorkplaces",
            f"{INPUTS}.MinWorkplaceIlluminanceLux",
            f"{INPUTS}.NormativeIlluminanceLux",
        ),
        _scoped("HasWorkplaces", _illuminance),
    ),
    rule(
        WATER_STANDARD,
        "4.1.8",
        "Защита холодного водопровода от замерзания",
        ALL_USES,
        "IfcPipeSegment",
        (f"{INPUTS}.YearRoundColdWater", f"{INPUTS}.RoomAirTemperatureC", f"{INPUTS}.FreezeProtection"),
        _scoped("YearRoundColdWater", _cold_water),
    ),
    rule(
        HVAC_STANDARD,
        "7.10.16",
        "Коммуникации внутри воздуховодов и пересечение с ними",
        ALL_USES,
        ("IfcPipeSegment", "IfcCableSegment"),
        (f"{INPUTS}.GasCombustibleSewageOrCableRun", f"{INPUTS}.RunsInsideOrCrossesDuct"),
        _scoped("GasCombustibleSewageOrCableRun", _duct_crossing),
    ),
)
