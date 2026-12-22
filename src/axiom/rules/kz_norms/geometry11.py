"""Wave 11: declared limits for passages, stairwells, rooms and ramps (Axiom_KzNorm.* inputs)."""

from __future__ import annotations

from functools import partial

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_predefined_type, get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS, _greater

from .common import (
    ACCESS_STANDARD,
    HEALTHCARE_STANDARD,
    PRESCHOOL_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    NormRule,
    dimension,
    floor_area,
    missing,
    rule,
)
from .geometry6 import _condition
from .geometry10 import _flagged, _len, _magnitude, _number, _tiered
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .residential import STANDARD as RESIDENTIAL_STANDARD
from .stairs import STAIR_PSET, STAIR_QTO

ADMIN_STANDARD = ("СП РК 3.02-108-2013", "Астана 2024, официальное издание")
EVAC_STANDARD = ("СН РК 2.02-01-2023", "Астана 2023, официальное издание")
EVAC_TYPES = (*PUBLIC_TYPES, "residential", "multifunctional")
PUBLIC_AND_MULTI = (*PUBLIC_TYPES, "multifunctional")
INDOOR_RAMP_SLOPE = 1 / 6
MOBILITY_WIDTH = {"disabled": 3.0, "limited": 3.3, "wheelchair": 3.4}  # СП РК 3.06-101 4.3.5.7
AIR_ZONE = "StairH1AirZone"


def _guarded(key: str, *, expected: bool = True) -> partial[CheckResult]:
    return partial(_condition, key=key, expected=expected)


# rooms and passages


def _clinical_room_depth(space: entity_instance) -> CheckResult:
    depth = declared_length(space, "RoomDepth")
    width = declared_length(space, "RoomWidth")
    one_sided = declared_bool(space, "OneSidedDaylight")
    if depth[0] is None or depth[0] <= 0:
        return measurement_missing(depth)
    if width[0] is None:
        return measurement_missing(width)
    if one_sided is None and _greater(depth[0], 6):
        upper = missing("property:unknown", f"{INPUTS}.OneSidedDaylight")
    else:
        upper = dimension(depth, "м", maximum=6) if one_sided else PASS
    ratio = dimension((width[0] / depth[0], f"{width[1]} / {depth[1]}"), "", minimum=0.5)
    return checks(upper, ratio)


def _preschool_beds(space: entity_instance) -> CheckResult:
    return checks(_len(space, "BedRowSpacing", minimum=0.5), _len(space, "HeadboardSpacing", minimum=0.2))


def _through_passage(space: entity_instance) -> CheckResult:
    return checks(
        _len(space, "ClearWidth", minimum=3.5),
        _len(space, "ClearHeight", minimum=4.25),
        _len(space, "SpacingAlongInnerContour", maximum=300),
    )


def _technical_compartment(space: entity_instance) -> CheckResult:
    declared = _number(space, "CompartmentArea")
    return dimension(declared if declared[0] is not None else floor_area(space), "м²", maximum=500)


def _l1_window(window: entity_instance) -> CheckResult:
    return dimension(_number(window, "OpenableSashArea"), "м²", minimum=1.2)


def _l2_stairwell(space: entity_instance) -> CheckResult:
    roof_light = checks(
        dimension(_number(space, "RoofLightArea"), "м²", minimum=4),
        _len(space, "FlightGap", minimum=0.7),
    )
    shaft = dimension(_number(space, "ShaftArea"), "м²", minimum=2)
    if roof_light is PASS or shaft is PASS:
        return PASS
    # either solution satisfies the clause: a gap in one hides a miss in the other, two misses fail
    return next((r for r in (roof_light, shaft) if r.status is CheckStatus.INSUFFICIENT_DATA), roof_light)


def _area_reduction(space: entity_instance) -> CheckResult:
    inside = declared_bool(space, "BuiltIntoResidential")
    # 5 % in general, 15 % for a room built into a residential building
    return _tiered(
        _number(space, "AreaReductionPercent"),
        15,
        5,
        None if inside is None else not inside,
        "BuiltIntoResidential",
        unit="%",
        upper=True,
    )


def _disabled_room(space: entity_instance) -> CheckResult:
    width = declared_length(space, "RoomWidth")
    depth = declared_length(space, "RoomDepth")
    group = get_pset(space, INPUTS, "MobilityGroup")
    summer = declared_bool(space, "HasSummerRoom")
    if width[0] is None:
        return measurement_missing(width)
    if depth[0] is None:
        return measurement_missing(depth)
    if group in MOBILITY_WIDTH:
        narrow = dimension(width, "м", minimum=MOBILITY_WIDTH[group])
    elif _greater(3.4, width[0]):  # the group decides between 3.0, 3.3 and 3.4 m
        narrow = (
            dimension(width, "м", minimum=3.0)
            if _greater(3.0, width[0])
            else missing("property:unknown", f"{INPUTS}.MobilityGroup")
        )
    else:
        narrow = PASS
    cap = 2 * width[0]
    if summer:
        cap = min(cap, 4.5)
    deep = dimension(depth, "м", maximum=cap)
    if summer is None and deep is PASS and _greater(depth[0], 4.5):
        deep = missing("property:unknown", f"{INPUTS}.HasSummerRoom")
    return checks(narrow, deep)


# routes, stairs, ramps


