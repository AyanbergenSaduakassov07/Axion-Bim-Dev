from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_parent, get_pset
from ifcopenshell.util.unit import get_project_unit

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_mgn import DOOR_PSET

from .common import (
    FUNCTIONAL_CLASS_PROPERTY,
    NOT_APPLICABLE,
    PASS,
    SPACE_OCCUPANCY_PSET,
    STANDARD,
    _BuildingFireData,
    _containing_building,
    _result,
    _scaled,
    _space_occupancies,
)
from .exits import _is_exit


def _has_fire_exit_data(model: ifcopenshell.file) -> bool:
    return any(get_pset(door, DOOR_PSET, "FireExit") is not None for door in model.by_type("IfcDoor"))


def _exit_count_threshold(
    space: entity_instance, read_buildings: Callable[[], _BuildingFireData]
) -> tuple[int, str, int]:
    """Applicable limit, its case, and the lowest limit the missing data still allows."""
    building = _containing_building(space)
    classes = read_buildings().get(building, ((), 0))[0] if building is not None else ()
    if "Ф1.1" in classes:
        return 10, "Ф1.1 rooms", 10
    lowest = 50 if classes else 10
    seen = {space}
    parent = get_parent(space)
    while parent is not None and parent not in seen:
        if parent.is_a("IfcBuildingStorey"):
            model = space.file
            unit = (
                get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
            )
            elevation = _scaled(parent.Elevation, unit, "LENGTHUNIT")
            if elevation is not None and elevation < 0:
                return 15, "Basement and plinth storey rooms", min(lowest, 15)
            if elevation is not None:
                return 50, "Rooms", lowest
            break
        seen.add(parent)
        parent = get_parent(parent)
    return 50, "Rooms", min(lowest, 15)


def _missing_exit_data(key: str, needed: str, message: str) -> CheckResult:
    return _result(CheckStatus.INSUFFICIENT_DATA, "5.2.4", key, needed, message, missing_inputs=(needed,))


def _exit_count(  # noqa: PLR0911 - one return per missing input
    space: entity_instance,
    *,
    read_buildings: Callable[[], _BuildingFireData],
    has_fire_exit_data: Callable[[], bool],
) -> CheckResult:
    occupancy = _space_occupancies({space}).get(space)
    if occupancy is None:
        return _missing_exit_data(
            "exit:occupancy_unknown",
            f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
            "Record the number of occupants of the space.",
        )

    # shortcut: Skip Ф5 cases until hazard categories, shift occupancies and areas are available.
    threshold, case, lowest = _exit_count_threshold(space, read_buildings)
    if occupancy <= lowest:
        return NOT_APPLICABLE
    if occupancy <= threshold:
        return _missing_exit_data(
            "exit:class_unknown",
            f"{FUNCTIONAL_CLASS_PROPERTY}, IfcBuildingStorey.Elevation",
            "Record the functional fire class of the building and the storey elevation.",
        )
    if not any(
        (door := boundary.RelatedBuildingElement) is not None and door.is_a("IfcDoor")
        for boundary in space.BoundedBy
    ):
        return _missing_exit_data(
            "exit:boundaries_unknown",
            "IfcRelSpaceBoundary to the room's doors",
            "Export space boundaries so the room's doors can be found.",
        )

    exit_doors = {
        door
        for boundary in space.BoundedBy
        if (door := boundary.RelatedBuildingElement) is not None and door.is_a("IfcDoor") and _is_exit(door)
    }
    exits = len(exit_doors)
    clause = "5.2.4"
    if exits == 0 and not has_fire_exit_data():
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "exit:fire_exit_unknown",
            f"{DOOR_PSET}.FireExit",
            f"Record {DOOR_PSET}.FireExit on doors to identify evacuation exits.",
            missing_inputs=(f"{DOOR_PSET}.FireExit",),
        )
    evidence = {"clause": clause, "occupancy": occupancy, "threshold": threshold, "exits": exits}
    if exits >= 2:
        return replace(PASS, evidence=evidence)
    return CheckResult(
        CheckStatus.FAIL,
        "exit:count",
        "At least 2 evacuation exits",
        f"{exits} exit(s)",
        f"{STANDARD} §{clause}. {case} for more than {threshold} people require at least 2 evacuation exits.",
        evidence,
    )
