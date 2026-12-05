"""Hard and clearance clashes between IFC element bodies in world metres."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from math import isclose

import ifcopenshell
import ifcopenshell.geom
import numpy as np
from ifcopenshell.ifcopenshell_wrapper import clash as TreeClash
from ifcopenshell.ifcopenshell_wrapper import triangulation_element
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_vertices
from numpy.typing import NDArray


@dataclass(frozen=True)
class Clash:
    a: str
    b: str
    depth_m: float
    point: tuple[float, float, float]
    inflated_by_m: float = 0.0  # insulation thickness added to the bodies, when the model records it
    insulation: str = "none"  # applied | unknown (an insulatable element has no data) | none


@dataclass(frozen=True)
class Clearance:
    a: str
    b: str
    distance_m: float
    point: tuple[float, float, float]


Engine = Callable[[ifcopenshell.file, ifcopenshell.file, float], list[Clash]]
OnSkip = Callable[[ifcopenshell.entity_instance, str], None]
MAX_CLEARANCE_M = 2.0  # maintenance zones; the hard-clash tolerance stays 0-0.5 m
Classes = tuple[str, ...] | None  # IFC classes (subtypes included); None or empty means every element
log = logging.getLogger(__name__)


Mesh = tuple[ifcopenshell.entity_instance, triangulation_element]
_CacheEntry = tuple[ifcopenshell.file, list[Mesh], list[tuple[ifcopenshell.entity_instance, str]]]
_mesh_cache: ContextVar[dict[int, _CacheEntry] | None] = ContextVar("clash_mesh_cache", default=None)


@contextmanager
def mesh_cache() -> Iterator[None]:
    """Tessellate each model once for every check inside the block (a 7-model run re-meshed it per pair)."""
    token = _mesh_cache.set({})
    try:
        yield
    finally:
        _mesh_cache.reset(token)


def _meshes(model: ifcopenshell.file, on_skip: OnSkip | None = None) -> Iterator[Mesh]:
    cache = _mesh_cache.get()
    if cache is None:
        yield from _tessellate(model, on_skip)
        return
    entry = cache.get(id(model))
    if entry is None or entry[0] is not model:
        skips: list[tuple[ifcopenshell.entity_instance, str]] = []
        shapes = list(_tessellate(model, lambda element, reason: skips.append((element, reason))))
        entry = cache[id(model)] = (model, shapes, skips)
    if on_skip is not None:
        for element, reason in entry[2]:
            on_skip(element, reason)
    yield from entry[1]


def _tessellate(model: ifcopenshell.file, on_skip: OnSkip | None) -> Iterator[Mesh]:
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    kernel = ifcopenshell.geom.kernel(settings, model)
    for element in model.by_type("IfcElement"):
        if element.is_a("IfcOpeningElement"):
            continue
        # shortcut: use the first Body representation, add view selection if multiple Bodies are needed
        body = next(
            (
                rep
                for rep in get_representations_iter(element)
                if (rep.RepresentationIdentifier or rep.ContextOfItems.ContextIdentifier) == "Body"
            ),
            None,
        )
        if body is None:
            continue
        try:
            shape = kernel.create_shape(element, repr=body)
        except (
            RuntimeError
        ) as e:  # one bad shape (real exports: curve-only GeometricSet) must not sink the run
            reason = str(e)[:200]
            log.warning("clash: skipped %s %s: %s", element.is_a(), element.GlobalId, reason)
            if on_skip is not None:
                on_skip(element, reason)
            continue
        yield element, shape


def _check_tolerance(tolerance_m: float) -> None:
    if not 0 <= tolerance_m <= 0.5:
        raise ValueError("Clash tolerance must be between 0 and 0.5 metres")


def _over_tolerance(depth: float, tolerance: float) -> bool:
    return depth > tolerance and not isclose(depth, tolerance, rel_tol=0.0, abs_tol=1e-12)


def _unique_clashes(hits: Iterable[Clash]) -> list[Clash]:
    pairs: dict[tuple[str, str], Clash] = {}
    for hit in hits:
        key = (hit.a, hit.b)
        previous = pairs.get(key)
        if previous is None or (hit.depth_m, hit.point) > (previous.depth_m, previous.point):
            pairs[key] = hit
    return [pairs[key] for key in sorted(pairs)]


def _tree_elements(
    tree: ifcopenshell.geom.tree, model: ifcopenshell.file, on_skip: OnSkip | None
) -> list[ifcopenshell.entity_instance]:
    elements = []
    for element, mesh in _meshes(model, on_skip):
        tree.add_element(mesh)
        elements.append(element)
    return elements


def _select(elements: list[ifcopenshell.entity_instance], classes: Classes) -> list:
    if not classes:
        return elements
    return [e for e in elements if any(e.is_a(c) for c in classes)]


def _sides(
    tree: ifcopenshell.geom.tree,
    models: tuple[ifcopenshell.file, ifcopenshell.file],
    classes: tuple[Classes, Classes],
    skips: tuple[OnSkip | None, OnSkip | None],
) -> tuple[list[ifcopenshell.entity_instance], list[ifcopenshell.entity_instance]]:
    """Both sides of a run; inside one model they are two class selections of the same elements."""
    first = _tree_elements(tree, models[0], skips[0])
    second = first if models[0] is models[1] else _tree_elements(tree, models[1], skips[1])
    return _select(first, classes[0]), _select(second, classes[1])


def _hit_guids(hit: TreeClash, left: ifcopenshell.file, preserve_sides: bool) -> tuple[str, str]:
    a, b = hit.a.get_argument(0), hit.b.get_argument(0)
    if preserve_sides:
        # The BVH may reverse the operands, and GlobalIds can repeat across models.
        return (a, b) if hit.a.file == left else (b, a)
    return (a, b) if a <= b else (b, a)


def clash_tree(
    a: ifcopenshell.file,
    b: ifcopenshell.file,
    tolerance_m: float,
    *,
    preserve_sides: bool = False,
    on_skip_a: OnSkip | None = None,
    on_skip_b: OnSkip | None = None,
    a_classes: Classes = None,
    b_classes: Classes = None,
) -> list[Clash]:
    """Measure protrusion or pierce depth with IfcOpenShell's triangle BVH."""
    _check_tolerance(tolerance_m)
    tree = ifcopenshell.geom.tree(backend="opencascade.trianglebvh")
    left, right = _sides(tree, (a, b), (a_classes, b_classes), (on_skip_a, on_skip_b))
    if not left or not right:
        return []
    hits = []
    for hit in tree.clash_intersection_many(left, right, tolerance=tolerance_m, check_all=True):
        if (a is b and hit.a.id() == hit.b.id()) or not _over_tolerance(hit.distance, tolerance_m):
            continue
        first, second = _hit_guids(hit, a, preserve_sides)
        x, y, z = hit.p1
        hits.append(Clash(first, second, hit.distance, (x, y, z)))
    return _unique_clashes(hits)


def check_clearance(clearance_m: float | None) -> float:
    if clearance_m is None or not 0 < clearance_m <= MAX_CLEARANCE_M:
        raise ValueError(f"clash clearance must be greater than 0 and at most {MAX_CLEARANCE_M} m")
    return clearance_m


def clash_clearance(
    a: ifcopenshell.file,
    b: ifcopenshell.file,
    clearance_m: float,
    *,
    preserve_sides: bool = False,
    on_skip_a: OnSkip | None = None,
    on_skip_b: OnSkip | None = None,
    a_classes: Classes = None,
    b_classes: Classes = None,
) -> list[Clearance]:
    """Measure gaps between bodies, with zero for touching or overlapping bodies."""
    check_clearance(clearance_m)
    tree = ifcopenshell.geom.tree(backend="opencascade.trianglebvh")
    left, right = _sides(tree, (a, b), (a_classes, b_classes), (on_skip_a, on_skip_b))
    if not left or not right:
        return []

    # The clearance query measures surface gaps, so separately check touching and containment.
    batches = (
        (tree.clash_clearance_many(left, right, clearance=clearance_m, check_all=True), False),
        (tree.clash_collision_many(left, right, allow_touching=True), True),
        (tree.clash_intersection_many(left, right, tolerance=0, check_all=True), True),
    )
    pairs: dict[tuple[str, str], Clearance] = {}
    for hits, contact in batches:
        for hit in hits:
            if a is b and hit.a.id() == hit.b.id():
                continue
            distance = 0.0 if contact else hit.distance
            if not 0 <= distance < clearance_m:
                continue
            first, second = _hit_guids(hit, a, preserve_sides)
            x, y, z = hit.p1
            point = (x, y, z)
            key = (first, second)
            previous = pairs.get(key)
            if previous is None or (distance, point) < (previous.distance_m, previous.point):
                pairs[key] = Clearance(first, second, distance, point)
    return [pairs[key] for key in sorted(pairs)]


def _boxes(model: ifcopenshell.file) -> tuple[list[str], NDArray[np.float64], NDArray[np.float64]]:
    guids = []
    lower = []
    upper = []
    for element, mesh in _meshes(model):
        vertices = get_vertices(mesh.geometry)
        if vertices.size:
            guids.append(element.GlobalId)
            lower.append(vertices.min(axis=0))
            upper.append(vertices.max(axis=0))
    return guids, np.asarray(lower).reshape(-1, 3), np.asarray(upper).reshape(-1, 3)


def clash_aabb(a: ifcopenshell.file, b: ifcopenshell.file, tolerance_m: float) -> list[Clash]:
    """Measure overlap of axis-aligned world-space bounding boxes."""
    _check_tolerance(tolerance_m)
    left = _boxes(a)
    right = left if a is b else _boxes(b)
    left_guids, left_lower, left_upper = left
    right_guids, right_lower, right_upper = right
    hits = []
    for i, guid in enumerate(left_guids):
        start = i + 1 if a is b else 0
        lower = np.maximum(left_lower[i], right_lower[start:])
        upper = np.minimum(left_upper[i], right_upper[start:])
        depths = (upper - lower).min(axis=1)
        for j in np.flatnonzero(depths > tolerance_m):
            depth = float(depths[j])
            if _over_tolerance(depth, tolerance_m):
                first, second = sorted((guid, right_guids[start + j]))
                x, y, z = ((upper[j] + lower[j]) / 2).tolist()
                hits.append(Clash(first, second, depth, (x, y, z)))
    return _unique_clashes(hits)


ENGINES: dict[str, Engine] = {"ifcopenshell-tree": clash_tree, "aabb": clash_aabb}
