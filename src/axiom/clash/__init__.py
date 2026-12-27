"""Hard and clearance clashes between IFC element bodies in world metres."""

from __future__ import annotations

import logging
import os
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cache
from itertools import chain
from math import isclose
from typing import NamedTuple

import ifcopenshell
import ifcopenshell.geom
import numpy as np
from ifcopenshell.ifcopenshell_wrapper import clash as TreeClash
from ifcopenshell.ifcopenshell_wrapper import triangulation_element
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_faces, get_vertices
from numpy.typing import NDArray


@dataclass(frozen=True)
class Clash:
    a: str
    b: str
    depth_m: float
    point: tuple[float, float, float]
    inflated_by_m: float = 0.0  # insulation thickness added to the bodies, when the model records it
    insulation: str = "none"  # applied | unknown (an insulatable element has no data) | none
    reason: str | None = None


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
Meshes = dict[ifcopenshell.entity_instance, triangulation_element]
_CacheEntry = tuple[ifcopenshell.file, list[Mesh], list[tuple[ifcopenshell.entity_instance, str]]]
_mesh_cache: ContextVar[dict[int, _CacheEntry] | None] = ContextVar("clash_mesh_cache", default=None)


@contextmanager
def mesh_cache() -> Iterator[dict[int, _CacheEntry]]:
    """Reuse each model's tessellation while it remains in the cache."""
    entries = _mesh_cache.get()
    if entries is not None:
        yield entries
        return
    entries = {}
    token = _mesh_cache.set(entries)
    try:
        yield entries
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


def _body_representations(
    model: ifcopenshell.file, on_skip: OnSkip | None = None
) -> Iterator[tuple[ifcopenshell.entity_instance, ifcopenshell.entity_instance]]:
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
        if body is not None:
            yield element, body
        # Assemblies carry their geometry on the parts; a virtual element has none to clash.
        elif (
            on_skip is not None
            and element.Representation is not None
            and not element.IsDecomposedBy
            and not element.is_a("IfcVirtualElement")
        ):
            on_skip(element, "no Body representation")


def _iterated_bodies(
    model: ifcopenshell.file,
    bodies: dict[int, tuple[ifcopenshell.entity_instance, ifcopenshell.entity_instance]],
) -> dict[int, triangulation_element]:
    candidates = [
        (element, context.id()) for element, body in bodies.values() if (context := body.ContextOfItems)
    ]
    if not candidates:
        return {}
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    settings.set("context-ids", sorted({context_id for _, context_id in candidates}))
    shapes = {}
    try:
        iterator = ifcopenshell.geom.iterator(
            settings, model, min(6, os.cpu_count() or 1), include=[element for element, _ in candidates]
        )
        for shape in iterator:
            if shape.id not in bodies:
                continue
            geometry = shape.geometry
            # A context can contain several representations. Only accept the selected Body.
            if geometry.id.partition("-")[0] == str(bodies[shape.id][1].id()) and geometry.faces_buffer:
                shapes.setdefault(shape.id, shape)
    except RuntimeError as e:
        log.warning("clash: geometry iterator failed: %s", e)
    return shapes


def _tessellate(model: ifcopenshell.file, on_skip: OnSkip | None) -> Iterator[Mesh]:
    bodies = {element.id(): (element, body) for element, body in _body_representations(model, on_skip)}
    if not bodies:
        return
    shapes = _iterated_bodies(model, bodies)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    kernel = ifcopenshell.geom.kernel(settings, model)
    for element_id, (element, body) in bodies.items():
        if (shape := shapes.get(element_id)) is not None:
            yield element, shape
            continue
        # Reproduce the kernel's result and diagnostic when the iterator omits a Body.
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


def _triangle_tree() -> ifcopenshell.geom.tree:
    tree = ifcopenshell.geom.tree(backend="opencascade.trianglebvh")
    tree.thisown = True  # IfcOpenShell 0.9.0.post1 disowns the shared SWIG pointer during construction.
    return tree


