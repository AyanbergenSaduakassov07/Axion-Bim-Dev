from __future__ import annotations

import math
from typing import cast

import ifcopenshell.geom
import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.ifcopenshell_wrapper import CURVES_SURFACES_AND_SOLIDS, triangulation_element
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_edges, get_faces, get_vertices
from shapely import area, get_coordinates, get_parts, linestrings, polygonize, polygons, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from .common import log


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


def _landing_mesh(element: entity_instance) -> tuple[np.ndarray, np.ndarray] | None:
    shape = _plan_shape(element)
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry)  # World coordinates are already in metres.
    if len(vertices) < 3 or not np.isfinite(vertices).all():
        return None
    return vertices, get_faces(shape.geometry)
