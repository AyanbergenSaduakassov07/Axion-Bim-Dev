"""Beam axis and span from IFC geometry, in metres (P19/R6 C1, L18).

Sources, in order: one explicit straight `Axis` (a single two-point IfcPolyline or IfcIndexedPolyCurve,
3D or Curve2D in the local XY plane, optionally inside an IfcMappedItem), else one direct
IfcExtrudedAreaSolid in a `SweptSolid` `Body`, swept perpendicular to its profile. When both are
present they must agree (parallel, end stations within 1 mm). Quantity `Length`, the placement origin and
mesh bounds are never used. Anything else is SpanUnavailable with the reason.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import ifcopenshell
import numpy as np
from ifcopenshell.util import placement, unit

Point = tuple[float, float, float]
AGREE_M = 0.001  # axis and body end stations must match within this
PARALLEL = 1e-6  # |sin| of the angle between directions treated as parallel
LEVEL_M = 1e-6  # end elevations must match within this for a horizontal beam


@dataclass(frozen=True)
class BeamSpan:
    start_m: Point
    end_m: Point
    span_m: float
    source: Literal["axis", "body_extrusion"]


@dataclass(frozen=True)
class SpanUnavailable:
    reason: str


class _Unavailable(Exception):
    pass


def extract_beam_span(
    ifc: ifcopenshell.file, beam: ifcopenshell.entity_instance
) -> BeamSpan | SpanUnavailable:
    try:
        return _extract(ifc, beam)
    except _Unavailable as e:
        return SpanUnavailable(str(e))


def _extract(ifc: ifcopenshell.file, beam: ifcopenshell.entity_instance) -> BeamSpan:
    scale = _length_scale(ifc)
    if beam.ObjectPlacement is None or beam.Representation is None:
        raise _Unavailable("the beam has no placement or no representation")
    to_world = placement.get_local_placement(beam.ObjectPlacement)
    reps = beam.Representation.Representations
    axes = [r for r in reps if r.RepresentationIdentifier == "Axis"]
    bodies = [r for r in reps if r.RepresentationIdentifier == "Body"]
    if len(axes) > 1:
        raise _Unavailable("more than one Axis representation")
    axis = _axis_points(axes[0]) if axes else None
    body = _body_points(bodies) if len(bodies) == 1 else None
    if axis is None and body is None:
        kinds = ", ".join(sorted({str(r.RepresentationType) for r in bodies})) or "none"
        raise _Unavailable(f"no Axis and no supported Body representation (Body: {kinds})")
    if axis is not None and body is not None:
        _check_agreement(axis, body, scale)
    source: Literal["axis", "body_extrusion"] = "axis" if axis is not None else "body_extrusion"
    points = axis or body
    assert points is not None  # one of them is set, checked above
    start, end = (_world(to_world, p, scale) for p in points)
    if abs(start[2] - end[2]) > LEVEL_M:
        raise _Unavailable("the beam is not horizontal")
    span = float(np.linalg.norm(end - start))
    if span <= 0:
        raise _Unavailable("the beam axis has zero length")
    return BeamSpan(_tuple(start), _tuple(end), span, source)


def _length_scale(ifc: ifcopenshell.file) -> float:
    projects = ifc.by_type("IfcProject")
    units = projects[0].UnitsInContext if projects else None
    if units is None or not any(getattr(u, "UnitType", None) == "LENGTHUNIT" for u in units.Units):
        raise _Unavailable("the file declares no length unit")
    return unit.calculate_unit_scale(ifc)


def _axis_points(rep: ifcopenshell.entity_instance) -> tuple[np.ndarray, np.ndarray]:
    items, transform = rep.Items, np.eye(4)
    if len(items) == 1 and items[0].is_a("IfcMappedItem"):  # Revit IFC4 wraps the Axis in a type map
        transform = placement.get_mappeditem_transformation(items[0])
        if transform is None:  # ifcopenshell maps 3D targets only
            raise _Unavailable("the Axis mapping target is not 3D")
        items = items[0].MappingSource.MappedRepresentation.Items
    if len(items) != 1:
        raise _Unavailable("the Axis is not a single two-point polyline")
    pts = [_point3(c) for c in _two_points(items[0])]
    pts = [(transform @ np.append(p, 1.0))[:3] for p in pts]
    if np.linalg.norm(pts[1] - pts[0]) == 0:
        raise _Unavailable("the Axis has zero length")
    return pts[0], pts[1]


def _two_points(curve: ifcopenshell.entity_instance) -> list[tuple[float, ...]]:
    if curve.is_a("IfcPolyline") and len(curve.Points) == 2:
        return [p.Coordinates for p in curve.Points]
    if curve.is_a("IfcIndexedPolyCurve") and not curve.Segments and len(curve.Points.CoordList) == 2:
        return list(curve.Points.CoordList)
    raise _Unavailable("the Axis is not a single two-point polyline")


def _point3(coords: tuple[float, ...]) -> np.ndarray:
    """A Curve2D Axis lies in the beam's local XY plane (IFC Axis 'Curve2D'), so z = 0."""
    p = np.array(coords, dtype=float)
    if p.shape == (2,):
        return np.append(p, 0.0)
    if p.shape != (3,):
        raise _Unavailable("the Axis is neither 2D nor 3D")
    return p


def _body_points(bodies: list[ifcopenshell.entity_instance]) -> tuple[np.ndarray, np.ndarray] | None:
    rep = bodies[0]
    items = rep.Items
    if rep.RepresentationType != "SweptSolid" or len(items) != 1 or not items[0].is_a("IfcExtrudedAreaSolid"):
        return None
    solid = items[0]
    direction = np.array(solid.ExtrudedDirection.DirectionRatios, dtype=float)
    direction /= np.linalg.norm(direction)
    if np.linalg.norm(np.cross(direction, (0.0, 0.0, 1.0))) > PARALLEL:
        return None  # oblique sweep: the solid's length is not its axis
    frame = placement.get_axis2placement(solid.Position) if solid.Position else np.eye(4)
    start = frame[:3, 3]
    end = (frame @ np.append(direction * solid.Depth, 1.0))[:3]
    return start, end


def _check_agreement(
    axis: tuple[np.ndarray, np.ndarray], body: tuple[np.ndarray, np.ndarray], scale: float
) -> None:
    a_dir, b_dir = (p[1] - p[0] for p in (axis, body))
    b_len = np.linalg.norm(b_dir)
    b_unit = b_dir / b_len
    if np.linalg.norm(np.cross(a_dir / np.linalg.norm(a_dir), b_unit)) > PARALLEL:
        raise _Unavailable("the Axis and Body directions disagree")
    stations = sorted(float(np.dot(p - body[0], b_unit)) for p in axis)  # model units
    if abs(stations[0]) * scale > AGREE_M or abs(stations[1] - b_len) * scale > AGREE_M:
        raise _Unavailable("the Axis and Body end stations disagree")


def _world(to_world: np.ndarray, local: np.ndarray, scale: float) -> np.ndarray:
    return (to_world @ np.append(local, 1.0))[:3] * scale


def _tuple(p: np.ndarray) -> Point:
    return (float(p[0]), float(p[1]), float(p[2]))
