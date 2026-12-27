from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import replace
from itertools import combinations
from typing import NamedTuple

import ifcopenshell
import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_decomposition, get_parent, get_pset
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.unit import get_project_unit
from shapely import Point, area, polygons, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _width

from .common import (
    FUNCTIONAL_CLASS_PROPERTY,
    NOT_APPLICABLE,
    PASS,
    SPACE_OCCUPANCY_PSET,
    STANDARD,
    _BuildingFireData,
    _containing_building,
    _greater,
    _length,
    _result,
    _scaled,
    _space_occupancies,
    log,
)
from .geometry import _corridor_length, _is_corridor, _landing_mesh, _space_perimeter

EXIT_MIN_WIDTH_M = 0.9  # §5.2.2, "во всех остальных случаях"
OCCUPANCY_EXIT_MIN_WIDTH_M = 1.2
F11_OCCUPANCY_LIMIT = 15
GENERAL_OCCUPANCY_LIMIT = 50
EXIT_MIN_HEIGHT_M = 2.0  # §5.2.1, except exits to a technical floor (§5.2.3, 1.8 m)
TECHNICAL_EXIT_MIN_HEIGHT_M = 1.8  # §5.2.3
EXIT_SPACING_FACTOR = 1.5  # §5.2.9 formula (1)
EXIT_SPACING_TOLERANCE_M = 0.01
RESIDENTIAL_CORRIDOR_MAX_M = 30.0
CORRIDOR_EXIT_SPACING_FACTOR = 0.33
TRAVEL_MAX_M = 40.0
TRAVEL_DISTANCE_TOLERANCE_M = 0.01
TRAVEL_LEVEL_TOLERANCE_M = 0.5


def _is_exit(door: entity_instance) -> bool:
    # Unknown FireExit is not applicable: flagging every door would bury the real failures (audit item 5).
    return get_pset(door, DOOR_PSET, "FireExit") is True


def _exit_width(door: entity_instance) -> CheckResult:
    if not _is_exit(door):
        return NOT_APPLICABLE
    return _exit_width_at_least(door, EXIT_MIN_WIDTH_M)


def _exit_width_at_least(door: entity_instance, minimum: float) -> CheckResult:
    expected = f"Clear exit width ≥ {minimum:.2f} m"
    clear, source = _width(door, "ClearWidth", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is None:
        overall, source = _length(door, "OverallWidth", DOOR_QTO, "BaseQuantities", quantity="Width")
        if overall is not None and _greater(minimum, overall):
            return _result(
                CheckStatus.FAIL,
                "5.2.2",
                "exit:width",
                expected,
                f"Even the overall width ({source}) is below the minimum clear width.",
                actual=f"{overall:g} m overall",
                source=source,
            )
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.2.2",
            "exit:width_unknown",
            expected,
            "Provide Pset_DoorCommon.ClearWidth for this evacuation exit.",
            missing_inputs=(f"{DOOR_PSET}.ClearWidth",),
        )
    if _greater(minimum, clear):
        return _result(
            CheckStatus.FAIL,
            "5.2.2",
            "exit:width",
            expected,
            f"{source} is below the minimum clear width of an evacuation exit.",
            actual=f"{clear:g} m",
            source=source,
        )
    return PASS


def _door_boundaries(door: entity_instance) -> tuple[entity_instance, ...]:
    boundaries = getattr(door, "ProvidesBoundaries", None)
    if boundaries is None:
        boundaries = door.file.get_inverse(door)
    return tuple(
        rel for rel in boundaries if rel.is_a("IfcRelSpaceBoundary") and rel.RelatedBuildingElement == door
    )


def _served_spaces(door: entity_instance) -> set[entity_instance]:
    return {
        space
        for rel in _door_boundaries(door)
        if (space := rel.RelatingSpace) is not None and space.is_a("IfcSpace")
    }


_STAIR_LABEL = re.compile(r"\bstair|лестнич|баспалдақ", re.IGNORECASE)


def _door_exit_role(door: entity_instance) -> str:
    """Positive evidence only: "exterior", "stair", else "unknown" (never guess "internal")."""
    boundaries = _door_boundaries(door)
    if any(rel.InternalOrExternalBoundary == "EXTERNAL" for rel in boundaries):
        return "exterior"
    spaces = _served_spaces(door)
    if any(
        element.is_a() in {"IfcStair", "IfcStairFlight"}
        for space in spaces
        for element in get_decomposition(space)
    ) or any(_STAIR_LABEL.search(f"{space.Name or ''} {space.LongName or ''}") for space in spaces):
        return "stair"
    return "unknown"  # shortcut: storey-held stairs in unlabelled spaces stay unknown, needs plan overlap


