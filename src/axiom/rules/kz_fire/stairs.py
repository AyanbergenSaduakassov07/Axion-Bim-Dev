from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

import ifcopenshell
import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import get_project_unit
from shapely import area, polygons, union_all
from shapely.errors import GEOSException

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_mgn import _width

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
from .geometry import _footprint_sides, _landing_mesh, _plan_points

TREAD_MIN_M = 0.25  # §5.3.11, strictly "более 0,25 м"
RISER_MAX_M = 0.22  # §5.3.12, "не более 0,22 м"
STAIR_MIN_WIDTH_M = (
    0.9  # §5.3.9 "для всех остальных случаев"; 0.7 m single workplaces, 1.35/1.8 m by occupancy or class
)
OCCUPANCY_STAIR_MIN_WIDTH_M = 1.35
CLASS_F11_MIN_WIDTH_M = 1.35
CLASS_F41_MIN_WIDTH_M = 1.80
STOREY_OCCUPANCY_LIMIT = 200
HEADROOM_MIN_M = 2.2  # §5.3.17, read as the flight's clear headroom
STAIR_PSET = "Pset_StairFlightCommon"
CURVED_FLIGHTS = frozenset({"CURVED", "SPIRAL", "WINDER"})
LANDING_MIN_LENGTH_M = 1.0
LANDING_LENGTH_TOLERANCE_M = 0.005
LANDING_LEVEL_TOLERANCE_M = 0.05
LANDING_AXIS_COSINE = math.cos(math.radians(10))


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
                missing_inputs=(f"{STAIR_PSET}.{attribute}",),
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
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            clause,
            "stair:width_unknown",
            expected,
            missing,
            missing_inputs=(missing,),
        )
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
        evidence["missing_inputs"] = [
            "IfcBuildingStorey.Elevation",
            f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
        ]
        message = f"Provide storey elevations and {SPACE_OCCUPANCY_PSET}.OccupancyNumber for counted spaces."
    elif storey.issue_key == "stair:occupancy_partial":
        key = storey.issue_key
        evidence["missing_inputs"] = [f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber"]
        message = f"Complete the missing {SPACE_OCCUPANCY_PSET}.OccupancyNumber data on {storey.name}."
    elif width is None:
        key = "stair:width_unknown"
        evidence["missing_inputs"] = [missing]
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
    evidence: dict[str, str | int | float | list[str]] = {"clause": clause}
    if storeys is None:
        return CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "stair:storeys_unknown",
            "Above-ground storey count",
            message=message + "Provide storey elevations and a valid project length unit for class Ф4.1.",
            evidence={
                **evidence,
                "functional_class": "Ф4.1",
                "missing_inputs": ["IfcBuildingStorey.Elevation", "project length unit"],
            },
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
        evidence["missing_inputs"] = [missing]
        message += missing
    else:
        evidence["width_m"] = width
        if not _greater(minimum, width):
            return replace(PASS, message=message.rstrip(), evidence=evidence)
        status, key, actual = CheckStatus.FAIL, "stair:class_width", f"{width:g} m"
        message += "The flight is narrower than the minimum. Confirm that it serves evacuation."
    return CheckResult(status, key, expected, actual, message, evidence)


class _LandingFlight(NamedTuple):
    guid: str
    bottom: float
    top: float
    centroid: np.ndarray
    axis: np.ndarray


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
        missing_inputs=("landing and stair flight geometry", "project length unit"),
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
