from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE
from axiom.rules.kz_fire.stairs import _landing_stair_parts
from axiom.rules.kz_mgn import _width

from .common import (
    CLASSROOM,
    CORRIDOR,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    declared_value,
    dimension,
    labels,
    matches,
    missing,
    room_height,
    rule,
)
from .measure import INPUTS

HEIGHT, HEIGHT_LIMITS = "4.1.6", (3.0, 100, 3.3, 100, 3.6)
LANDING, LANDING_LIMITS = "4.2.2.20", ()  # Compare to the clear width of the adjoining flight.
LIMITS = (
    (f"{PUBLIC_STANDARD[0]} {HEIGHT}", HEIGHT_LIMITS),
    (f"{PUBLIC_STANDARD[0]} {LANDING}", LANDING_LIMITS),
)
ORDINARY = CLASSROOM + (
    "office",
    "meeting room",
    "doctor office",
    "doctor s office",
    "sanatorium bedroom",
    "офис",
    "переговорная",
    "кабинет врача",
    "жилая комната санатория",
    "кеңсе",
    "жиналыс бөлмесі",
)
LAUNDRY = (
    "laundry production room",
    "производственное помещение прачечной",
    "производственный цех прачечной",
    "кір жуатын өндірістік бөлме",
)
BATH = ("bathhouse main room", "основное помещение бани", "моншаның негізгі бөлмесі")


def _height(room: entity_instance) -> CheckResult:
    use = labels(room)
    ordinary, under_capacity, small_bath, _, tall = HEIGHT_LIMITS
    if matches(use, LAUNDRY):
        limit = tall
    elif matches(use, BATH):
        # the limit is the capacity of the whole bath complex, which one room's occupancy cannot tell
        capacity = declared_value(room, "BathComplexCapacity")
        if not isinstance(capacity, int | float) or isinstance(capacity, bool):
            return missing("occupancy:unknown", f"{INPUTS}.BathComplexCapacity (мест в банном комплексе)")
        limit = small_bath if capacity < under_capacity else tall
    elif matches(use, CORRIDOR):
        return UNMATCHED
    elif matches(use, ORDINARY):
        limit = ordinary
    else:
        return UNMATCHED
    return dimension(room_height(room), "м", minimum=limit)


def _landing(landing: entity_instance) -> CheckResult:
    if getattr(landing, "PredefinedType", None) != "LANDING":
        return NOT_APPLICABLE
    parts = _landing_stair_parts(landing) or []
    connections = (*landing.ConnectedTo, *landing.ConnectedFrom)
    neighbors = {
        part for rel in connections for part in (rel.RelatedElement, rel.RelatingElement) if part in parts
    }
    if not neighbors:
        return missing("flight:unknown", "связь площадки со смежным маршем (IfcRelConnectsElements)")
    clear, source = _width(landing, "ClearWidth", "Pset_SlabCommon", "Qto_SlabBaseQuantities")
    widths = [
        _width(flight, "ClearWidth", "Pset_StairFlightCommon", "Qto_StairFlightBaseQuantities")[0]
        for flight in neighbors
    ]
    if clear is None or any(width is None for width in widths):
        return missing(
            "measurement:unknown", "минимальную ширину в свету площадки и смежных маршей (ClearWidth)"
        )
    return dimension((clear, source), "м", minimum=max(w for w in widths if w is not None))


RULES = (
    rule(
        PUBLIC_STANDARD,
        HEIGHT,
        "Высота помещений общественных зданий",
        tuple(kind for kind in PUBLIC_TYPES if kind != "preschool"),
        "IfcSpace",
        ("Назначение", "FinishCeilingHeight", "BathComplexCapacity"),
        _height,
    ),
    rule(
        PUBLIC_STANDARD,
        LANDING,
        "Ширина лестничной площадки",
        PUBLIC_TYPES,
        "IfcSlab",
        ("IfcRelConnectsElements", "ClearWidth"),
        _landing,
    ),
)
