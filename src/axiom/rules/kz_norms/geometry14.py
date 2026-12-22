"""Wave 14: declared-scope checks for basements, storey counts, room heights, shafts and lift cabins."""

from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _greater

from .common import HEALTHCARE_STANDARD, PUBLIC_STANDARD, NormRule, dimension, missing, rule
from .geometry6 import _condition
from .geometry10 import HVAC_STANDARD, _count, _flagged, _len, _number
from .geometry11 import ADMIN_STANDARD, EVAC_STANDARD, EVAC_TYPES, PUBLIC_AND_MULTI
from .geometry12 import _all
from .geometry13 import HOSPITAL_STANDARD
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .residential import STANDARD as RESIDENTIAL_STANDARD

PRESCHOOL_ODVO_STANDARD = ("СН РК 3.02-10-2011", "Астана 2024, официальное издание")
BASEMENT_WINDOW_AREA = 200  # м² подвала на одно окно, СП РК 3.02-113-2014 4.2.7
HOSPITAL_STOREYS = 9  # СП РК 3.02-113-2014 4.3.2.1
CHILDREN_WARD_STOREY = 5
YOUNG_CHILD_WARD_STOREY = 2
SLOPED_ROOM_MIN = 2.5  # м, СП РК 3.02-107-2014 4.1.9
MOBILE_ROOM_MIN = 2.4  # м, СП РК 3.02-108-2013 4.1.3
AMENITY_MIN, AMENITY_MIN_IVA, HALL_MIN = 2.5, 2.7, 3.0
CABIN_LONG_SIDE, CABIN_SHORT_SIDE = 2.1, 1.1  # м, СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3


def _basement_windows(storey: entity_instance) -> CheckResult:
    area, area_source = _number(storey, "BasementArea")
    count = _count(storey, "BasementWindowCount")
    window_count = (
        dimension(count, "", minimum=area / BASEMENT_WINDOW_AREA)
        if area is not None
        else missing("property:unknown", area_source)
    )
    return checks(
        _condition(storey, "BasementWindowSizeAsRequired"),
        _condition(storey, "BasementWindowWells"),
        window_count,
    )


def _storey_limits(building: entity_instance) -> CheckResult:
    results = [dimension(_count(building, "AboveGroundStoreys"), "", maximum=HOSPITAL_STOREYS)]
    for gate, key, limit in (
        ("HasChildrenWards", "ChildrenWardsHighestStorey", CHILDREN_WARD_STOREY),
        (
            "HasYoungChildOrPsychiatricWards",
            "YoungChildOrPsychiatricWardsHighestStorey",
            YOUNG_CHILD_WARD_STOREY,
        ),
    ):
        present = declared_bool(building, gate)
        if present is None:
            results.append(missing("property:unknown", f"{INPUTS}.{gate}"))
        elif present:
            results.append(dimension(_count(building, key), "", maximum=limit))
    return checks(*results)


def _sloped_room(room: entity_instance) -> CheckResult:
    return checks(
        _condition(room, "MeanHeightMeetsMinimum"),
        _len(room, "MinimumHeightAnyPart", minimum=SLOPED_ROOM_MIN),
    )


def _staff_room_height(room: entity_instance) -> CheckResult:
    """Minimum depends on room kind, subregion IVA and mobile building; an open flag may leave a range."""
    kind = get_pset(room, INPUTS, "RoomHeightKind")
    if kind not in ("amenity", "assembly"):
        return missing("property:unknown", f"{INPUTS}.RoomHeightKind")
    height = declared_length(room, "ClearHeight")
    if height[0] is None:
        return measurement_missing(height)
    iva = declared_bool(room, "ClimateSubregionIVA")
    mobile = declared_bool(room, "MobileBuilding")
    if kind == "assembly":
        base = {HALL_MIN}
    else:
        base = {AMENITY_MIN, AMENITY_MIN_IVA} if iva is None else {AMENITY_MIN_IVA if iva else AMENITY_MIN}
    options = {MOBILE_ROOM_MIN} if mobile else base if mobile is False else base | {MOBILE_ROOM_MIN}
    if _greater(min(options), height[0]):
        return dimension(height, "м", minimum=min(options))
    if not _greater(max(options), height[0]):
        return PASS
    gap = (
        "MobileBuilding"
        if mobile is None and len(options) > 1 and min(options) == MOBILE_ROOM_MIN
        else "ClimateSubregionIVA"
    )
    return missing("property:unknown", f"{INPUTS}.{gap}")


def _transit_duct(duct: entity_instance) -> CheckResult:
    exempt = declared_bool(duct, "ShaftFloorPassageExempt")
    if exempt is None:
        return missing("property:unknown", f"{INPUTS}.ShaftFloorPassageExempt")
    if exempt:
        return NOT_APPLICABLE  # shaft floor passages are outside the clause
    return _all(("SealedWithNoncombustible", True), ("FireResistanceLimitMaintained", True))(duct)


def _lift_cabin(lift: entity_instance) -> CheckResult:
    return checks(
        _len(lift, "CabinLongSide", minimum=CABIN_LONG_SIDE),
        _len(lift, "CabinShortSide", minimum=CABIN_SHORT_SIDE),
    )


RULES: tuple[NormRule, ...] = (
    rule(
        HEALTHCARE_STANDARD,
        "4.2.7",
        "Окна с приямками в наружных стенах подвалов",
        ("healthcare",),
        "IfcBuildingStorey",
        (
            "BasementWindowedStorey",
            "BasementArea",
            "BasementWindowCount",
            "BasementWindowSizeAsRequired",
            "BasementWindowWells",
        ),
        _flagged("BasementWindowedStorey", _basement_windows),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.1",
        "Этажность лечебно-профилактических учреждений и палатных отделений",
        ("healthcare",),
        "IfcBuilding",
        (
            "HealthcareStoreyLimits",
            "AboveGroundStoreys",
            "HasChildrenWards",
            "ChildrenWardsHighestStorey",
            "HasYoungChildOrPsychiatricWards",
            "YoungChildOrPsychiatricWardsHighestStorey",
        ),
        _flagged("HealthcareStoreyLimits", _storey_limits),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.27",
        "Помещения, запрещенные в цокольных и подвальных этажах",
        ("healthcare",),
        "IfcSpace",
        ("BasementOrPlinthSpace", "HasProhibitedBasementUse"),
        _flagged("BasementOrPlinthSpace", _all(("HasProhibitedBasementUse", False))),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.1.9",
        "Высота помещения с наклонным потолком",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        ("PublicSlopedCeilingRoom", "MeanHeightMeetsMinimum", "MinimumHeightAnyPart"),
        _flagged("PublicSlopedCeilingRoom", _sloped_room),
    ),
    rule(
        ADMIN_STANDARD,
        "4.1.3",
        "Высота бытовых помещений, залов собраний, столовых и административных помещений",
        ("administrative",),
        "IfcSpace",
        ("RoomHeightScope", "RoomHeightKind", "ClearHeight", "ClimateSubregionIVA", "MobileBuilding"),
        _flagged("RoomHeightScope", _staff_room_height),
    ),
    rule(
        HOSPITAL_STANDARD,
        "5.3.7",
        "Сообщение шахт лифтов и лестничных клеток с подвалами",
        ("healthcare",),
        "IfcSpace",
        ("ShaftConnectedToBasement", "IsLiftShaftWithPressurizedHalls", "HallDoorsSelfClosing"),
        _flagged(
            "ShaftConnectedToBasement",
            _all(("IsLiftShaftWithPressurizedHalls", True), ("HallDoorsSelfClosing", True)),
        ),
    ),
    rule(
        PRESCHOOL_ODVO_STANDARD,
        "5.3.7",
        "Обособленные выходы встроенного или блокируемого ОДВО",
        ("preschool",),
        "IfcBuilding",
        ("PreschoolBuiltInOrBlocked", "HasIndependentOutdoorExits", "SchoolTransitRouteThroughPreschool"),
        _flagged(
            "PreschoolBuiltInOrBlocked",
            _all(("HasIndependentOutdoorExits", True), ("SchoolTransitRouteThroughPreschool", False)),
        ),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.24",
        "Сообщение незадымляемых лестничных клеток с разными секциями коридора",
        EVAC_TYPES,
        "IfcSpace",
        ("CorridorDividedByFirePartitions", "SmokeFreeStairsToDifferentSections"),
        _flagged("CorridorDividedByFirePartitions", _all(("SmokeFreeStairsToDifferentSections", True))),
    ),
    rule(
        HVAC_STANDARD,
        "7.10.15",
        "Уплотнение мест прохода транзитных воздуховодов",
        EVAC_TYPES,
        "IfcDuctSegment",
        (
            "TransitDuctPenetration",
            "ShaftFloorPassageExempt",
            "SealedWithNoncombustible",
            "FireResistanceLimitMaintained",
        ),
        _flagged("TransitDuctPenetration", _transit_duct),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "Прил. Б Таблица Б.1 прим. 3",
        "Кабины лифтов грузоподъемностью 630 кг или 1000 кг",
        ("residential",),
        "IfcTransportElement",
        ("LiftRated630Or1000kg", "CabinLongSide", "CabinShortSide"),
        _flagged("LiftRated630Or1000kg", _lift_cabin),
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["RULES", "rules_for"]
