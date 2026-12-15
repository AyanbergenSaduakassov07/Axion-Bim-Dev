"""Clear dimensions and floor areas from the wave-5 register clauses."""

from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_aggregate, get_pset

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, RAMP_PSET, RAMP_QTO, _measure

from .common import (
    ACCESS_STANDARD,
    EGRESS_CORRIDOR,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    SPACE_QTO,
    dimension,
    floor_area,
    missing,
    room_height,
    rule,
    space_width,
)
from .measure import INPUTS, declared_bool, declared_length, tagged_use
from .residential import STANDARD as RESIDENTIAL_STANDARD

ADMIN_STANDARD = ("СП РК 3.02-108-2013", "Астана 2024, официальное издание")
ACCESS_TYPES = (*PUBLIC_TYPES, "residential")
RAMP_COMMON = "Pset_RampCommon"
OFFICES = {"office": ("office", "офис", "офисное помещение", "кеңсе")}


def _egress_headroom(space: entity_instance) -> CheckResult:
    route = declared_bool(space, "OnEgressRoute")
    if route is False:
        return NOT_APPLICABLE
    if route is None and tagged_use(space, {"egress": EGRESS_CORRIDOR}) is None:
        return missing("egress_route:unknown", f"{INPUTS}.OnEgressRoute")
    # Headroom accounts for fixtures below the ceiling, including sprinklers.
    return dimension(declared_length(space, "Headroom"), "м", minimum=2.0)


def _door_threshold(door: entity_instance) -> CheckResult:
    for set_name in (DOOR_PSET, DOOR_QTO, INPUTS):
        height = _measure(door, set_name, "ThresholdHeight", "LENGTHUNIT")
        if height is not None and height >= 0:
            return dimension((height, f"{set_name}.ThresholdHeight"), "м", maximum=0.014)
    return missing("measurement:unknown", f"{DOOR_PSET}.ThresholdHeight")


def _straight_flight_landing(landing: entity_instance) -> CheckResult:
    slab_type = getattr(landing, "PredefinedType", None)
    intermediate = declared_bool(landing, "IntermediateStraightFlightLanding")
    if intermediate is False or slab_type not in (None, "NOTDEFINED", "LANDING"):
        return NOT_APPLICABLE
    if intermediate is None:
        return missing("landing_role:unknown", f"{INPUTS}.IntermediateStraightFlightLanding")
    width = declared_length(landing, "ClearWidth", "Pset_SlabCommon", "Qto_SlabBaseQuantities")
    return dimension(width, "м", minimum=1.0)


def _office_height(space: entity_instance) -> CheckResult:
    office = declared_bool(space, "OfficeSpace")
    if office is False:
        return NOT_APPLICABLE
    if office is None and tagged_use(space, OFFICES) is None:
        return missing("office_use:unknown", f"{INPUTS}.OfficeSpace")
    return dimension(room_height(space), "м", minimum=3.0)


def _interior_door_width(door: entity_instance) -> CheckResult:
    accessible = declared_bool(door, "HandicapAccessible", DOOR_PSET)
    external = declared_bool(door, "IsExternal", DOOR_PSET)
    if accessible is False or external is True:
        return NOT_APPLICABLE
    if accessible is None or external is None:
        return missing("door_role:unknown", f"{DOOR_PSET}.HandicapAccessible и IsExternal")
    width = declared_length(door, "ClearWidth", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    return dimension(width, "м", minimum=0.9)


def _ramp_width(flight: entity_instance) -> CheckResult:
    ramp = get_aggregate(flight)
    carrier = ramp if ramp is not None and ramp.is_a("IfcRamp") else flight
    accessible = declared_bool(carrier, "HandicapAccessible", RAMP_COMMON)
    if accessible is False:
        return NOT_APPLICABLE
    if accessible is None:
        return missing("ramp_use:unknown", f"{RAMP_COMMON}.HandicapAccessible")
    width = declared_length(flight, "ClearWidth", RAMP_PSET, RAMP_QTO, "BaseQuantities")
    return dimension(width, "м", minimum=1.2)


def _interbuilding_width(space: entity_instance) -> CheckResult:
    interbuilding = declared_bool(space, "InterbuildingPassage")
    if interbuilding is False:
        return NOT_APPLICABLE
    if interbuilding is None:
        return missing("passage_use:unknown", f"{INPUTS}.InterbuildingPassage")
    return dimension(space_width(space), "м", minimum=2.0)


def _reception_area(space: entity_instance) -> CheckResult:
    reception = declared_bool(space, "AccessibleVisitorReception")
    if reception is False:
        return NOT_APPLICABLE
    if reception is None:
        return missing("reception_use:unknown", f"{INPUTS}.AccessibleVisitorReception")
    stations = get_pset(space, INPUTS, "WorkstationCount")
    if type(stations) is not int or stations < 1:
        return missing("workstations:unknown", f"{INPUTS}.WorkstationCount")
    minimum = {1: 12.0, 2: 18.0}.get(stations)
    if minimum is None:
        return NOT_APPLICABLE
    return dimension(floor_area(space), "м²", minimum=minimum)


RULES = (
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.20",
        "Высота эвакуационного пути в свету",
        ("residential",),
        "IfcSpace",
        ("OnEgressRoute", "Headroom"),
        _egress_headroom,
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.6.6",
        "Высота порога дверного проёма",
        ("residential",),
        "IfcDoor",
        ("ThresholdHeight",),
        _door_threshold,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.19",
        "Ширина промежуточной площадки прямого марша",
        PUBLIC_TYPES,
        "IfcSlab",
        ("IntermediateStraightFlightLanding", "ClearWidth"),
        _straight_flight_landing,
    ),
    rule(
        ADMIN_STANDARD,
        "4.4.1.2",
        "Высота потолка офисного помещения",
        ("administrative",),
        "IfcSpace",
        ("OfficeSpace", f"{SPACE_QTO}.FinishCeilingHeight"),
        _office_height,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.14",
        "Ширина доступной внутренней двери",
        ACCESS_TYPES,
        "IfcDoor",
        ("HandicapAccessible", "IsExternal", "ClearWidth"),
        _interior_door_width,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.22",
        "Ширина доступного пандуса",
        ACCESS_TYPES,
        "IfcRampFlight",
        ("HandicapAccessible", "ClearWidth"),
        _ramp_width,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.41",
        "Ширина коридора или перехода в другое здание",
        ACCESS_TYPES,
        "IfcSpace",
        ("InterbuildingPassage", "ClearWidth"),
        _interbuilding_width,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.6.9",
        "Площадь доступного помещения индивидуального приёма",
        ACCESS_TYPES,
        "IfcSpace",
        ("AccessibleVisitorReception", "WorkstationCount", "NetFloorArea"),
        _reception_area,
    ),
)