def _impaired_route(element: entity_instance) -> CheckResult:
    minimum = 0.9 if element.is_a("IfcDoor") else 1.2
    return _len(element, "ClearWidth", minimum=minimum, sets=(STAIR_PSET, STAIR_QTO))


def _not_spiral(stair: entity_instance) -> CheckResult:
    kind = get_predefined_type(stair)
    source = "IfcStair.PredefinedType"
    if kind == "SPIRAL_STAIR":
        return CheckResult(
            CheckStatus.FAIL,
            "property:condition",
            f"{source} != SPIRAL_STAIR",
            kind,
            "Винтовая лестница на эвакуационном пути.",
            {"property_source": source},
        )
    if kind in (None, "NOTDEFINED", "USERDEFINED"):
        return missing("property:unknown", source)
    return PASS


def _indoor_ramp(ramp: entity_instance) -> CheckResult:
    return dimension(_magnitude(ramp, "SlopeRatio"), "", maximum=INDOOR_RAMP_SLOPE)


RULES: tuple[NormRule, ...] = (
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.9",
        "Глубина палат и лечебно-диагностических помещений",
        ("healthcare",),
        "IfcSpace",
        ("DaylitClinicalRoom", "RoomDepth", "RoomWidth", "OneSidedDaylight"),
        _flagged("DaylitClinicalRoom", _clinical_room_depth),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.4.2.8",
        "Расстояния между рядами кроватей и изголовьями в спальне ОДВО",
        ("preschool",),
        "IfcSpace",
        ("PreschoolBedroomBeds", "BedRowSpacing", "HeadboardSpacing"),
        _flagged("PreschoolBedroomBeds", _preschool_beds),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.1.6",
        "Сквозные проезды в жилых зданиях",
        ("residential",),
        "IfcSpace",
        ("ThroughPassage", "ClearWidth", "ClearHeight", "SpacingAlongInnerContour"),
        _flagged("ThroughPassage", _through_passage),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.13",
        "Площадь отсека технического этажа несекционного жилого дома",
        ("residential",),
        "IfcSpace",
        ("NonSectionalTechnicalCompartment", "CompartmentArea"),
        _flagged("NonSectionalTechnicalCompartment", _technical_compartment),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.4.3.3",
        "Открывающиеся створки окна лестничной клетки Л1",
        ("residential",),
        "IfcWindow",
        ("StairL1Window", "OpenableSashArea"),
        _flagged("StairL1Window", _l1_window),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.4.3.7",
        "Световые проёмы или шахта лестничной клетки Л2",
        ("residential",),
        "IfcSpace",
        ("StairwellL2", "RoofLightArea", "FlightGap", "ShaftArea"),
        _flagged("StairwellL2", _l2_stairwell),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.1.4",
        "Допустимое уменьшение площади помещения от нормы",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        ("RoomBelowNormArea", "AreaReductionPercent", "BuiltIntoResidential"),
        _flagged("RoomBelowNormArea", _area_reduction),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.15",
        "Уклон пандусов внутри здания на путях передвижения людей",
        PUBLIC_AND_MULTI,
        "IfcRamp",
        ("IndoorPeopleRamp", "SlopeRatio"),
        _flagged("IndoorPeopleRamp", _indoor_ramp),
    ),
    rule(
        ADMIN_STANDARD,
        "4.2.9",
        "Ширина выхода и маршей при работающих с нарушением опорно-двигательного аппарата",
        ("administrative",),
        ("IfcDoor", "IfcStairFlight"),
        ("MobilityImpairedWorkforceRoute", "ClearWidth"),
        _flagged("MobilityImpairedWorkforceRoute", _impaired_route),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.5.7",
        "Ширина и глубина жилой комнаты для проживания инвалидов",
        EVAC_TYPES,
        "IfcSpace",
        ("DisabledResidentRoom", "RoomWidth", "RoomDepth", "MobilityGroup", "HasSummerRoom"),
        _flagged("DisabledResidentRoom", _disabled_room),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.7",
        "Винтовые лестницы на эвакуационных путях",
        EVAC_TYPES,
        "IfcStair",
        ("EgressStair", "IfcStair.PredefinedType"),
        _flagged("EgressStair", _not_spiral),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.34",
        "Ограждения эвакуационных лестниц",
        EVAC_TYPES,
        "IfcStair",
        ("EgressStair", "HasGuard"),
        _flagged("EgressStair", _guarded("HasGuard")),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.36",
        "Помещения, встроенные в лестничную клетку",
        EVAC_TYPES,
        "IfcSpace",
        ("StairwellEnclosure", "ContainsBuiltInRoom"),
        _flagged("StairwellEnclosure", _guarded("ContainsBuiltInRoom", expected=False)),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.28",
        "Открытые переходы к лестничным клеткам Н1",
        EVAC_TYPES,
        "IfcSpace",
        (AIR_ZONE, "CrossingIsOpen"),
        _flagged(AIR_ZONE, _guarded("CrossingIsOpen")),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.29",
        "Переходы к лестничным клеткам Н1 во внутренних углах здания",
        EVAC_TYPES,
        "IfcSpace",
        (AIR_ZONE, "InInternalCorner"),
        _flagged(AIR_ZONE, _guarded("InInternalCorner", expected=False)),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.30",
        "Ограждение наружной воздушной зоны лестничной клетки Н1",
        EVAC_TYPES,
        "IfcSpace",
        (AIR_ZONE, "HasGuardrail"),
        _flagged(AIR_ZONE, _guarded("HasGuardrail")),
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES
