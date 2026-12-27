"""Wave 10: declared and measured limits for stairs, guards, roofs, rooms and services."""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_predefined_type, get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _greater

from .common import (
    ACCESS_STANDARD,
    HEALTHCARE_STANDARD,
    PRESCHOOL_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    NormRule,
    declared_value,
    dimension,
    floor_area,
    missing,
    note_input,
    rule,
)
from .geometry5 import ACCESS_TYPES
from .geometry6 import _condition, _scoped
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .residential import STANDARD as RESIDENTIAL_STANDARD
from .stairs import STAIR_PSET, STAIR_QTO

ALARM_STANDARD = ("СП РК 2.02-102-2022", "Астана 2024, официальное издание")
ROOF_STANDARD = ("СН РК 3.02-37-2013", "Астана 2024, официальное издание")
DRAIN_STANDARD = ("СП РК 3.02-137-2013", "Астана 2024, официальное издание")
WATER_STANDARD = ("СП РК 4.01-101-2012", "Астана 2025, официальное издание")
HVAC_STANDARD = ("СП РК 4.02-101-2012", "Астана 2024, официальное издание")
RESIDENTIAL = ("residential",)
PRESCHOOL = ("preschool",)
HEALTHCARE = ("healthcare",)
SLAB_SETS = ("Pset_SlabCommon", "Qto_SlabBaseQuantities")
Number = tuple[float | None, str]


def _len(
    element: entity_instance,
    key: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    sets: tuple[str, ...] = (),
) -> CheckResult:
    return dimension(declared_length(element, key, *sets), "м", minimum=minimum, maximum=maximum)


_SHARES = ("OpenableWindowPercent", "AreaBelow2_5mPercent", "AreaReductionPercent")  # signed slopes excluded


_POSITIVE = ("BasementArea",)  # a zero basement would need zero windows and pass


def _in_domain(key: str, value: float) -> bool:
    """Physical domain of a declared number by key name; a value outside it is an invalid input."""
    if key in _POSITIVE:
        return value > 0
    if key.endswith(("Area", "AreaOnStorey", "AreaHectares")):
        return value >= 0
    if key in _SHARES:
        return 0 <= value <= 100  # noqa: PLR2004
    if key == "BuildingStoreyCount":
        return float(value).is_integer() and value >= 1
    return True


def _read_number(element: entity_instance, key: str) -> Number:
    value = get_pset(element, INPUTS, key)  # noted by _number/_count/_nums after validation
    source = f"{INPUTS}.{key}"
    if type(value) not in (int, float) or not math.isfinite(value):
        return None, source
    if not _in_domain(key, value):
        return None, f"{source} (invalid value / недопустимое значение: {value:g})"
    return value, source


def _number(element: entity_instance, key: str) -> Number:
    """Unit-less declared value (percent, ratio, count); booleans and non-finite values are missing."""
    value, source = _read_number(element, key)
    if value is not None:
        note_input(key)
    return value, source


def _magnitude(element: entity_instance, key: str) -> Number:
    """Like `_number`, but a slope declared against the direction of travel still counts by size."""
    value, source = _number(element, key)
    return (abs(value) if value is not None else None, source)


def _read_count(element: entity_instance, key: str) -> Number:
    value, source = _read_number(element, key)
    return (value, source) if type(value) is int and value >= 0 else (None, source)


def _count(element: entity_instance, key: str) -> Number:
    value, source = _read_count(element, key)
    if value is not None:
        note_input(key)
    return value, source


def _tiered(
    measure: Number,
    easy: float,
    hard: float,
    hard_flag: bool | None,
    flag_name: str,
    *,
    unit: str = "м",
    upper: bool = False,
) -> CheckResult:
    """Limit `easy`, or the stricter `hard` when the declared flag says so.

    A value that meets `hard` passes whatever the flag says. A value that misses `easy` fails whatever
    the flag says. In between the flag decides, and an undeclared flag is insufficient data.
    """
    value, _ = measure
    if value is None:
        return measurement_missing(measure)
    key = "maximum" if upper else "minimum"

    def meets(limit: float) -> bool:
        return not _greater(value, limit) if upper else not _greater(limit, value)

    if meets(hard):
        return PASS
    if hard_flag is True:
        return dimension(measure, unit, **{key: hard})
    if hard_flag is False or not meets(easy):
        return dimension(measure, unit, **{key: easy})
    return missing("property:unknown", f"{INPUTS}.{flag_name}")


# stairs and ramps


