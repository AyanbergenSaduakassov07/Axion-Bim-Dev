from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace

import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_vertices
from shapely import get_coordinates
from shapely.geometry import Polygon

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_mgn import _width

from .common import (
    NOT_APPLICABLE,
    PASS,
    SPACE_OCCUPANCY_PSET,
    _BuildingFireData,
    _containing_building,
    _greater,
    _result,
    _space_occupancies,
)
from .exits import _served_spaces
from .geometry import _footprint_sides, _is_corridor, _plan_shape, _space_footprint

SPACE_QTO = "Qto_SpaceBaseQuantities"
HEIGHT_MIN_M = 2.0
WIDTH_MIN_M = 1.0
OCCUPIED_WIDTH_MIN_M = 1.2
TOLERANCE_M = 0.005


def _orthogonal_arm_width(footprint: Polygon, width: float) -> float:
    simplified = footprint.simplify(1e-6)
    vertices = get_coordinates(simplified.exterior)[:-1]
    if len(vertices) not in (6, 8) or simplified.interiors:
        return width
    edges = np.roll(vertices, -1, axis=0) - vertices
    lengths = np.linalg.norm(edges, axis=1)
    if (lengths <= 0).any():
        return width
    directions = edges / lengths[:, None]
    previous = np.roll(directions, 1, axis=0)
    if (np.abs((previous * directions).sum(axis=1)) > 1e-6).any():
        return width
    turns = previous[:, 0] * directions[:, 1] - previous[:, 1] * directions[:, 0]
    convex = turns > 0 if simplified.exterior.is_ccw else turns < 0
    # An arm ends at an edge between two convex corners, unlike a junction shoulder.
    return float(lengths[convex & np.roll(convex, -1)].min(initial=width))


def _corridor_width(space: entity_instance) -> float | None:
    footprint = _space_footprint(space)
    if footprint is None or footprint.is_empty:
        return None
    sides = _footprint_sides(get_coordinates(footprint))
    if sides is None or not all(math.isfinite(side) and side > 0 for side in sides):
        return None
    # shortcut: footprint envelope and orthogonal arm widths can miss local constrictions,
    # upgrade to medial-axis minimum width when those layouts need screening.
    width = min(*sides, footprint.area / max(sides))
    if width <= 0 or not math.isfinite(width):
        return None
    return _orthogonal_arm_width(footprint, width) if isinstance(footprint, Polygon) else width


def _corridor_height(space: entity_instance) -> tuple[float | None, str]:
    for quantity in ("FinishCeilingHeight", "Height"):
        height, source = _width(space, quantity, SPACE_QTO)
        if height is not None:
            return height, source
    representations = tuple(get_representations_iter(space))
    body = next((rep for rep in representations if rep.RepresentationIdentifier == "Body"), None)
    if body is None:
        body = next(
            (
                rep
                for rep in representations
                if rep.RepresentationIdentifier is None and rep.ContextOfItems.ContextType == "Model"
            ),
            None,
        )
    shape = _plan_shape(space, footprint=body) if body is not None else None
    if shape is not None:
        z = get_vertices(shape.geometry)[:, 2]  # IfcOpenShell geometry is already in metres.
        if len(z) and np.isfinite(z).all():
            height = float(np.ptp(z))
            if height > 0 and math.isfinite(height):
                return height, "IfcSpace body z-extent"
    return None, ""


def _served_occupancy(corridor: entity_instance) -> int | float | None:
    doors = {
        door
        for rel in corridor.BoundedBy
        if (door := rel.RelatedBuildingElement) is not None and door.is_a("IfcDoor")
    }
    rooms = {space for door in doors for space in _served_spaces(door) if not _is_corridor(space)}
    counts = _space_occupancies(rooms)
    # no served room found (no door boundaries) is missing data, not an empty corridor
    return sum(counts.values()) if rooms and len(counts) == len(rooms) else None


def _dimension_failure(width: float, height: float | None, width_min: float) -> CheckResult | None:
    width_deficit = width_min - width
    if height is not None:
        height_deficit = HEIGHT_MIN_M - height
        if height_deficit > width_deficit and _greater(height_deficit, TOLERANCE_M):
            return _result(
                CheckStatus.FAIL,
                "5.3.1",
                "corridor:height",
                f"Clear height ≥ {HEIGHT_MIN_M:.1f} m",
                "Corridor height is below the required minimum.",
                actual=f"{height:.3f} m",
            )
    if _greater(width_deficit, TOLERANCE_M):
        return _result(
            CheckStatus.FAIL,
            "5.3.2",
            "corridor:width",
            f"Clear width ≥ {width_min:.1f} m",
            "Corridor width is below the required minimum.",
            actual=f"{width:.3f} m",
        )
    return None


def _corridor_size(space: entity_instance, *, read_buildings: Callable[[], _BuildingFireData]) -> CheckResult:
    if not _is_corridor(space):
        return NOT_APPLICABLE
    width = _corridor_width(space)
    height, height_source = _corridor_height(space)
    occupancy = _served_occupancy(space)
    building = _containing_building(space)
    classes = read_buildings().get(building, ((), 0))[0] if building is not None else ()
    threshold = 15 if any(cls.startswith("Ф1.") for cls in classes) else 50
    width_min = OCCUPIED_WIDTH_MIN_M if occupancy is not None and occupancy > threshold else WIDTH_MIN_M
    evidence = {
        "width_m": width,
        "height_m": height,
        "required_width_m": width_min,
        "required_height_m": HEIGHT_MIN_M,
        "height_source": height_source,
        "served_occupancy": occupancy,
        "occupancy_threshold": threshold,
    }
    # at 1.2 m the corridor clears both minimums, so occupancy no longer matters
    wide = width is not None and not _greater(OCCUPIED_WIDTH_MIN_M, width)
    result = _size_result(width, height, width_min, occupancy is not None or wide)
    return replace(result, evidence=result.evidence | evidence)


def _size_result(
    width: float | None, height: float | None, width_min: float, has_occupancy: bool
) -> CheckResult:
    occupancy_note = (
        "" if has_occupancy else " The 1.2 m case was not evaluated because served occupancy is unknown."
    )
    height_note = (
        "" if height is not None else " Clear height was not evaluated because its measurement is missing."
    )
    if width is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.3.2",
            "corridor:geometry_unknown",
            "Measurable corridor footprint",
            "Provide corridor footprint geometry." + height_note + occupancy_note,
            missing_inputs=("corridor footprint geometry",),
        )
    failure = _dimension_failure(width, height, width_min)
    if failure is not None:
        return replace(failure, message=failure.message + height_note + occupancy_note)
    if height is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.3.1",
            "corridor:height_unknown",
            "Measurable corridor clear height",
            "Provide a space height quantity or body geometry." + occupancy_note,
            missing_inputs=(f"{SPACE_QTO}.Height", "corridor body geometry"),
        )
    if not has_occupancy:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.3.2",
            "corridor:occupancy_unknown",
            "Occupancy of spaces sharing corridor doors",
            "The corridor clears the 1.0 m minimum." + occupancy_note,
            missing_inputs=(f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",),
        )
    return PASS