def _peak_occupancy(spaces: set[entity_instance]) -> tuple[int | float | None, list[str]]:
    occupancies = _space_occupancies(spaces)
    occupancy = max(occupancies.values(), default=None)
    # an unknown space may be the busy one; a known count over the general limit already decides
    if len(occupancies) < len(spaces) and (occupancy or 0) <= GENERAL_OCCUPANCY_LIMIT:
        occupancy = None
    return occupancy, sorted(space.GlobalId for space in spaces if occupancies.get(space) == occupancy)


def _occupancy_exit_width(door: entity_instance) -> CheckResult:
    if not _is_exit(door) or not (spaces := _served_spaces(door)):
        return NOT_APPLICABLE
    occupancy, space_ids = _peak_occupancy(spaces)
    # §5.2.2 says «из помещений класса Ф1.1 при числе эвакуирующихся более 15 человек».
    if occupancy is not None and occupancy <= F11_OCCUPANCY_LIMIT:
        return NOT_APPLICABLE
    expected = f"Clear exit width ≥ {OCCUPANCY_EXIT_MIN_WIDTH_M:.2f} m when applicable"
    if occupancy is None:
        result = _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.2.2",
            "exit:occupancy_unknown",
            expected,
            f"Provide {SPACE_OCCUPANCY_PSET}.OccupancyNumber for the spaces served by this exit.",
            missing_inputs=(f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",),
        )
    elif occupancy <= GENERAL_OCCUPANCY_LIMIT:
        result = _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.2.2",
            "exit:class_unknown",
            expected,
            "Confirm whether the space is class Ф1.1 for the 1.20 m width requirement.",
            missing_inputs=(FUNCTIONAL_CLASS_PROPERTY,),
        )
    else:
        result = _exit_width_at_least(door, OCCUPANCY_EXIT_MIN_WIDTH_M)
        # shortcut: the functional fire class requires reviewer confirmation until the model carries it.
        if result.status == CheckStatus.FAIL:
            result = replace(
                result,
                message=f"{result.message} The 1.20 m requirement does not apply to residential "
                "classes Ф1.3/Ф1.4. Confirm the functional fire class.",
            )
    occupancy_actual = "Occupancy unknown" if occupancy is None else f"{occupancy:g} persons"
    return replace(
        result,
        actual=f"{result.actual} ({occupancy_actual})" if result.actual else occupancy_actual,
        evidence={
            "clause": "5.2.2",
            **result.evidence,
            "occupancy_number": occupancy,
            "space_global_ids": space_ids,
        },
    )


def _exit_height(door: entity_instance) -> CheckResult:
    if not _is_exit(door):
        return NOT_APPLICABLE
    clause = "5.2.1, 5.2.3"
    expected = (
        f"Clear exit height ≥ {EXIT_MIN_HEIGHT_M:g} m ({TECHNICAL_EXIT_MIN_HEIGHT_M:g} m on technical floors)"
    )
    clear, source = _width(door, "ClearHeight", DOOR_PSET, DOOR_QTO, "BaseQuantities")
    if clear is not None and not _greater(EXIT_MIN_HEIGHT_M, clear):
        return PASS
    height, kind = clear, "clear"
    if clear is None:
        height, source = _length(door, "OverallHeight", DOOR_QTO, "BaseQuantities", quantity="Height")
        kind = "overall"
    actual = f"{height:g} m {kind}" if height is not None else None
    if height is not None and _greater(TECHNICAL_EXIT_MIN_HEIGHT_M, height):
        return _result(
            CheckStatus.FAIL,
            clause,
            "exit:height",
            expected,
            f"{source} is below the minimum even for a technical-floor exit.",
            actual=actual,
            source=source,
        )
    return _result(
        CheckStatus.INSUFFICIENT_DATA,
        clause,
        "exit:height_unknown",
        expected,
        "Confirm whether this exit serves a technical floor."
        if clear is not None
        else "Provide the clear height and confirm whether this exit serves a technical floor.",
        actual=actual,
        source=source,
        missing_inputs=(f"{DOOR_PSET}.ClearHeight", "exit floor type")
        if clear is None
        else ("exit floor type",),
    )


def _project_length_scale(model: ifcopenshell.file) -> float | None:
    unit = get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
    return _scaled(1, unit, "LENGTHUNIT")


def _door_origin(door: entity_instance) -> np.ndarray | None:
    placement = door.ObjectPlacement
    # shortcut: local placements only, add grid and linear placements when transforms are supported.
    if placement is None or not placement.is_a("IfcLocalPlacement"):
        return None
    try:
        transform = get_local_placement(placement)
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        log.warning("Invalid exit placement for #%s: %s", door.id(), exc)
        return None
    return transform[:3, 3] if np.isfinite(transform).all() else None