def _flight_steps(flight: entity_instance) -> CheckResult:
    count = getattr(flight, "NumberOfRisers", getattr(flight, "NumberOfRiser", None))
    if type(count) is not int or count < 0:
        return measurement_missing((None, "IfcStairFlight.NumberOfRisers"))
    return dimension((count, "IfcStairFlight.NumberOfRisers"), "ступеней", minimum=3, maximum=12)


def _open_stair_flight(flight: entity_instance) -> CheckResult:
    external = declared_bool(flight, "IsExternalStair")
    tread = declared_length(flight, "TreadLength", STAIR_PSET, STAIR_QTO)
    riser = declared_length(flight, "RiserHeight", STAIR_PSET, STAIR_QTO)
    slope = dimension(_magnitude(flight, "TreadCrossfallPercent"), "%", maximum=2)
    return checks(
        _len(flight, "ClearWidth", minimum=1.35, sets=(STAIR_PSET, STAIR_QTO)),
        _tiered(tread, 0.3, 0.4, external, "IsExternalStair"),
        _tiered(riser, 0.15, 0.12, external, "IsExternalStair", upper=True),
        slope,
    )


def _residential_flight(flight: entity_instance) -> CheckResult:
    # "may be 0,9 м" permits a width, it does not require one: Table 6 owns the width of a flight
    return _len(flight, "Headroom", minimum=2)


def _straight_landing(landing: entity_instance) -> CheckResult:
    if get_predefined_type(landing) != "LANDING":
        return NOT_APPLICABLE
    # the landing "width" runs along the travel direction, so the lateral slab ClearWidth is no evidence
    return _scoped(
        "StraightFlightLanding", partial(_len, key="ClearDepth", minimum=1, sets=SLAB_SETS), landing
    )


def _preschool_ramp(ramp: entity_instance) -> CheckResult:
    return checks(_len(ramp, "ClearWidth", minimum=1), _len(ramp, "BarrierHeight", minimum=0.3))


def _roof_ramp(ramp: entity_instance) -> CheckResult:
    return dimension(_magnitude(ramp, "SlopePercent"), "%", maximum=10)


# guards, roofs, drainage


def _preschool_guard(guard: entity_instance) -> CheckResult:
    return checks(
        _len(guard, "GuardHeight", minimum=1.2),
        _len(guard, "VerticalGuardGap", maximum=0.1),
        _condition(guard, "HasHorizontalGuardDivisions", False),
        _condition(guard, "NoSharpTopElements"),
        _condition(guard, "StairHandrailsAt0_85mAnd0_5m"),  # adult and child handrails along every stair
    )


def _roof_guard(guard: entity_instance) -> CheckResult:
    height = declared_length(guard, "GuardHeight")
    tier = _tiered(height, 0.6, 0.9, declared_bool(guard, "FlatRoof"), "FlatRoof")
    building, source = declared_length(guard, "BuildingHeight")
    if building is None:  # a guard that meets the strictest limit passes for any building height
        return PASS if tier.status is CheckStatus.PASS else missing("measurement:unknown", source)
    return tier if not _greater(10, building) else NOT_APPLICABLE


def _green_roof(roof: entity_instance) -> CheckResult:
    return _len(roof, "SubstrateThickness", minimum=0.15)


def _roof_overflow(roof: entity_instance) -> CheckResult:
    overflow = declared_bool(roof, "HasEmergencyOverflow")
    present = (
        missing("property:unknown", f"{INPUTS}.HasEmergencyOverflow")
        if overflow is None
        else PASS
        if overflow
        else CheckResult(
            CheckStatus.FAIL,
            "property:condition",
            f"{INPUTS}.HasEmergencyOverflow = True",
            "False",
            "Аварийный слив на самом низком участке не предусмотрен.",
            {"property_source": f"{INPUTS}.HasEmergencyOverflow", "measured": False},
        )
    )
    return checks(present, _len(roof, "OverflowThreshold", maximum=0.15))


def _roof_drain(drain: entity_instance) -> CheckResult:
    return checks(
        _len(drain, "AxisDistanceToParapet", minimum=0.6),
        _len(drain, "DepressionDepth", minimum=0.015, maximum=0.02),
        _len(drain, "DepressionRadius", minimum=0.5),
    )


def _ladder_spacing(building: entity_instance) -> CheckResult:
    return _len(building, "MaxFireLadderSpacing", maximum=150)


# rooms and equipment


def _ward_beds(space: entity_instance) -> CheckResult:
    return dimension(_count(space, "BedCount"), "коек", maximum=4)


def _dental_room(space: entity_instance) -> CheckResult:
    chairs, source = _count(space, "DentalChairCount")
    if chairs is None or chairs < 1:
        return missing("property:unknown", source)
    base = 14 + 7 * (chairs - 1)
    area = floor_area(space)
    result = dimension(area, "м²", minimum=base)
    universal, universal_source = _read_count(space, "UniversalUnitAdditionalChairs")
    if result.status is CheckStatus.FAIL:
        return result
    if chairs == 1 or dimension(area, "м²", minimum=base + 3 * (chairs - 1)).status is CheckStatus.PASS:
        return result  # the universal count cannot change the outcome
    if universal is None or universal > chairs - 1:
        return missing("property:unknown", universal_source)
    note_input("UniversalUnitAdditionalChairs")  # only here does it decide, and only within its bound
    return dimension(area, "м²", minimum=base + 3 * universal)  # 10 m² instead of 7 m² per such chair


def _ward_nightlight(light: entity_instance) -> CheckResult:
    height = declared_length(light, "MountingHeight")
    return _tiered(
        height, 0.3, 2.2, declared_bool(light, "ChildrenOrPsychiatricWard"), "ChildrenOrPsychiatricWard"
    )


def _equipment_approach(space: entity_instance) -> CheckResult:
    width = declared_length(space, "ApproachClearWidth")
    return _tiered(
        width, 0.9, 1.2, declared_bool(space, "RequiresWheelchairTurn90"), "RequiresWheelchairTurn90"
    )


def _alarm_unit_height(unit: entity_instance) -> CheckResult:
    height = declared_length(unit, "MountingHeight")
    # service-access zones need 2.2 m, a dedicated room 1.5 m
    return _tiered(height, 1.5, 2.2, declared_bool(unit, "InServiceAccessZone"), "InServiceAccessZone")


def _alarm_unit_spacing(unit: entity_instance) -> CheckResult:
    arrangement = declared_value(unit, "AdjacentArrangement", ("vertical", "horizontal"))
    spacing = declared_length(unit, "AdjacentUnitSpacing")
    hard = None if arrangement not in ("vertical", "horizontal") else arrangement == "horizontal"
    return _tiered(spacing, 0.05, 0.2, hard, "AdjacentArrangement")


def _pipe_slope(pipe: entity_instance) -> CheckResult:
    return dimension(_magnitude(pipe, "PipeSlope"), "", minimum=0.002)


def _duct_rise(duct: entity_instance) -> CheckResult:
    return dimension(_number(duct, "DuctRise"), "", minimum=0.005)


def _flagged(
    flag: str, check: Callable[[entity_instance], CheckResult]
) -> Callable[[entity_instance], CheckResult]:
    return partial(_scoped, flag, check)