def _tree_meshes(tree: ifcopenshell.geom.tree, model: ifcopenshell.file, on_skip: OnSkip | None) -> Meshes:
    meshes = {}
    for element, mesh in _meshes(model, on_skip):
        tree.add_element(mesh)
        meshes[element] = mesh
    return meshes


def _select(meshes: Meshes, classes: Classes) -> Meshes:
    return {e: mesh for e, mesh in meshes.items() if any(e.is_a(c) for c in classes)} if classes else meshes


def _sides(
    tree: ifcopenshell.geom.tree,
    models: tuple[ifcopenshell.file, ifcopenshell.file],
    classes: tuple[Classes, Classes],
    skips: tuple[OnSkip | None, OnSkip | None],
) -> tuple[Meshes, Meshes]:
    """Both sides of a run; inside one model they are two class selections of the same elements."""
    first = _tree_meshes(tree, models[0], skips[0])
    second = first if models[0] is models[1] else _tree_meshes(tree, models[1], skips[1])
    return _select(first, classes[0]), _select(second, classes[1])


def _hit_guids(hit: TreeClash, left: ifcopenshell.file, preserve_sides: bool) -> tuple[str, str]:
    a, b = hit.a.get_argument(0), hit.b.get_argument(0)
    if preserve_sides:
        # The BVH may reverse the operands, and GlobalIds can repeat across models.
        return (a, b) if hit.a.file == left else (b, a)
    return (a, b) if a <= b else (b, a)


_DUPLICATE_OFFSET_M = 0.002 + 1e-9  # allow rounding at the 2 mm cutoff
_Bounds = tuple[ifcopenshell.entity_instance, NDArray[np.float64], NDArray[np.float64]]
_VOLUME_REL_TOLERANCE = 1e-6
_AREA_REL_TOLERANCE = 1e-6
_MOMENT_REL_TOLERANCE = 1e-6


class _Solid(NamedTuple):
    volume: float
    normals: NDArray[np.float64]
    fills_bounds: bool
    area: float
    centroid: NDArray[np.float64]
    second_moment: NDArray[np.float64]
    length: float


def _bounds(meshes: Meshes) -> Iterator[_Bounds]:
    for element, mesh in meshes.items():
        vertices = get_vertices(mesh.geometry)
        if vertices.size:
            lower, upper = vertices.min(axis=0), vertices.max(axis=0)
            if np.isfinite(lower).all() and np.isfinite(upper).all():
                yield element, lower, upper


def _solid(mesh: triangulation_element) -> _Solid | None:
    geometry = mesh.geometry
    faces = get_faces(geometry)
    if not faces.size:
        return None
    vertices = get_vertices(geometry)
    vertices = vertices - vertices.min(axis=0)
    _, indices = np.unique(vertices.round(6), axis=0, return_inverse=True)
    welded_faces = np.sort(indices[faces], axis=1)
    edges = np.concatenate((welded_faces[:, [0, 1]], welded_faces[:, [1, 2]], welded_faces[:, [0, 2]]))
    if not np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2):
        return None

    triangles = vertices[faces]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    tetra_volumes = np.einsum("ij,ij->i", triangles[:, 0], normals) / 6
    signed_volume = float(tetra_volumes.sum())
    volume = abs(signed_volume)
    if volume == 0 or not np.isfinite(volume):
        return None

    # Integrate x and xxᵀ over each tetrahedron with vertices (0, a, b, c).
    weights = tetra_volumes / signed_volume
    triangle_sums = triangles.sum(axis=1)
    centroid = (weights @ triangle_sums) / 4
    raw_moment = (
        np.einsum("n,ni,nj->ij", weights, triangle_sums, triangle_sums)
        + np.einsum("n,nki,nkj->ij", weights, triangles, triangles)
    ) / 20
    central_moment = volume * (raw_moment - np.outer(centroid, centroid))
    area = float(np.linalg.norm(normals, axis=1).sum()) / 2
    extents = vertices.max(axis=0)
    fills_bounds = isclose(volume, float(extents.prod()), rel_tol=_VOLUME_REL_TOLERANCE)
    return _Solid(
        volume,
        normals,
        fills_bounds,
        area,
        centroid,
        central_moment[np.triu_indices(3)],
        float(extents.max()),
    )


