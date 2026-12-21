"""Ninth wave: declared counts, classes and limits (Axiom_KzNorm.* properties).

Every input is read from the IFC as declared by the designer. An undeclared
(or wrong-typed) property gives insufficient_data, never a pass.
"""

from __future__ import annotations

from collections.abc import Callable
from math import isfinite

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS

from .common import PUBLIC_TYPES, NormRule, rule
from .measure import INPUTS
from .properties import _missing_properties

SCHOOL_STANDARD = ("СН РК 3.02-11-2011", "Астана 2024, официальное издание")
HEALTHCARE_STANDARD = ("СП РК 3.02-113-2014", "Астана 2026, официальное издание")
RESIDENTIAL_STANDARD = ("СП РК 3.02-101-2012", "Астана 2026, официальное издание")
PUBLIC_STANDARD = ("СП РК 3.02-107-2014", "Астана 2026, официальное издание")
ADMIN_STANDARD = ("СП РК 3.02-108-2013", "Астана 2024, официальное издание")
PRESCHOOL_STANDARD = ("СП РК 3.02-110-2012", "Астана 2025, официальное издание")
ALARM_STANDARD = ("СП РК 2.02-102-2022", "Астана 2024, официальное издание")
ACCESS_STANDARD = ("СП РК 3.06-101-2012", "Нұр-Сұлтан 2019, официальное издание")
ALL_TYPES = (*PUBLIC_TYPES, "residential", "multifunctional")
PUBLIC_AND_MULTI = (*PUBLIC_TYPES, "multifunctional")


class _Undeclared(Exception):
    def __init__(self, names: list[str]) -> None:
        super().__init__(names)
        self.names = names


def _read(element: entity_instance, keys: tuple[str, ...], *, flags: bool) -> list:
    values = [get_pset(element, INPUTS, key) for key in keys]
    ok = (lambda v: type(v) is bool) if flags else (lambda v: type(v) in {int, float} and isfinite(v))
    if absent := [f"{INPUTS}.{key}" for key, value in zip(keys, values, strict=True) if not ok(value)]:
        raise _Undeclared(absent)
    return values


def _nums(element: entity_instance, *keys: str) -> list[float]:
    return _read(element, keys, flags=False)


def _flags(element: entity_instance, *keys: str) -> list[bool]:
    return _read(element, keys, flags=True)


def _coded(element: entity_instance, key: str, low: int, high: int) -> float:
    """A coded class (degree I-V as 1-5, class С0-С3 as 0-3); out of range counts as undeclared."""
    (value,) = _nums(element, key)
    if value != int(value) or not low <= value <= high:
        raise _Undeclared([f"{INPUTS}.{key}"])
    return value


def _verdict(ok: bool, expected: str, **declared: float) -> CheckResult:  # noqa: FBT001
    if ok:
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "property:requirement",
        expected=expected,
        actual=", ".join(f"{key} = {value:g}" for key, value in declared.items()),
        message="Указанные в модели значения не соответствуют требованиям пункта.",
        evidence={"declared_properties": declared},
    )


def _declared_rule(  # noqa: PLR0917 - positional table of register columns
    standard: tuple[str, str],
    clause: str,
    name: str,
    uses: tuple[str, ...],
    ifc_class: str,
    scope: str,
    inputs: tuple[str, ...],
    decide: Callable[[entity_instance], CheckResult],
) -> NormRule:
    def check(element: entity_instance) -> CheckResult:
        try:
            (applies,) = _flags(element, scope)
            return decide(element) if applies else NOT_APPLICABLE
        except _Undeclared as exc:
            return _missing_properties(exc.names)

    return rule(
        standard, clause, name, uses, ifc_class, tuple(f"{INPUTS}.{key}" for key in (scope, *inputs)), check
    )