def _exit_separation(exits: set[entity_instance], model: ifcopenshell.file) -> float | None:
    scale = _project_length_scale(model)
    if scale is None:
        return None
    centres = []
    for door in exits:
        origin = _door_origin(door)
        if origin is None:
            return None
        # shortcut: placement origin stands in for the door centre (off by up to half a leaf),
        # use the body centroid when L sits near the limit.
        centres.append(origin[:2])
    separation = max(math.dist(a, b) for a, b in combinations(centres, 2)) * scale
    return separation if math.isfinite(separation) else None


def _check_exit_spacing(
    model: ifcopenshell.file, exits: set[entity_instance], required: float, key: str, measurement: str
) -> CheckResult:
    clause = "5.2.9"
    expected = f"Exit separation ≥ {required:.2f} m"
    distance = _exit_separation(exits, model)
    if distance is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "exit:position_unknown",
            expected,
            "Provide resolvable placements for all evacuation exits and the project length unit.",
            missing_inputs=("exit door placements", "project length unit"),
        )
    if distance >= required - EXIT_SPACING_TOLERANCE_M:
        return PASS
    return _result(
        CheckStatus.FAIL,
        clause,
        key,
        expected,
        f"Farthest exit separation L={distance:.2f} m is below the required {required:.2f} m "
        f"({measurement}).",
        actual=f"{distance:.2f} m",
        source="space footprint and door placements",
    )


def _exit_spacing(space: entity_instance) -> CheckResult:
    exits = {
        door
        for boundary in space.BoundedBy
        if (door := boundary.RelatedBuildingElement) is not None and door.is_a("IfcDoor") and _is_exit(door)
    }
    count = len(exits)
    if count < 2:
        return NOT_APPLICABLE

    clause = "5.2.9"
    if _is_corridor(space):
        length = _corridor_length(space)
        if length is None:
            return _result(
                CheckStatus.INSUFFICIENT_DATA,
                clause,
                "exit:corridor_length_unknown",
                "Measurable corridor footprint",
                "Provide corridor geometry to measure D for formula (2).",
                missing_inputs=("corridor footprint geometry",),
            )
        # The printed (n - l) in formula (2) is a typo for (n - 1).
        required = CORRIDOR_EXIT_SPACING_FACTOR * length / (count - 1)
        return _check_exit_spacing(
            space.file, exits, required, "exit:corridor_spacing", f"D={length:.2f} m, n={count}, formula (2)"
        )

    perimeter = _space_perimeter(space)
    if perimeter is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "exit:perimeter_unknown",
            "Measurable room footprint",
            "Provide room geometry to measure the outer perimeter for formula (1).",
            missing_inputs=("room footprint geometry",),
        )
    required = EXIT_SPACING_FACTOR * math.sqrt(perimeter) / (count - 1)
    return _check_exit_spacing(
        space.file, exits, required, "exit:spacing", f"P={perimeter:.2f} m, n={count}, formula (1)"
    )


def _residential_corridor_section(
    space: entity_instance, *, read_buildings: Callable[[], _BuildingFireData]
) -> CheckResult:
    if not _is_corridor(space):
        return NOT_APPLICABLE
    building = _containing_building(space)
    classes = read_buildings().get(building, ((), 0))[0] if building is not None else ()
    if classes and "Ф1.3" not in classes and "Ф1.4" not in classes:
        return NOT_APPLICABLE

    # shortcut: one space represents one section, refine when IFC fire barriers can be resolved.
    length = _corridor_length(space)
    clause = "Д.5"
    tolerance = EXIT_SPACING_TOLERANCE_M if classes else 0.0
    if length is not None and length <= RESIDENTIAL_CORRIDOR_MAX_M + tolerance:
        return replace(PASS, evidence={"clause": clause, "length_m": length}) if classes else NOT_APPLICABLE
    if not classes:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "corridor:class_unknown",
            FUNCTIONAL_CLASS_PROPERTY,
            f"Record the building's functional fire class in {FUNCTIONAL_CLASS_PROPERTY}.",
            missing_inputs=(FUNCTIONAL_CLASS_PROPERTY,),
        )
    if length is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "corridor:length_unknown",
            "Measurable corridor footprint",
            "Provide corridor geometry to measure the section length.",
            missing_inputs=("corridor footprint geometry",),
        )

    return CheckResult(
        CheckStatus.FAIL,
        "corridor:section_length",
        f"Corridor section length ≤ {RESIDENTIAL_CORRIDOR_MAX_M:g} m",
        f"{length:g} m",
        f"{STANDARD} §{clause}. A residential corridor section between fire barriers must be "
        f"≤ {RESIDENTIAL_CORRIDOR_MAX_M:g} m. Split the space at the fire doors or partitions "
        "if the corridor is already divided.",
        {"clause": clause, "length_m": length},
    )


