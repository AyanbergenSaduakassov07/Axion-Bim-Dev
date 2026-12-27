"""Clear dimensions and floor areas from the wave-5 register clauses."""

from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _measure

from .common import (
    ACCESS_STANDARD,
    EGRESS_CORRIDOR,
    PUBLIC_TYPES,
    SPACE_QTO,
    UNMATCHED,
    dimension,
    floor_area,
    missing,
    note_input,
    room_height,
    rule,
    space_width,
)
from .measure import INPUTS, declared_bool, declared_count, declared_length, tagged_use
from .residential import STANDARD as RESIDENTIAL_STANDARD

ADMIN_STANDARD = ("СП РК 3.02-108-2013", "Астана 2024, официальное издание")
ACCESS_TYPES = (*PUBLIC_TYPES, "residential")
OFFICES = {"office": ("office", "офис", "офисное помещение", "кеңсе")}


def _egress_headroom(space: entity_instance) -> CheckResult:
    route = declared_bool(space, "OnEgressRoute")
    if route is False:
        return NOT_APPLICABLE
    if route is None and tagged_use(space, {"egress": EGRESS_CORRIDOR}) is None:
        return UNMATCHED
    # Headroom accounts for fixtures below the ceiling, including sprinklers.
    return dimension(declared_length(space, "Headroom"), "м", minimum=2.0)


def _door_threshold(door: entity_instance) -> CheckResult:
    for set_name in (DOOR_PSET, DOOR_QTO, INPUTS):
        height = _measure(door, set_name, "ThresholdHeight", "LENGTHUNIT")
        if height is not None and height >= 0:
            if set_name == INPUTS:
                note_input("ThresholdHeight")
            return dimension((height, f"{set_name}.ThresholdHeight"), "м", maximum=0.014)
    return missing("measurement:unknown", f"{DOOR_PSET}.ThresholdHeight")


def _office_height(space: entity_instance) -> CheckResult:
    office = declared_bool(space, "OfficeSpace")
    if office is False:
        return NOT_APPLICABLE
    if office is None and tagged_use(space, OFFICES) is None:
        return UNMATCHED
    return dimension(room_height(space), "м", minimum=3.0)


def _interbuilding_width(space: entity_instance) -> CheckResult:
    interbuilding = declared_bool(space, "InterbuildingPassage")
    if interbuilding is False:
        return NOT_APPLICABLE
    if interbuilding is None:
        return UNMATCHED
    return dimension(space_width(space), "м", minimum=2.0)


def _reception_area(space: entity_instance) -> CheckResult:
    reception = declared_bool(space, "AccessibleVisitorReception")
    if reception is False:
        return NOT_APPLICABLE
    if reception is None:
        return UNMATCHED
    stations, source = declared_count(space, "WorkstationCount", minimum=1)  # no workstation, no reception
    if stations is None:
        return missing("workstations:unknown", source)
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
