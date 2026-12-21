"""Element volumes and surface areas from tessellated geometry."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import cast

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape
import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.ifcopenshell_wrapper import CURVES_SURFACES_AND_SOLIDS, triangulation_element
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_edges, get_faces, get_vertices
from shapely import area, build_area, linestrings, polygons, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

log = logging.getLogger(__name__)


def worker_threads() -> int:
    """Tessellation threads: the cores this process may use (cgroup/affinity aware), at most 8."""
    cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    return min(cores, 8)


class GeometryVolumes(dict[int, float]):
    """Volumes by STEP id, with companion surface areas from the same tessellation."""

    def __init__(self, volumes: Mapping[int, float], surface_areas: Mapping[int, float]) -> None:
        super().__init__(volumes)
        self.surface_areas = surface_areas


def geometry_volumes(ifc_path: Path, step_ids: Iterable[int] | None = None) -> GeometryVolumes:
    """Return volumes in m³ and surface areas in m² for elements that tessellate."""
    f = ifcopenshell.open(str(ifc_path))
    include = [f.by_id(i) for i in step_ids] if step_ids is not None else f.by_type("IfcElement")
    if not include:
        return GeometryVolumes({}, {})
    it = ifcopenshell.geom.iterator(ifcopenshell.geom.settings(), f, worker_threads(), include=include)
    volumes: dict[int, float] = {}
    areas: dict[int, float] = {}
    if not it.initialize():
        log.warning("geometry: nothing tessellated in %s", Path(ifc_path).name)
        return GeometryVolumes(volumes, areas)
    while True:
        shape = it.get()
        geometry = shape.geometry
        volumes[shape.id] = ifcopenshell.util.shape.get_volume(geometry)
        areas[shape.id] = ifcopenshell.util.shape.get_area(geometry)
        if not it.next():
            break
    log.info("geometry: %d/%d elements from %s", len(volumes), len(include), Path(ifc_path).name)
    return GeometryVolumes(volumes, areas)


def plan_shape(
    element: entity_instance,
    *,
    footprint: entity_instance | None = None,
    settings: ifcopenshell.geom.settings | None = None,
) -> triangulation_element | None:
    if element.Representation is None:
        return None
    if settings is None:
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        if footprint is not None:
            settings.set("dimensionality", CURVES_SURFACES_AND_SOLIDS)
    try:
        return cast(triangulation_element, ifcopenshell.geom.create_shape(settings, element, footprint))
    except RuntimeError as e:  # no evaluable body: report missing data, not an error
        log.warning("No %s geometry for #%s: %s", element.is_a(), element.id(), e)
        return None


def space_footprint(space: entity_instance) -> BaseGeometry | None:
    representation = next(
        (rep for rep in get_representations_iter(space) if rep.RepresentationIdentifier == "FootPrint"), None
    )
    shape = plan_shape(space, footprint=representation)
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry, is_2d=True)  # Geometry is already in metres.
    return plan_projection(space, shape, vertices, curves=representation is not None)


def plan_projection(
    element: entity_instance,
    shape: triangulation_element,
    vertices: np.ndarray,
    *,
    curves: bool = False,
) -> BaseGeometry | None:
    """Union XY triangles in metres, with optional closed footprint curves."""
    if not np.isfinite(vertices).all():
        return None
    try:
        triangles = polygons(vertices[get_faces(shape.geometry)])
        surfaces = triangles[area(triangles) > 0]
        if not len(surfaces) and curves:
            return build_area(union_all(linestrings(vertices[get_edges(shape.geometry)])))
        return union_all(surfaces)
    except GEOSException as exc:
        log.warning("Invalid plan projection for #%s: %s", element.id(), exc)
        return None
