"""Element volumes and surface areas from tessellated geometry."""

from __future__ import annotations

import logging
import multiprocessing
from collections.abc import Iterable, Mapping
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape

log = logging.getLogger(__name__)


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
    it = ifcopenshell.geom.iterator(
        ifcopenshell.geom.settings(), f, multiprocessing.cpu_count(), include=include
    )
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