class _TravelTarget(NamedTuple):
    element: entity_instance
    footprint: BaseGeometry
    levels: tuple[float, float] | None = None

    def serves_level(self, level: float) -> bool:
        return self.levels is None or any(
            not _greater(abs(level - end), TRAVEL_LEVEL_TOLERANCE_M) for end in self.levels
        )


def _stair_travel_target(stair: entity_instance) -> _TravelTarget | None:
    mesh = _landing_mesh(stair)
    if mesh is None:
        return None
    vertices, faces = mesh
    try:
        triangles = polygons(vertices[faces, :2])
        footprint = union_all(triangles[area(triangles) > 0])
    except GEOSException as exc:
        log.warning("Invalid stair footprint for #%s: %s", stair.id(), exc)
        return None
    if footprint.is_empty:
        return None
    levels = float(vertices[:, 2].min()), float(vertices[:, 2].max())
    return _TravelTarget(stair, footprint, levels)


def _travel_targets(storey: entity_instance) -> tuple[_TravelTarget, ...]:
    scale = _project_length_scale(storey.file)
    if scale is None:
        return ()
    targets = []
    seen = {storey}
    pending = [storey]
    while pending:
        element = pending.pop()
        children = get_decomposition(element, is_recursive=False)
        pending.extend(child for child in children - seen if not child.is_a("IfcBuildingStorey"))
        seen.update(children)
        is_flight = element.is_a("IfcStairFlight") or (
            element.is_a("IfcStair") and not any(part.is_a("IfcStairFlight") for part in children)
        )
        if is_flight and (target := _stair_travel_target(element)) is not None:
            targets.append(target)
        elif (
            element.is_a("IfcDoor")
            and get_pset(element, DOOR_PSET, "IsExternal") is True
            and (origin := _door_origin(element)) is not None
        ):
            targets.append(_TravelTarget(element, Point(origin[:2] * scale)))
    return tuple(targets)


def _apartment_travel_distance(
    door: entity_instance,
    *,
    read_buildings: Callable[[], _BuildingFireData],
    read_targets: Callable[[entity_instance], tuple[_TravelTarget, ...]],
) -> CheckResult:
    if {_is_corridor(space) for space in _served_spaces(door)} != {True, False}:
        return NOT_APPLICABLE
    building = _containing_building(door)
    classes = read_buildings().get(building, ((), 0))[0] if building is not None else ()
    if "Ф1.3" not in classes and "Ф1.2" not in classes:
        return NOT_APPLICABLE

    clause = "Д.6"
    expected = "Walking distance to a stair enclosure or exit outside within the applicable table 1 limit"
    origin = _door_origin(door)
    scale = _project_length_scale(door.file)
    if origin is None or scale is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "travel:position_unknown",
            expected,
            "Provide the apartment door placement and project length unit.",
            missing_inputs=("apartment door placement", "project length unit"),
        )
    x, y, level = origin * scale
    storey = get_parent(door, "IfcBuildingStorey")
    targets = read_targets(storey) if storey is not None else ()
    point = Point(x, y)
    # shortcut: straight-line lower bound, upgrade with a corridor path graph from space boundaries.
    distance = min(
        (
            point.distance(target.footprint)
            for target in targets
            if target.element != door and target.serves_level(level)
        ),
        default=math.inf,
    )
    if not math.isfinite(distance):
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "travel:target_unknown",
            expected,
            "Provide a measurable stair flight serving this level or an external door on this storey.",
            missing_inputs=("evacuation stair flight or external door on this storey",),
        )
    return _travel_distance_result(distance, clause, expected)


def _travel_distance_result(distance: float, clause: str, expected: str) -> CheckResult:
    actual = f"{distance:g} m"
    if _greater(distance, TRAVEL_MAX_M + TRAVEL_DISTANCE_TOLERANCE_M):
        status, key = CheckStatus.FAIL, "travel:distance"
        message = (
            f"The {actual} straight-line lower bound exceeds the largest table 1 limit of {TRAVEL_MAX_M:g} m."
        )
    else:
        status, key = CheckStatus.NOT_EVALUATED, "travel:path_not_measured"
        message = (
            f"The straight-line lower bound is {actual}. The reviewer must measure the walking path and "
            "confirm the fire resistance degree, construction class and dead-end layout to apply the "
            "10–40 m table 1 limit."
        )
    return CheckResult(
        status,
        key,
        expected,
        actual,
        f"{STANDARD} §{clause}. {message}",
        {
            "clause": clause,
            "distance_m": distance,
        },
    )