def _teacher_cloakroom(element: entity_instance) -> CheckResult:
    places, classes = _nums(element, "TeacherCloakroomPlaces", "ClassCount")
    return _verdict(places >= 2 * classes, "мест ≥ 2 × число классов", places=places, classes=classes)


def _hospital_exits(element: entity_instance) -> CheckResult:
    (exits,) = _nums(element, "StoreyExitCount")
    if exits >= 2:  # noqa: PLR2004
        return PASS
    if exits < 1:
        return _verdict(False, "≥ 2 выходов с этажа", exits=exits)
    height, area, people = _nums(element, "BuildingHeightM", "StoreyPartAreaM2", "SimultaneousOccupants")
    type2, class_ok = _flags(element, "StairDoorsType2", "SingleExitFunctionalClassAllowed")
    ok = height <= 15 and area <= 300 and people <= 20 and type2 and class_ok  # noqa: PLR2004
    return _verdict(
        ok,
        "≥ 2 выходов; один выход при высоте ≤ 15 м, площади ≤ 300 м², ≤ 20 чел., дверях 2-го типа "
        "и классе Ф1.2, Ф3 (поликлиники) или Ф4.3",
        exits=exits,
        height_m=height,
        area_m2=area,
        occupants=people,
        stair_doors_type2=type2,
        functional_class_allowed=class_ok,
    )


def _therapy_pool(element: entity_instance) -> CheckResult:
    patients, height = _nums(element, "SimultaneousPatientCount", "HallHeightM")
    return _verdict(
        patients < 10 or height <= 4.2,
        "высота ≤ 4,2 м при ≥ 10 пациентах",
        patients=patients,
        height_m=height,
    )  # noqa: PLR2004


def _stairwell_type(element: entity_instance) -> CheckResult:
    (storeys,) = _nums(element, "BuildingStoreyCount")
    if storeys < 10:  # noqa: PLR2004
        return NOT_APPLICABLE
    kind = _coded(element, "StairwellTypeNumber", 1, 3)
    if kind == 1:
        return PASS
    expected = "тип Н1; Н2/Н3 с подпором до 50 % лестничных клеток в коридорных домах"
    (corridor,) = _flags(element, "CorridorTypeApartmentBuilding")
    if not corridor:
        return _verdict(False, expected, stairwell_type=kind, corridor_type=corridor)
    (pressurised,) = _flags(element, "StairwellHasAirPressurisation")
    (share,) = _nums(element, "Type2Or3StairwellSharePercent")
    return _verdict(
        pressurised and share <= 50,  # noqa: PLR2004
        expected,
        stairwell_type=kind,
        share_percent=share,
        corridor_type=corridor,
        pressurised=pressurised,
    )


def _basement_windows(element: entity_instance) -> CheckResult:
    count, width, height, opening, floor, well = _nums(
        element,
        "BasementWindowCount",
        "SmallestWindowWidthM",
        "SmallestWindowHeightM",
        "WindowOpeningAreaM2",
        "CompartmentFloorAreaM2",
        "WindowWellDistanceFromWallM",
    )
    ok = count >= 2 and width >= 0.75 and height >= 1.2 and opening >= 0.002 * floor and well >= 0.7  # noqa: PLR2004
    return _verdict(
        ok,
        "≥ 2 окон ≥ 0,75 × 1,2 м, световой проем ≥ 0,2 % площади пола, приямок ≥ 0,7 м от стены",
        windows=count,
        width_m=width,
        height_m=height,
        opening_m2=opening,
        floor_m2=floor,
        well_distance_m=well,
    )


def _residential_lifts(element: entity_instance) -> CheckResult:
    (kind,) = _nums(element, "ResidentialBuildingClass")
    if kind < 3:  # noqa: PLR2004
        return NOT_APPLICABLE  # classes I and II follow the design brief
    (storeys,) = _nums(element, "StoreyCount")
    if storeys <= 5:  # noqa: PLR2004
        return NOT_APPLICABLE  # up to 5 storeys the design brief decides
    height, lifts = _nums(element, "TopFloorLevelAboveGradeM", "LiftCount")
    # shortcut: Annex Б lift-count table not applied, only "lifts are provided"
    return _verdict(
        height < 14 or lifts >= 1, "лифты при высоте верхнего этажа ≥ 14 м", height_m=height, lifts=lifts
    )  # noqa: PLR2004