def _same_occupied_solid(first: _Solid, second: _Solid, offset: NDArray[np.float64]) -> bool:
    # The surface swept by the shift bounds how much solid volume can cease to overlap.
    swept_volume = float(np.abs(first.normals @ offset).sum()) / 4
    if min(first.volume, second.volume) <= swept_volume or not isclose(
        first.volume, second.volume, rel_tol=_VOLUME_REL_TOLERANCE
    ):
        return False
    if first.fills_bounds and second.fills_bounds:
        return True
    if not isclose(first.area, second.area, rel_tol=_AREA_REL_TOLERANCE):
        return False
    centroid_delta = second.centroid - first.centroid + offset
    moment_scale = max(first.volume, second.volume) * max(first.length, second.length) ** 2
    # shortcut: distinct surfaces can share invariants, compare boundaries if exact equivalence is needed.
    return bool(
        np.all(np.abs(centroid_delta) <= _DUPLICATE_OFFSET_M)
        and np.all(np.abs(first.second_moment - second.second_moment) <= _MOMENT_REL_TOLERANCE * moment_scale)
    )


def _duplicate_hits(
    left: Meshes, right: Meshes, tolerance_m: float, *, same_model: bool, preserve_sides: bool
) -> Iterator[Clash]:
    right_bounds = sorted(_bounds(right), key=lambda bounds: bounds[1][0])
    starts = [lower[0] for _, lower, _ in right_bounds]
    solid = cache(_solid)
    for a, lower, upper in _bounds(left):
        start = bisect_left(starts, lower[0] - _DUPLICATE_OFFSET_M)
        end = bisect_right(starts, lower[0] + _DUPLICATE_OFFSET_M)
        for b, other_lower, other_upper in right_bounds[start:end]:
            if same_model and a.id() == b.id():
                continue
            if np.any(np.abs(other_lower - lower) > _DUPLICATE_OFFSET_M):
                continue
            if np.any(np.abs(other_upper - upper) > _DUPLICATE_OFFSET_M):
                continue
            overlap_lower = np.maximum(lower, other_lower)
            overlap_upper = np.minimum(upper, other_upper)
            depth = float((overlap_upper - overlap_lower).min())
            if not _over_tolerance(depth, tolerance_m):
                continue
            first, second = solid(left[a]), solid(right[b])
            if (
                first is None
                or second is None
                or not _same_occupied_solid(first, second, other_lower - lower)
            ):
                continue
            guid_a, guid_b = a.GlobalId, b.GlobalId
            if not preserve_sides and guid_b < guid_a:
                guid_a, guid_b = guid_b, guid_a
            x, y, z = (overlap_lower + (overlap_upper - overlap_lower) / 2).tolist()
            yield Clash(guid_a, guid_b, depth, (x, y, z), reason="coincident duplicate")


# A generic direction keeps parity rays off mesh edges and the axis-aligned faces of typical members.
_RAY = np.array([0.4367, 0.6239, 0.6481]) / np.linalg.norm([0.4367, 0.6239, 0.6481])
_RAY_EPS = 1e-12


def _inside(mesh: triangulation_element, point: NDArray[np.float64]) -> bool:
    """Ray parity point-in-solid test (Moller-Trumbore against every triangle)."""
    triangles = get_vertices(mesh.geometry)[get_faces(mesh.geometry)]
    e1, e2 = triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    p = np.cross(_RAY, e2)
    det = np.einsum("ij,ij->i", e1, p)
    usable = np.abs(det) > _RAY_EPS
    inv = np.where(usable, 1.0 / np.where(usable, det, 1.0), 0.0)
    s = point - triangles[:, 0]
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ _RAY) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    crossings = usable & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > _RAY_EPS)
    return bool(np.count_nonzero(crossings) % 2)


