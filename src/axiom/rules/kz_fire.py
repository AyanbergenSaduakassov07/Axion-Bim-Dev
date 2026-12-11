"""Advisory fire-safety checks for СП РК 2.02-101-2022 (evacuation exits and stairs), on IFC data only.

Exit widths are screened against the 0.9 m floor and the 1.2 m occupancy case of §5.2.2. Stair flight
widths also screen the storey occupancy and functional fire class cases of §5.3.9. The reviewer
confirms the recorded functional fire class and which stair flights serve evacuation.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import cache, partial
from itertools import combinations
from pathlib import Path
from typing import NamedTuple, cast

import ifcopenshell
import ifcopenshell.geom
import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.ifcopenshell_wrapper import CURVES_SURFACES_AND_SOLIDS, triangulation_element
from ifcopenshell.util.element import get_parent, get_pset
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_edges, get_faces, get_vertices
from ifcopenshell.util.unit import get_project_unit
from shapely import area, get_coordinates, get_parts, linestrings, polygonize, polygons, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from axiom.findings import Category, CheckStatus, Finding, Severity
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, Rule, RuleMeta, Scope, ruleset_version
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _greater, _scaled, _width
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

STANDARD = "СП РК 2.02-101-2022"
SOURCE_URL = "https://new-shop.ksm.kz/media/egfntd/ntdgo/C%D0%9F_%D0%A0%D0%9A_2.02-101.pdf"
EXIT_MIN_WIDTH_M = 0.9  # §5.2.2, "во всех остальных случаях"
OCCUPANCY_EXIT_MIN_WIDTH_M = 1.2
F11_OCCUPANCY_LIMIT = 15
GENERAL_OCCUPANCY_LIMIT = 50
SPACE_OCCUPANCY_PSET = "Pset_SpaceOccupancyRequirements"
EXIT_MIN_HEIGHT_M = 2.0  # §5.2.1, except exits to a technical floor (§5.2.3, 1.8 m)
TECHNICAL_EXIT_MIN_HEIGHT_M = 1.8  # §5.2.3
EXIT_SPACING_FACTOR = 1.5  # §5.2.9 formula (1)
EXIT_SPACING_TOLERANCE_M = 0.01
RESIDENTIAL_CORRIDOR_MAX_M = 30.0
TREAD_MIN_M = 0.25  # §5.3.11, strictly "более 0,25 м"
RISER_MAX_M = 0.22  # §5.3.12, "не более 0,22 м"
STAIR_MIN_WIDTH_M = (
    0.9  # §5.3.9 "для всех остальных случаев"; 0.7 m single workplaces, 1.35/1.8 m by occupancy or class
)
OCCUPANCY_STAIR_MIN_WIDTH_M = 1.35
CLASS_F11_MIN_WIDTH_M = 1.35
CLASS_F41_MIN_WIDTH_M = 1.80
FUNCTIONAL_CLASS_PROPERTY = "Pset_BuildingCommon.OccupancyType"
FUNCTIONAL_CLASS_PATTERN = re.compile(r"[ФF]\s*(\d)\.(\d)", re.IGNORECASE)
STOREY_OCCUPANCY_LIMIT = 200
HEADROOM_MIN_M = 2.2  # §5.3.17, read as the flight's clear headroom
STAIR_PSET = "Pset_StairFlightCommon"
CURVED_FLIGHTS = frozenset({"CURVED", "SPIRAL", "WINDER"})
PASS = CheckResult(CheckStatus.PASS)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _result(
    status: CheckStatus,
    clause: str,
    key: str,
    expected: str,
    message: str,
    *,
    actual: str | None = None,
    source: str = "",
) -> CheckResult:
    evidence = {"clause": clause, **({"measurement_source": source} if source else {})}
    return CheckResult(status, key, expected, actual, f"{STANDARD} §{clause}. {message}", evidence)


def _length(
    element: entity_instance, attribute: str, *fallback_sets: str, quantity: str = ""
) -> tuple[float | None, str]:
    """An IFC attribute in project units, else the property `quantity` (default: same name), own unit."""
    unit = get_project_unit(element.file, "LENGTHUNIT", use_cache=True)
    value = _scaled(getattr(element, attribute, None), unit, "LENGTHUNIT")
    if value is not None and value > 0:
        return value, f"{element.is_a()}.{attribute}"
    return _width(element, quantity or attribute, *fallback_sets)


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


def _served_spaces(door: entity_instance) -> set[entity_instance]:
    boundaries = getattr(door, "ProvidesBoundaries", None)
    if boundaries is None:
        boundaries = door.file.get_inverse(door)
    return {
        space
        for rel in boundaries
        if rel.is_a("IfcRelSpaceBoundary")
        and rel.RelatedBuildingElement == door
        and (space := rel.RelatingSpace) is not None
        and space.is_a("IfcSpace")
    }


def _space_occupancies(spaces: set[entity_instance]) -> dict[entity_instance, int | float]:
    occupancies: dict[entity_instance, int | float] = {}
    for space in spaces:
        count = get_pset(space, SPACE_OCCUPANCY_PSET, "OccupancyNumber")
        if type(count) in (int, float) and math.isfinite(count) and count >= 0:
            occupancies[space] = count
    return occupancies


def _peak_occupancy(spaces: set[entity_instance]) -> tuple[int | float | None, list[str]]:
    occupancies = _space_occupancies(spaces)
    occupancy = max(occupancies.values(), default=None)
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
        )
    elif occupancy <= GENERAL_OCCUPANCY_LIMIT:
        result = _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.2.2",
            "exit:class_unknown",
            expected,
            "Confirm whether the space is class Ф1.1 for the 1.20 m width requirement.",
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
    )


def _stair_value(flight: entity_instance, attribute: str) -> tuple[float | None, str]:
    # IFC4 moved the stair dimensions from attributes to Pset_StairFlightCommon.
    value, source = _width(flight, attribute, STAIR_PSET)
    return (value, source) if value is not None else _length(flight, attribute)


def _stair_check(attribute: str, clause: str, key: str, expected: str, ok: Callable[[float], bool]):
    def check(flight: entity_instance) -> CheckResult:
        value, source = _stair_value(flight, attribute)
        if value is None:
            return _result(
                CheckStatus.INSUFFICIENT_DATA,
                clause,
                f"stair:{key}_unknown",
                expected,
                f"Provide {attribute} on the stair flight (attribute or {STAIR_PSET}).",
            )
        if ok(value):
            return PASS
        return _result(
            CheckStatus.FAIL,
            clause,
            f"stair:{key}",
            expected,
            f"{source} is outside the evacuation limit. Confirm that the flight serves evacuation.",
            actual=f"{value:g} m",
            source=source,
        )

    return check


def _hull(points: np.ndarray) -> np.ndarray:
    """Convex hull of 2D points (monotone chain), counter-clockwise."""
    pts = sorted({(round(x, 6), round(y, 6)) for x, y in points})
    if len(pts) < 3:
        return np.array(pts, dtype=float)

    def chain(seq: list[tuple[float, float]]) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        for p in seq:
            while (
                len(out) >= 2
                and (
                    (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])
                )
                <= 0
            ):
                out.pop()
            out.append(p)
        return out[:-1]

    return np.array(chain(pts) + chain(pts[::-1]), dtype=float)


def _footprint_sides(points: np.ndarray) -> tuple[float, float] | None:
    """Sides of the minimum-area rectangle around the plan footprint (rotating calipers over hull edges)."""
    hull = _hull(points)
    best: tuple[float, float] | None = None
    for start, end in zip(hull, np.roll(hull, -1, axis=0), strict=True):
        edge = end - start
        length = float(np.hypot(*edge))
        if length == 0:
            continue
        along = edge / length
        across = np.array([-along[1], along[0]])
        sides = (float(np.ptp(hull @ along)), float(np.ptp(hull @ across)))
        if best is None or sides[0] * sides[1] < best[0] * best[1]:
            best = sides
    return best


def _plan_shape(
    element: entity_instance, *, footprint: entity_instance | None = None
) -> triangulation_element | None:
    if element.Representation is None:
        return None
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    if footprint is not None:
        settings.set("dimensionality", CURVES_SURFACES_AND_SOLIDS)
    try:
        return cast(triangulation_element, ifcopenshell.geom.create_shape(settings, element, footprint))
    except RuntimeError as e:  # no evaluable body: report missing data, not an error
        log.warning("No %s geometry for #%s: %s", element.is_a(), element.id(), e)
        return None


def _plan_points(flight: entity_instance) -> np.ndarray | None:
    shape = _plan_shape(flight)
    if shape is None:
        return None
    verts = get_vertices(shape.geometry, is_2d=True)
    return verts if len(verts) >= 3 else None


def _space_perimeter(space: entity_instance) -> float | None:
    footprint = _space_footprint(space)
    if footprint is None:
        return None
    perimeter = sum(polygon.exterior.length for polygon in get_parts(footprint))
    return perimeter if perimeter > 0 and math.isfinite(perimeter) else None


def _exit_separation(exits: set[entity_instance], model: ifcopenshell.file) -> float | None:
    unit = get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
    scale = _scaled(1, unit, "LENGTHUNIT")
    if scale is None:
        return None
    centres = []
    for door in exits:
        placement = door.ObjectPlacement
        # shortcut: local placements only, add grid and linear placements when transforms are supported.
        if placement is None or not placement.is_a("IfcLocalPlacement"):
            return None
        try:
            transform = get_local_placement(placement)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            log.warning("Invalid exit placement for #%s: %s", door.id(), exc)
            return None
        if not np.isfinite(transform).all():
            return None
        # shortcut: placement origin stands in for the door centre (off by up to half a leaf),
        # use the body centroid when L sits near the limit.
        centres.append(transform[:2, 3])
    separation = max(math.dist(a, b) for a, b in combinations(centres, 2)) * scale
    return separation if math.isfinite(separation) else None


CORRIDOR_EXIT_SPACING_FACTOR = 0.33


def _space_footprint(space: entity_instance) -> BaseGeometry | None:
    representation = next(
        (rep for rep in get_representations_iter(space) if rep.RepresentationIdentifier == "FootPrint"), None
    )
    shape = _plan_shape(space, footprint=representation)
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry, is_2d=True)  # Geometry is already in metres.
    if not np.isfinite(vertices).all():
        return None
    try:
        triangles = polygons(vertices[get_faces(shape.geometry)])
        surfaces = triangles[area(triangles) > 0]
        if not len(surfaces) and representation is not None:
            surfaces = get_parts(polygonize(linestrings(vertices[get_edges(shape.geometry)])))
        return union_all(surfaces)
    except GEOSException as exc:
        log.warning("Invalid space footprint for #%s: %s", space.id(), exc)
        return None


def _is_corridor(space: entity_instance) -> bool:
    labels = (space.Name, space.LongName, space.ObjectType)
    return any(
        word in (label or "").casefold() for label in labels for word in ("коридор", "дәліз", "corridor")
    )


def _corridor_length(space: entity_instance) -> float | None:
    footprint = _space_footprint(space)
    if footprint is None or footprint.is_empty:
        return None
    # shortcut: the rectangle's long side can overstate D for L- or T-shaped corridors,
    # use medial-axis length when those corridors appear.
    sides = _footprint_sides(get_coordinates(footprint))
    if sides is None or not all(math.isfinite(side) and side > 0 for side in sides):
        return None
    return max(sides)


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
        )
    required = EXIT_SPACING_FACTOR * math.sqrt(perimeter) / (count - 1)
    return _check_exit_spacing(
        space.file, exits, required, "exit:spacing", f"P={perimeter:.2f} m, n={count}, formula (1)"
    )


def _stair_width(flight: entity_instance) -> tuple[float | None, str]:
    if str(getattr(flight, "PredefinedType", "") or "") in CURVED_FLIGHTS:
        return None, "Curved flight: measure the width by hand."
    tread, _ = _stair_value(flight, "TreadLength")
    treads = getattr(flight, "NumberOfTreads", None) or get_pset(flight, STAIR_PSET, "NumberOfTreads")
    if tread is None or not isinstance(treads, int | float) or treads <= 0:
        return None, "Provide NumberOfTreads and TreadLength so the run can be told apart from the width."
    points = _plan_points(flight)
    sides = _footprint_sides(points) if points is not None else None
    if not sides:
        return None, "The flight has no body geometry to measure."
    run = treads * tread
    # shortcut: straight flights only; the side farther from treads × tread is taken as the width.
    return max(sides, key=lambda side: abs(side - run)), ""


def _base_stair_width(flight: entity_instance) -> CheckResult:
    clause = "5.3.9"
    expected = f"Flight width ≥ {STAIR_MIN_WIDTH_M:g} m on evacuation stairs (more by occupancy and class)"
    width, missing = _stair_width(flight)
    if width is None:
        return _result(CheckStatus.INSUFFICIENT_DATA, clause, "stair:width_unknown", expected, missing)
    if _greater(STAIR_MIN_WIDTH_M, round(width, 3)):
        return _result(
            CheckStatus.FAIL,
            clause,
            "stair:width",
            expected,
            "The flight footprint is narrower than an evacuation flight. 0.7 m is allowed only for stairs to "
            "single workplaces; confirm that the flight serves evacuation.",
            actual=f"{width:.3f} m",
            source="geometry footprint",
        )
    return PASS


class _StoreyOccupancy(NamedTuple):
    name: str | None
    count: int | float | None
    issue_key: str = ""


def _count_storey(storey: entity_instance) -> _StoreyOccupancy:
    spaces: set[entity_instance] = set()
    pending = [storey]
    while pending:
        children = {
            child
            for rel in pending.pop().IsDecomposedBy
            if rel.is_a("IfcRelAggregates")
            for child in rel.RelatedObjects
            if child.is_a("IfcSpace")
        } - spaces
        spaces.update(children)
        pending.extend(children)
    occupancies = _space_occupancies(spaces)
    name = storey.Name or f"IfcBuildingStorey #{storey.id()}"
    if not occupancies:
        return _StoreyOccupancy(name, None, "stair:occupancy_unknown")
    issue = "stair:occupancy_partial" if len(occupancies) < len(spaces) else ""
    return _StoreyOccupancy(name, sum(occupancies.values()), issue)


def _storey_occupancy(model: ifcopenshell.file) -> _StoreyOccupancy | None:
    storeys = model.by_type("IfcBuildingStorey")
    if not storeys or not model.by_type("IfcProject"):
        return _StoreyOccupancy(None, None, "stair:occupancy_unknown")
    unit = get_project_unit(model, "LENGTHUNIT", use_cache=True)
    elevations: dict[entity_instance, float] = {}
    missing_elevation = None
    for storey in storeys:
        elevation = _scaled(storey.Elevation, unit, "LENGTHUNIT")
        if elevation is None:
            if missing_elevation is None:
                missing_elevation = storey.Name or f"IfcBuildingStorey #{storey.id()}"
        elif elevation >= 0:
            elevations[storey] = elevation
    first = min(elevations, key=elevations.__getitem__, default=None)
    totals = sorted(
        (_count_storey(storey) for storey in elevations if storey != first),
        key=lambda storey: storey.count if storey.count is not None else -1,
        reverse=True,
    )
    busiest = totals[0] if totals else None
    if busiest and busiest.count is not None and busiest.count > STOREY_OCCUPANCY_LIMIT:
        return _StoreyOccupancy(busiest.name, busiest.count)
    if missing_elevation is not None:
        return _StoreyOccupancy(missing_elevation, None, "stair:occupancy_unknown")
    if busiest is None or busiest.count is None:
        return busiest
    incomplete = next((storey for storey in totals if storey.issue_key), None)
    if incomplete is not None:
        return _StoreyOccupancy(incomplete.name, incomplete.count, "stair:occupancy_partial")
    return None


def _occupancy_stair_width(
    flight: entity_instance, *, read_occupancy: Callable[[], _StoreyOccupancy | None]
) -> CheckResult:
    storey = read_occupancy()
    if storey is None:
        return NOT_APPLICABLE

    clause = "5.3.9"
    minimum = OCCUPANCY_STAIR_MIN_WIDTH_M
    expected = (
        f"Flight width ≥ {minimum:.2f} m when a counted storey exceeds {STOREY_OCCUPANCY_LIMIT} persons"
    )
    width, missing = _stair_width(flight)
    evidence = {"clause": clause, "storey_name": storey.name, "storey_occupancy": storey.count}
    if width is not None:
        evidence["width_m"] = width
    actual = f"{width:g} m" if width is not None else None
    if storey.issue_key == "stair:occupancy_unknown":
        key = storey.issue_key
        message = f"Provide storey elevations and {SPACE_OCCUPANCY_PSET}.OccupancyNumber for counted spaces."
    elif storey.issue_key == "stair:occupancy_partial":
        key = storey.issue_key
        message = f"Complete the missing {SPACE_OCCUPANCY_PSET}.OccupancyNumber data on {storey.name}."
    elif width is None:
        key = "stair:width_unknown"
        message = f"{storey.name} has {storey.count:g} persons in the known occupancy data. {missing}"
    elif _greater(minimum, width):
        key = "stair:width"
        message = (
            f"{storey.name} has {storey.count:g} persons in the known occupancy data. "
            f"The flight is narrower than {minimum:.2f} m. Confirm that the stair serves evacuation."
        )
    else:
        return replace(PASS, evidence=evidence)

    message += (
        f" KZ-FIRE-010 screens the Ф1.1 and Ф4.1 cases when {FUNCTIONAL_CLASS_PROPERTY} records the class."
    )
    status = CheckStatus.FAIL if key == "stair:width" else CheckStatus.INSUFFICIENT_DATA
    return CheckResult(status, key, expected, actual, f"{STANDARD} §{clause}. {message}", evidence)


def _containing_building(element: entity_instance) -> entity_instance | None:
    seen: set[entity_instance] = set()
    parent: entity_instance | None = element
    while parent is not None and parent not in seen:
        if parent.is_a("IfcBuilding"):
            return parent
        seen.add(parent)
        parent = get_parent(parent)
    return None


_BuildingFireData = dict[entity_instance, tuple[tuple[str, ...], int | None]]


def _building_fire_data(model: ifcopenshell.file) -> _BuildingFireData:
    data: _BuildingFireData = {}
    pset, prop = FUNCTIONAL_CLASS_PROPERTY.split(".")
    for building in model.by_type("IfcBuilding"):
        occupancy = get_pset(building, pset, prop)
        if isinstance(occupancy, str):
            classes = tuple(
                sorted({f"Ф{major}.{minor}" for major, minor in FUNCTIONAL_CLASS_PATTERN.findall(occupancy)})
            )
            if classes:
                data[building] = classes, 0

    schools = {building for building, (classes, _) in data.items() if "Ф4.1" in classes}
    if schools:
        unit = get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
        for storey in model.by_type("IfcBuildingStorey"):
            building = _containing_building(storey)
            if building is not None and building in schools:
                classes, count = data[building]
                if count is not None:
                    elevation = _scaled(storey.Elevation, unit, "LENGTHUNIT")
                    data[building] = classes, None if elevation is None else count + (elevation >= 0)
    return data


def _class_stair_width(
    flight: entity_instance, *, read_buildings: Callable[[], _BuildingFireData]
) -> CheckResult:
    building = _containing_building(flight)
    if building is None:
        return NOT_APPLICABLE
    classes, storeys = read_buildings().get(building, ((), 0))
    clause = "5.3.9"
    message = f"{STANDARD} §{clause}. "
    if len(classes) > 1:
        message += f"Recorded classes {', '.join(classes)} use the strictest applicable width. "
    evidence: dict[str, str | int | float] = {"clause": clause}
    if storeys is None:
        return CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "stair:storeys_unknown",
            "Above-ground storey count",
            message=message + "Provide storey elevations and a valid project length unit for class Ф4.1.",
            evidence={**evidence, "functional_class": "Ф4.1"},
        )
    # shortcut: continuous shafts use one building-wide minimum, refine once flight service is known.
    if "Ф4.1" in classes and storeys >= 4:
        functional_class, minimum = "Ф4.1", CLASS_F41_MIN_WIDTH_M
        evidence["storeys"] = storeys
        message += f"Class {functional_class} with {storeys} above-ground storeys requires {minimum:.2f} m. "
        if storeys > 5:
            message += "This is a conservative screen beyond the four- and five-storey cases in the clause. "
    elif "Ф1.1" in classes:
        functional_class, minimum = "Ф1.1", CLASS_F11_MIN_WIDTH_M
        message += f"Class {functional_class} requires {minimum:.2f} m. "
    else:
        return NOT_APPLICABLE

    expected = f"Evacuation flight width ≥ {minimum:.2f} m"
    evidence["functional_class"] = functional_class
    width, missing = _stair_width(flight)
    if width is None:
        status, key, actual = CheckStatus.INSUFFICIENT_DATA, "stair:width_unknown", None
        message += missing
    else:
        evidence["width_m"] = width
        if not _greater(minimum, width):
            return replace(PASS, message=message.rstrip(), evidence=evidence)
        status, key, actual = CheckStatus.FAIL, "stair:class_width", f"{width:g} m"
        message += "The flight is narrower than the minimum. Confirm that it serves evacuation."
    return CheckResult(status, key, expected, actual, message, evidence)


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
        )
    if length is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "corridor:length_unknown",
            "Measurable corridor footprint",
            "Provide corridor geometry to measure the section length.",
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


def _meta(id: str, name: str, clause: str, applies_to: tuple[str, ...], inputs: tuple[str, ...]) -> RuleMeta:
    return RuleMeta(
        id,
        "1",
        name,
        Category.GEOMETRY,
        Severity.MEDIUM,
        Category.GEOMETRY,
        Scope.ELEMENT,
        applies_to,
        f"Advisory dimensional check against {STANDARD} §{clause}.",
        RuleSource(kind="project_rule", reference=STANDARD, edition="2022", clause=clause, uri=SOURCE_URL),
        inputs,
    )


LANDING_MIN_LENGTH_M = 1.0
LANDING_LENGTH_TOLERANCE_M = 0.005
LANDING_LEVEL_TOLERANCE_M = 0.05
LANDING_AXIS_COSINE = math.cos(math.radians(10))


class _LandingFlight(NamedTuple):
    guid: str
    bottom: float
    top: float
    centroid: np.ndarray
    axis: np.ndarray


def _landing_mesh(element: entity_instance) -> tuple[np.ndarray, np.ndarray] | None:
    shape = _plan_shape(element)
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry)  # World coordinates are already in metres.
    if len(vertices) < 3 or not np.isfinite(vertices).all():
        return None
    return vertices, get_faces(shape.geometry)


def _landing_flight(flight: entity_instance) -> _LandingFlight | None:
    mesh = _landing_mesh(flight)
    if mesh is None:
        return None
    vertices, faces = mesh
    try:
        triangles = polygons(vertices[faces, :2])
        footprint = union_all(triangles[area(triangles) > 0])
        if footprint.is_empty:
            return None
        rectangle = np.asarray(footprint.minimum_rotated_rectangle.exterior.coords)
    except GEOSException as exc:
        log.warning("Invalid stair flight footprint for #%s: %s", flight.id(), exc)
        return None
    edges = np.diff(rectangle, axis=0)
    lengths = np.linalg.norm(edges, axis=1)
    long_side = int(np.argmax(lengths))
    z = vertices[:, 2]
    return _LandingFlight(
        flight.GlobalId,
        float(z.min()),
        float(z.max()),
        np.asarray(footprint.centroid.coords[0]),
        edges[long_side] / lengths[long_side],
    )


def _straight_landing_pair(flights: list[_LandingFlight], level: float) -> tuple[np.ndarray, str, str] | None:
    # shortcut: geometry-based pairing, upgrade when flights and landings have IfcRelConnects links.
    lower_flights = [
        flight for flight in flights if not _greater(abs(flight.top - level), LANDING_LEVEL_TOLERANCE_M)
    ]
    upper_flights = [
        flight for flight in flights if not _greater(abs(flight.bottom - level), LANDING_LEVEL_TOLERANCE_M)
    ]
    for lower in lower_flights:
        for upper in upper_flights:
            if lower is upper:
                continue
            offset = upper.centroid - lower.centroid
            distance = float(np.linalg.norm(offset))
            if distance == 0:
                continue
            direction = offset / distance
            if all(
                not _greater(LANDING_AXIS_COSINE, abs(float(flight.axis @ direction)))
                for flight in (lower, upper)
            ):
                return direction, lower.guid, upper.guid
    return None


def _landing_stair_parts(landing: entity_instance) -> list[entity_instance] | None:
    if landing.PredefinedType != "LANDING":
        return None
    stair = next(
        (
            rel.RelatingObject
            for rel in landing.Decomposes
            if rel.is_a("IfcRelAggregates") and rel.RelatingObject.is_a("IfcStair")
        ),
        None,
    )
    if stair is None:
        return None
    return [
        part
        for rel in stair.IsDecomposedBy
        if rel.is_a("IfcRelAggregates")
        for part in rel.RelatedObjects
        if part.is_a("IfcStairFlight")
    ]


def _landing_length(landing: entity_instance) -> CheckResult:
    parts = _landing_stair_parts(landing)
    if parts is None:
        return NOT_APPLICABLE
    clause = "5.3.16"
    expected = f"Intermediate landing length ≥ {LANDING_MIN_LENGTH_M:.2f} m"
    missing = _result(
        CheckStatus.INSUFFICIENT_DATA,
        clause,
        "landing:geometry_unknown",
        expected,
        "Provide evaluable landing and stair flight bodies and a valid project length unit.",
    )
    model = landing.file
    unit = get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
    mesh = _landing_mesh(landing) if _scaled(1, unit, "LENGTHUNIT") is not None else None
    sides = _footprint_sides(mesh[0][:, :2]) if mesh is not None else None
    if mesh is None or sides is None or min(sides) <= 0:
        return missing
    vertices, _ = mesh
    flights: list[_LandingFlight] = []
    for part in parts:
        flight = _landing_flight(part)
        if flight is None:
            return missing
        flights.append(flight)
    pair = _straight_landing_pair(flights, float(vertices[:, 2].max()))
    if pair is None:
        return NOT_APPLICABLE
    direction, lower, upper = pair
    length = float(np.ptp(vertices[:, :2] @ direction))
    if not _greater(LANDING_MIN_LENGTH_M - LANDING_LENGTH_TOLERANCE_M, length):
        return PASS
    return _result(
        CheckStatus.FAIL,
        clause,
        "landing:length",
        expected,
        f"The landing between flights {lower} and {upper} is shorter than the minimum along the run.",
        actual=f"{length:.3f} m",
        source="world-coordinate landing and flight footprints",
    )


FIRE_RULES = (
    Rule(
        _meta(
            "KZ-FIRE-001",
            "Evacuation exit clear width (0.90 m floor)",
            "5.2.2",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearWidth or IfcDoor.OverallWidth"),
        ),
        _exit_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-002",
            "Evacuation exit height",
            "5.2.1, 5.2.3",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearHeight or IfcDoor.OverallHeight"),
        ),
        _exit_height,
    ),
    Rule(
        _meta(
            "KZ-FIRE-003",
            "Stair tread screening for evacuation",
            "5.3.11",
            ("IfcStairFlight",),
            ("TreadLength",),
        ),
        _stair_check(
            "TreadLength",
            "5.3.11",
            "tread",
            f"Tread > {TREAD_MIN_M:g} m on evacuation stairs",
            lambda v: _greater(v, TREAD_MIN_M),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-004",
            "Stair riser screening for evacuation",
            "5.3.12",
            ("IfcStairFlight",),
            ("RiserHeight",),
        ),
        _stair_check(
            "RiserHeight",
            "5.3.12",
            "riser",
            f"Riser ≤ {RISER_MAX_M:g} m on evacuation stairs",
            lambda v: not _greater(v, RISER_MAX_M),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-005",
            "Stair flight width screening for evacuation",
            "5.3.9",
            ("IfcStairFlight",),
            ("Body geometry", "NumberOfTreads", "TreadLength"),
        ),
        _base_stair_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-006",
            "Stair headroom screening for evacuation",
            "5.3.17",
            ("IfcStairFlight",),
            ("Headroom",),
        ),
        _stair_check(
            "Headroom",
            "5.3.17",
            "headroom",
            f"Headroom ≥ {HEADROOM_MIN_M:g} m above evacuation stairs",
            lambda v: not _greater(HEADROOM_MIN_M, v),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-007",
            "Evacuation exit clear width (1.2 m occupancy case)",
            "5.2.2",
            ("IfcDoor",),
            (
                f"{DOOR_PSET}.FireExit",
                "IfcRelSpaceBoundary relating an IfcSpace to the door",
                f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                "ClearWidth or IfcDoor.OverallWidth",
            ),
        ),
        _occupancy_exit_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-008",
            "Stair flight width 1.35 m (storey occupancy over 200)",
            "5.3.9",
            ("IfcStairFlight",),
            (
                "IfcBuildingStorey.Elevation",
                "IfcRelAggregates decomposing storeys into IfcSpace",
                f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                "Body geometry",
                "NumberOfTreads",
                "TreadLength",
            ),
        ),
        _occupancy_stair_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-009",
            "Evacuation exit spacing within a room or corridor",
            "5.2.9",
            ("IfcSpace",),
            (
                "IfcRelSpaceBoundary relating the space to each IfcDoor",
                f"{DOOR_PSET}.FireExit",
                "Space footprint geometry",
                "Door placements and project length unit",
            ),
        ),
        _exit_spacing,
    ),
    Rule(
        _meta(
            "KZ-FIRE-010",
            "Evacuation flight width by functional class",
            "5.3.9",
            ("IfcStairFlight",),
            (
                FUNCTIONAL_CLASS_PROPERTY,
                "IfcBuildingStorey.Elevation (Ф4.1)",
                "Body geometry",
                "NumberOfTreads",
                "TreadLength",
            ),
        ),
        _class_stair_width,
    ),
    Rule(
        replace(
            _meta(
                "KZ-FIRE-011",
                "Intermediate landing length in a straight stair",
                "5.3.16",
                ("IfcSlab",),
                (
                    "LANDING predefined type",
                    "IfcStair aggregation",
                    "Landing and flight body geometry",
                    "Project length unit",
                ),
            ),
            description=(
                f"Advisory check against {STANDARD} §5.3.16 for intermediate landings in straight runs. "
                "Dog-leg and quarter-turn stairs are not applicable."
            ),
        ),
        _landing_length,
    ),
    Rule(
        _meta(
            "KZ-FIRE-012",
            "Residential corridor section length",
            "Д.5",
            ("IfcSpace",),
            ("IfcSpace.Name, LongName or ObjectType", FUNCTIONAL_CLASS_PROPERTY, "Space footprint geometry"),
        ),
        _residential_corridor_section,
    ),
)
FIRE_RULE_IDS = frozenset(r.meta.id for r in FIRE_RULES)


def run_fire(ifc_path: Path, model_id: int) -> AuditOutput:
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    read_occupancy = cache(partial(_storey_occupancy, model))
    read_buildings = cache(partial(_building_fire_data, model))
    for meta, rule_check in FIRE_RULES:
        check = rule_check
        if rule_check is _occupancy_stair_width:
            check = partial(rule_check, read_occupancy=read_occupancy)
        elif rule_check in (_class_stair_width, _residential_corridor_section):
            check = partial(rule_check, read_buildings=read_buildings)
        tally: Counter = Counter()
        for ifc_class in meta.applies_to:
            for element in model.by_type(ifc_class):
                try:
                    result = check(element)
                except Exception as exc:  # noqa: BLE001 - isolate malformed evidence to this element
                    log.warning("rule %s failed on #%s: %s", meta.id, element.id(), exc)
                    result = _result(
                        CheckStatus.ERROR,
                        meta.source.clause or "",
                        "rule:error",
                        meta.name,
                        "Could not read the IFC measurement.",
                    )
                tally[result.status.value] += 1
                if result.status in REPORTED:
                    findings.append(_finding(model_id, meta, element, result))
        counts[meta.id] = dict(tally) or {CheckStatus.NOT_APPLICABLE.value: 1}
    return AuditOutput(
        tuple(findings), counts, ruleset_version(FIRE_RULES), tuple(r.meta for r in FIRE_RULES)
    )
