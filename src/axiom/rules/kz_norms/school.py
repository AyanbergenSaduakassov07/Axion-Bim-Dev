from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, _length, _space_occupancies
from axiom.rules.kz_fire.exits import _door_exit_role, _served_spaces
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _width

from .common import (
    CLASSROOM,
    PUBLIC_STANDARD,
    UNMATCHED,
    dimension,
    labels,
    matches,
    missing,
    rule,
)
from .measure import declared_bool

CLASSROOM_EXIT, CLASSROOM_EXIT_LIMITS = "4.2.2.29", (0.9, 15)
LIMITS = ((f"{PUBLIC_STANDARD[0]} {CLASSROOM_EXIT}", CLASSROOM_EXIT_LIMITS),)


def exit_width(  # noqa: PLR0911 - one return per missing-input case
    door: entity_instance,
    room_tags: tuple[str, ...],
    occupancy_trigger: int,
    occupied_minimum: float,
    base_minimum: float | None = None,
) -> CheckResult:
    fire_exit = declared_bool(door, "FireExit", DOOR_PSET)
    if fire_exit is False:
        return NOT_APPLICABLE
    rooms = {room for room in _served_spaces(door) if matches(labels(room), room_tags)}
    if not rooms:
        return UNMATCHED
    if fire_exit is None:
        role = _door_exit_role(door)
        if role == "unknown":
            return missing("exit_role:unknown", f"{DOOR_PSET}.FireExit")
        if role == "internal":
            return NOT_APPLICABLE
    occupancies = _space_occupancies(rooms)
    if any(count > occupancy_trigger for count in occupancies.values()):
        minimum = occupied_minimum
    elif len(occupancies) < len(rooms):
        return missing("occupancy:unknown", "расчётную вместимость помещения (OccupancyNumber)")
    else:
        minimum = base_minimum
    if minimum is None:
        return NOT_APPLICABLE

    clear, source = _width(door, "ClearWidth", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is not None:
        return dimension((clear, source), "м", minimum=minimum)
    overall, source = _length(door, "OverallWidth", DOOR_QTO, "BaseQuantities", quantity="Width")
    if overall is not None and overall < minimum:
        return dimension((overall, f"{source} (верхняя граница ширины в свету)"), "м", minimum=minimum)
    return missing("measurement:unknown", "ширину двери в свету (ClearWidth)")


def _classroom_exit(door: entity_instance) -> CheckResult:
    minimum, pupils = CLASSROOM_EXIT_LIMITS
    return exit_width(door, CLASSROOM, pupils, minimum)


RULES = (
    rule(
        PUBLIC_STANDARD,
        CLASSROOM_EXIT,
        "Ширина двери выхода из учебного помещения",
        ("school",),
        "IfcDoor",
        ("IfcRelSpaceBoundary", "FireExit", "OccupancyNumber", "ClearWidth"),
        _classroom_exit,
    ),
)