def _dead_end(element: entity_instance) -> CheckResult:
    degree = _coded(element, "FireResistanceDegree", 1, 5)
    (storeys,) = _nums(element, "StoreyCount")
    if not 1 <= degree <= 3 or storeys > 4:  # noqa: PLR2004
        return NOT_APPLICABLE  # outside the stated case
    people, route = _nums(element, "ServedOccupants", "RouteToFarStairM")
    return _verdict(people <= 125 and route <= 100, "≤ 125 чел. и ≤ 100 м", occupants=people, route_m=route)  # noqa: PLR2004


def _hall_exit_width(element: entity_instance) -> CheckResult:
    people, width = _nums(element, "HallOccupants", "ExitWidthM")
    # shortcut: Table 10 capacity is not applied, only the 1,2 м minimum
    return _verdict(
        people <= 50 or width >= 1.2, "ширина ≥ 1,2 м при > 50 чел.", occupants=people, width_m=width
    )  # noqa: PLR2004


def _exit_width(element: entity_instance) -> CheckResult:
    (width,) = _nums(element, "ExitWidthM")
    # shortcut: Table 2 capacity is not applied, only the 0,8 м minimum
    return _verdict(width >= 0.8, "ширина ≥ 0,8 м", width_m=width)  # noqa: PLR2004


def _two_exits(element: entity_instance) -> CheckResult:
    (exits,) = _nums(element, "DispersedExitCount")
    return _verdict(exits >= 2, "≥ 2 рассредоточенных выходов", exits=exits)  # noqa: PLR2004


def _preschool_resistance(element: entity_instance) -> CheckResult:
    (storeys,) = _nums(element, "StoreyCount")
    if storeys > 3:  # noqa: PLR2004
        return NOT_APPLICABLE
    degree = _coded(element, "FireResistanceDegree", 1, 5)
    if storeys <= 2:  # noqa: PLR2004
        return _verdict(degree <= 3, "степень огнестойкости не ниже III", storeys=storeys, degree=degree)  # noqa: PLR2004
    if degree > 2:  # noqa: PLR2004
        return _verdict(False, "не ниже II степени и класс С1", storeys=storeys, degree=degree)
    hazard = _coded(element, "StructuralFireHazardClassNumber", 0, 3)
    # С0 is stricter than С1, so "принимается С1" is read as class С1 or better
    return _verdict(
        hazard <= 1,
        "не ниже II степени и класс С1",  # noqa: PLR2004
        storeys=storeys,
        degree=degree,
        hazard_class=hazard,
    )


def _preschool_water(element: entity_instance) -> CheckResult:
    degree = _coded(element, "FireResistanceDegree", 1, 5)
    if degree != 3:  # noqa: PLR2004
        return NOT_APPLICABLE
    jets, flow = _nums(element, "InternalFireJetCount", "InternalFireJetFlowLps")
    return _verdict(jets >= 2 and flow >= 2.5, "2 струи по ≥ 2,5 л/с", jets=jets, flow_lps=flow)  # noqa: PLR2004


def _day_beds(element: entity_instance) -> CheckResult:
    (area,) = _nums(element, "AreaPerChildM2")
    (bunks,) = _flags(element, "HasBunkBeds")
    expected = "≥ 2 м² на ребенка, ограждение двухъярусных кроватей ≥ 0,3 м"
    if area < 2:  # noqa: PLR2004
        return _verdict(False, expected, area_per_child_m2=area)
    if not bunks:
        return PASS
    (guard,) = _nums(element, "BunkBedGuardHeightM")
    return _verdict(guard >= 0.3, expected, area_per_child_m2=area, guard_m=guard)  # noqa: PLR2004


def _nursery_yard(element: entity_instance) -> CheckResult:
    area, places = _nums(element, "YardAreaM2", "PlaceCount")
    return _verdict(area >= 7.5 * places, "≥ 7,5 м² на 1 место", area_m2=area, places=places)  # noqa: PLR2004


def _handrail_load(element: entity_instance) -> CheckResult:
    horizontal, vertical = _nums(element, "HorizontalDesignLoadKN", "VerticalDesignLoadKN")
    return _verdict(
        min(horizontal, vertical) >= 1.3,
        "≥ 1,3 кН по горизонтали и вертикали",
        horizontal_kn=horizontal,
        vertical_kn=vertical,
    )  # noqa: PLR2004


def _detectors(element: entity_instance) -> CheckResult:
    (count,) = _nums(element, "FireDetectorCount")
    if count >= 2:  # noqa: PLR2004
        return PASS
    if count < 1:
        return _verdict(False, "≥ 2 извещателей (один — при условиях п. 4.46)", detectors=count)
    (single_ok,) = _flags(element, "SingleDetectorConditionsMet")  # all conditions of clause 4.46
    return _verdict(
        count == 1 and single_ok,
        "≥ 2 извещателей (один — при условиях п. 4.46)",
        detectors=count,
        conditions_4_46=single_ok,
    )


RULES = (
    _declared_rule(
        SCHOOL_STANDARD,
        "5.4.2.7",
        "Гардеробные для преподавателей: два места на класс",
        ("school",),
        "IfcSpace",
        "TeacherCloakroom",
        ("TeacherCloakroomPlaces", "ClassCount"),
        _teacher_cloakroom,
    ),
    _declared_rule(
        HEALTHCARE_STANDARD,
        "4.2.10",
        "Число эвакуационных выходов с этажа ЛПУ",
        ("healthcare",),
        "IfcBuildingStorey",
        "StoreyInHealthcareBuilding",
        (
            "StoreyExitCount",
            "BuildingHeightM",
            "StoreyPartAreaM2",
            "SimultaneousOccupants",
            "StairDoorsType2",
            "SingleExitFunctionalClassAllowed",
        ),
        _hospital_exits,
    ),
    _declared_rule(
        HEALTHCARE_STANDARD,
        "4.3.2.5",
        "Высота залов лечебно-плавательных бассейнов",
        ("healthcare",),
        "IfcSpace",
        "TherapyPoolHall",
        ("SimultaneousPatientCount", "HallHeightM"),
        _therapy_pool,
    ),
    _declared_rule(
        RESIDENTIAL_STANDARD,
        "4.2.14",
        "Окна в отсеках подвала и цоколя",
        ("residential",),
        "IfcSpace",
        "BasementOrPlinthCompartment",
        (
            "BasementWindowCount",
            "SmallestWindowWidthM",
            "SmallestWindowHeightM",
            "WindowOpeningAreaM2",
            "CompartmentFloorAreaM2",
            "WindowWellDistanceFromWallM",
        ),
        _basement_windows,
    ),
    _declared_rule(
        RESIDENTIAL_STANDARD,
        "4.2.27",
        "Тип незадымляемых лестничных клеток в зданиях от 10 этажей",
        ("residential",),
        "IfcSpace",
        "Stairwell",
        (
            "BuildingStoreyCount",
            "StairwellTypeNumber",
            "CorridorTypeApartmentBuilding",
            "StairwellHasAirPressurisation",
            "Type2Or3StairwellSharePercent",
        ),
        _stairwell_type,
    ),
    _declared_rule(
        RESIDENTIAL_STANDARD,
        "4.4.3.17",
        "Лифты в жилых зданиях III и IV классов от 14 м",
        ("residential",),
        "IfcBuilding",
        "ResidentialBuilding",
        ("ResidentialBuildingClass", "StoreyCount", "TopFloorLevelAboveGradeM", "LiftCount"),
        _residential_lifts,
    ),
    _declared_rule(
        PUBLIC_STANDARD,
        "4.2.1.55",
        "Не менее двух выходов со сцены и служебных зон",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        "StageOrServiceArea",
        ("DispersedExitCount",),
        _two_exits,
    ),
    _declared_rule(
        PUBLIC_STANDARD,
        "4.2.2.1",
        "Не менее двух выходов из групповой ячейки, террасы, эксплуатируемой кровли",
        ("preschool",),
        "IfcSpace",
        "GroupCellTerraceOrAccessibleRoof",
        ("DispersedExitCount",),
        _two_exits,
    ),
    _declared_rule(
        PUBLIC_STANDARD,
        "4.2.2.32",
        "Вместимость помещений тупикового коридора школ",
        ("school",),
        "IfcSpace",
        "DeadEndCorridorOrHall",
        ("FireResistanceDegree", "StoreyCount", "ServedOccupants", "RouteToFarStairM"),
        _dead_end,
    ),
    _declared_rule(
        PUBLIC_STANDARD,
        "4.2.2.34",
        "Минимальная ширина выхода из залов без мест для зрителей",
        PUBLIC_AND_MULTI,
        "IfcDoor",
        "HallExitDoor",
        ("HallOccupants", "ExitWidthM"),
        _hall_exit_width,
    ),
    _declared_rule(
        ADMIN_STANDARD,
        "4.2.7",
        "Минимальная ширина эвакуационного выхода",
        ("administrative",),
        "IfcDoor",
        "EvacuationExitDoor",
        ("ExitWidthM",),
        _exit_width,
    ),
    _declared_rule(
        PRESCHOOL_STANDARD,
        "4.2.2",
        "Площадь групповой площадки для ясельных групп",
        ("preschool",),
        "IfcSpace",
        "NurseryGroupPlayYard",
        ("YardAreaM2", "PlaceCount"),
        _nursery_yard,
    ),
    _declared_rule(
        PRESCHOOL_STANDARD,
        "4.3.2",
        "Внутренний противопожарный водопровод ОДВО III степени",
        ("preschool",),
        "IfcBuilding",
        "PreschoolBuilding",
        ("FireResistanceDegree", "InternalFireJetCount", "InternalFireJetFlowLps"),
        _preschool_water,
    ),
    _declared_rule(
        PRESCHOOL_STANDARD,
        "4.3.9",
        "Степень огнестойкости и класс С1 по этажности ОДВО",
        ("preschool",),
        "IfcBuilding",
        "PreschoolBuilding",
        ("StoreyCount", "FireResistanceDegree", "StructuralFireHazardClassNumber"),
        _preschool_resistance,
    ),
    _declared_rule(
        PRESCHOOL_STANDARD,
        "4.4.2.9",
        "Площадь и ограждение двухъярусных кроватей в дошкольных группах",
        ("preschool",),
        "IfcSpace",
        "UsesBunkOrFoldingBeds",
        ("AreaPerChildM2", "HasBunkBeds", "BunkBedGuardHeightM"),
        _day_beds,
    ),
    _declared_rule(
        ALARM_STANDARD,
        "4.45",
        "Не менее двух пожарных извещателей в помещении",
        ALL_TYPES,
        "IfcSpace",
        "ProtectedByFireAlarm",
        ("FireDetectorCount", "SingleDetectorConditionsMet"),
        _detectors,
    ),
    _declared_rule(
        ACCESS_STANDARD,
        "4.3.2.37",
        "Расчетная нагрузка на поручни и перила",
        ALL_TYPES,
        "IfcRailing",
        "HandrailOrGuard",
        ("HorizontalDesignLoadKN", "VerticalDesignLoadKN"),
        _handrail_load,
    ),
)