def _nested_pairs(outer: list[_Bounds], inner: list[_Bounds]) -> Iterator[tuple[_Bounds, _Bounds]]:
    """Pairs whose inner bounds lie within the outer bounds (2 mm slack)."""
    if not inner:
        return
    ordered = sorted(inner, key=lambda bounds: bounds[1][0])
    starts = [lower[0] for _, lower, _ in ordered]
    lowers = np.asarray([lower for _, lower, _ in ordered])
    uppers = np.asarray([upper for _, _, upper in ordered])
    for big in outer:
        _, lower, upper = big
        lower = lower - _DUPLICATE_OFFSET_M
        upper = upper + _DUPLICATE_OFFSET_M
        start = bisect_left(starts, lower[0])
        end = bisect_right(starts, upper[0])
        contained = (lowers[start:end] >= lower).all(axis=1) & (uppers[start:end] <= upper).all(axis=1)
        for index in np.flatnonzero(contained):
            yield big, ordered[start + index]


def _nested_hits(
    left: Meshes,
    right: Meshes,
    tolerance_m: float,
    found: set[tuple[str, str]],
    *,
    same_model: bool,
    preserve_sides: bool,
) -> Iterator[Clash]:
    """Solids nested with shared caps or faces have no crossing triangles, so the BVH misses them."""
    left_bounds, right_bounds = list(_bounds(left)), list(_bounds(right))
    candidates = chain(
        _nested_pairs(left_bounds, right_bounds),
        ((a, b) for b, a in _nested_pairs(right_bounds, left_bounds)),
    )
    solid = cache(_solid)
    for (a, lower, upper), (b, other_lower, other_upper) in candidates:
        if same_model and a.id() == b.id():
            continue
        guid_a, guid_b = a.GlobalId, b.GlobalId
        if not preserve_sides and guid_b < guid_a:
            guid_a, guid_b = guid_b, guid_a
        if (guid_a, guid_b) in found:
            continue
        overlap_lower, overlap_upper = np.maximum(lower, other_lower), np.minimum(upper, other_upper)
        depth = float((overlap_upper - overlap_lower).min())
        if not _over_tolerance(depth, tolerance_m):
            continue
        first, second = solid(left[a]), solid(right[b])
        if first is None or second is None:
            continue
        # shortcut: a centroid outside its own solid (U-shapes) misses the pair;
        # sample more interior points if that shows up.
        centroids = (first.centroid + lower, second.centroid + other_lower)
        if not any(_inside(left[a], c) and _inside(right[b], c) for c in centroids):
            continue
        found.add((guid_a, guid_b))
        x, y, z = (overlap_lower + (overlap_upper - overlap_lower) / 2).tolist()
        yield Clash(guid_a, guid_b, depth, (x, y, z), reason="nested solid")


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
    """Measure BVH protrusions and use bounding-box overlap depth for coincident duplicates."""
    _check_tolerance(tolerance_m)
    tree = _triangle_tree()
    left, right = _sides(tree, (a, b), (a_classes, b_classes), (on_skip_a, on_skip_b))
    if not left or not right:
        return []
    hits = []
    for hit in tree.clash_intersection_many(list(left), list(right), tolerance=tolerance_m, check_all=True):
        if (a is b and hit.a.id() == hit.b.id()) or not _over_tolerance(hit.distance, tolerance_m):
            continue
        first, second = _hit_guids(hit, a, preserve_sides)
        x, y, z = hit.p1
        hits.append(Clash(first, second, hit.distance, (x, y, z)))
    hits.extend(_duplicate_hits(left, right, tolerance_m, same_model=a is b, preserve_sides=preserve_sides))
    found = {(hit.a, hit.b) for hit in hits}
    hits.extend(
        _nested_hits(left, right, tolerance_m, found, same_model=a is b, preserve_sides=preserve_sides)
    )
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
    tree = _triangle_tree()
    left_meshes, right_meshes = _sides(tree, (a, b), (a_classes, b_classes), (on_skip_a, on_skip_b))
    if not left_meshes or not right_meshes:
        return []
    left, right = list(left_meshes), list(right_meshes)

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