RULES: tuple[NormRule, ...] = (
    rule(
        ACCESS_STANDARD,
        "4.3.2.28",
        "Марши, проступи и подступенки открытых лестниц на доступных путях",
        ACCESS_TYPES,
        "IfcStairFlight",
        (
            "AccessibleOpenStair",
            "IsExternalStair",
            "ClearWidth",
            "TreadLength",
            "RiserHeight",
            "TreadCrossfallPercent",
        ),
        _flagged("AccessibleOpenStair", _open_stair_flight),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.31",  # steps are counted as risers
        "Число ступеней в марше открытой лестницы",
        ACCESS_TYPES,
        "IfcStairFlight",
        ("AccessibleOpenStair", "IfcStairFlight.NumberOfRisers"),
        _flagged("AccessibleOpenStair", _flight_steps),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.42",
        "Подходы к оборудованию и мебели",
        ACCESS_TYPES,
        "IfcSpace",
        ("AccessibleEquipmentApproach", "ApproachClearWidth", "RequiresWheelchairTurn90"),
        _flagged("AccessibleEquipmentApproach", _equipment_approach),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.4.3.16",
        "Ширина марша и высота прохода по маршу жилого здания",
        RESIDENTIAL,
        "IfcStairFlight",
        ("CommonStairFlight", "Headroom"),
        _flagged("CommonStairFlight", _residential_flight),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.19",
        "Ширина промежуточной площадки прямого марша",
        PUBLIC_TYPES,
        "IfcSlab",
        ("StraightFlightLanding", "ClearDepth"),
        _straight_landing,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.27",
        "Расстояние между наружными пожарными лестницами",
        PUBLIC_TYPES,
        "IfcBuilding",
        ("ExternalFireLadders", "MaxFireLadderSpacing"),
        _flagged("ExternalFireLadders", _ladder_spacing),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.4.4.4",
        "Высота ограждений и просвет решётки в здании ОДВО",
        PRESCHOOL,
        "IfcRailing",
        (
            "PreschoolGuard",
            "GuardHeight",
            "VerticalGuardGap",
            "HasHorizontalGuardDivisions",
            "NoSharpTopElements",
            "StairHandrailsAt0_85mAnd0_5m",
        ),
        _flagged("PreschoolGuard", _preschool_guard),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.8.2",
        "Ширина и борт пандуса входа ОДВО",
        PRESCHOOL,
        "IfcRamp",
        ("PreschoolEntranceRamp", "ClearWidth", "BarrierHeight"),
        _flagged("PreschoolEntranceRamp", _preschool_ramp),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.2.9",
        "Ограждения на крышах лечебных зданий высотой 10 м и более",
        HEALTHCARE,
        "IfcRailing",
        ("RoofGuard", "GuardHeight", "BuildingHeight", "FlatRoof"),
        _flagged("RoofGuard", _roof_guard),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.10",
        "Число коек в палате",
        HEALTHCARE,
        "IfcSpace",
        ("WardRoom", "BedCount"),
        _flagged("WardRoom", _ward_beds),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.6.12.15",
        "Площадь стоматологического кабинета по числу кресел",
        HEALTHCARE,
        "IfcSpace",
        ("DentalTreatmentRoom", "DentalChairCount", "UniversalUnitAdditionalChairs", "NetFloorArea"),
        _flagged("DentalTreatmentRoom", _dental_room),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.5.6.8",
        "Высота ночного светильника в палате",
        HEALTHCARE,
        "IfcLightFixture",
        ("WardNightLight", "MountingHeight", "ChildrenOrPsychiatricWard"),
        _flagged("WardNightLight", _ward_nightlight),
    ),
    rule(
        ROOF_STANDARD,
        "6.7.6",
        "Уклон пандуса эксплуатируемой кровли",
        ACCESS_TYPES,
        "IfcRamp",
        ("OccupiedRoofRamp", "SlopePercent"),
        _flagged("OccupiedRoofRamp", _roof_ramp),
    ),
    rule(
        ROOF_STANDARD,
        "6.7.7",
        "Толщина растительного слоя озеленённой кровли",
        ACCESS_TYPES,
        "IfcRoof",
        ("GreenRoof", "SubstrateThickness"),
        _flagged("GreenRoof", _green_roof),
    ),
    rule(
        ROOF_STANDARD,
        "7.2",
        "Аварийный слив и порог на кровле с внутренним водостоком",
        ACCESS_TYPES,
        "IfcRoof",
        ("InternalDrainageRoof", "HasEmergencyOverflow", "OverflowThreshold"),
        _flagged("InternalDrainageRoof", _roof_overflow),
    ),
    rule(
        DRAIN_STANDARD,
        "9.4",
        "Расстояния и понижение у воронки внутреннего водостока",
        ACCESS_TYPES,
        "IfcWasteTerminal",
        ("InternalRoofDrain", "AxisDistanceToParapet", "DepressionDepth", "DepressionRadius"),
        _flagged("InternalRoofDrain", _roof_drain),
    ),
    rule(
        WATER_STANDARD,
        "4.1.6",
        "Уклон трубопроводов",
        ACCESS_TYPES,
        "IfcPipeSegment",
        ("PipeRunRequiresSlope", "PipeSlope"),
        _flagged("PipeRunRequiresSlope", _pipe_slope),
    ),
    rule(
        HVAC_STANDARD,
        "7.10.17",
        "Подъём воздуховодов отсосов смеси с лёгкими горючими газами",
        ACCESS_TYPES,
        "IfcDuctSegment",
        ("LightGasExhaustDuct", "DuctRise"),
        _flagged("LightGasExhaustDuct", _duct_rise),
    ),
    rule(
        ALARM_STANDARD,
        "4.42",
        "Высота установки блоков пожарной автоматики",
        ACCESS_TYPES,
        "IfcController",
        ("FireAutomationUnit", "MountingHeight", "InServiceAccessZone"),
        _flagged("FireAutomationUnit", _alarm_unit_height),
    ),
    rule(
        ALARM_STANDARD,
        "4.43",
        "Расстояние от прибора пожарной автоматики до горючего перекрытия",
        ACCESS_TYPES,
        "IfcController",
        ("BelowCombustibleCeiling", "ClearanceToCeiling"),
        _flagged("BelowCombustibleCeiling", partial(_len, key="ClearanceToCeiling", minimum=1)),
    ),
    rule(
        ALARM_STANDARD,
        "4.44",
        "Расстояние между смежными приборами пожарной автоматики",
        ACCESS_TYPES,
        "IfcController",
        ("HasAdjacentFireAutomationUnit", "AdjacentArrangement", "AdjacentUnitSpacing"),
        _flagged("HasAdjacentFireAutomationUnit", _alarm_unit_spacing),
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES
