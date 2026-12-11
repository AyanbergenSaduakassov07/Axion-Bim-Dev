"""Small IFC pairs with labels derived from the dimensions and positions below."""

from collections.abc import Iterable, Set
from dataclasses import dataclass, replace
from math import cos, pi, sin, sqrt
from typing import Literal

import ifcopenshell
import ifcopenshell.api.geometry
import ifcopenshell.api.profile
import ifcopenshell.api.pset
import ifcopenshell.api.root

from axiom.clash import Clash, Clearance, clash_clearance
from axiom.clash.insulation import clash_insulated
from axiom.clash.zones import ZoneHit, clash_zones
from tests.fixtures.clash_factory import Point, _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid

Mode = Literal["hard", "insulation", "clearance", "zones"]
Pair = tuple[str, str]
Hit = Clash | Clearance | ZoneHit
HARD_TOLERANCE_M = 0.010
CLEARANCE_M = 0.050
ZONE_NAME = "Maintenance area"
DIAGONAL = (sqrt(0.5), sqrt(0.5), 0.0)


@dataclass(frozen=True)
class Case:
    name: str
    a: ifcopenshell.file
    b: ifcopenshell.file
    mode: Mode
    threshold_m: float
    expected: frozenset[Pair]
    zone_kind: Literal["soft", "hard"] | None = None
    insulation: tuple[str, float] | None = None


@dataclass(frozen=True)
class Box:
    # XY centre and bottom Z, as used by the existing extrusion builder.
    origin: Point = (0.0, 0.0, 0.0)
    size: Point = (1.0, 1.0, 1.0)
    x_axis: Point = (1.0, 0.0, 0.0)
    ifc_class: str = "IfcBeam"


@dataclass(frozen=True)
class Pipe:
    origin: Point
    length: float
    thickness_m: float | None = None


@dataclass(frozen=True)
class Prism:
    points: tuple[tuple[float, float], ...]
    height: float = 0.3
    origin: Point = (0.0, 0.0, 0.0)
    representation: Literal["extrusion", "tessellation"] = "extrusion"


def _prism_mesh(model: ifcopenshell.file, shape: Prism) -> ifcopenshell.entity_instance:
    x0, y0, z0 = shape.origin
    count = len(shape.points)
    vertices = [(x + x0, y + y0, z) for z in (z0, z0 + shape.height) for x, y in shape.points]
    # The L outline is visible from its first corner. Split a bottom triangle to force a different mesh.
    x, y, z = (sum(values) / 3 for values in zip(*vertices[:3], strict=True))
    vertices.append((x, y, z))
    centre = len(vertices)
    faces = [(1, 3, centre), (3, 2, centre), (2, 1, centre)]
    faces.extend((1, i + 1, i) for i in range(3, count))
    faces.extend((count + 1, count + i, count + i + 1) for i in range(2, count))
    for i in range(1, count + 1):
        j = i % count + 1
        faces.extend(((i, j, i + count), (j, j + count, i + count)))
    points = model.createIfcCartesianPointList3D(vertices)
    return model.createIfcTriangulatedFaceSet(points, None, True, faces)


def _build_prism(
    model: ifcopenshell.file, body: ifcopenshell.entity_instance, name: str, shape: Prism
) -> ifcopenshell.entity_instance:
    if shape.representation == "extrusion":
        profile = ifcopenshell.api.profile.add_arbitrary_profile(
            model, profile=(*shape.points, shape.points[0])
        )
        _extrude(model, body, "IfcColumn", name, profile, origin=shape.origin, depth=shape.height)
        return model.by_type("IfcColumn")[0]
    product = ifcopenshell.api.root.create_entity(model, ifc_class="IfcColumn", name=name)
    representation = model.createIfcShapeRepresentation(
        body, "Body", "Tessellation", [_prism_mesh(model, shape)]
    )
    ifcopenshell.api.geometry.assign_representation(model, product=product, representation=representation)
    return product


def _build_model(key: str, side: str, shape: Box | Pipe | Prism | None) -> tuple[ifcopenshell.file, str]:
    model, body = _model()
    model.header.file_name.time_stamp = "2026-01-01T00:00:00"
    name = ZONE_NAME if isinstance(shape, Box) and shape.ifc_class == "IfcSpace" else key
    if shape is None:
        product = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBeam", name=name)
    elif isinstance(shape, Prism):
        product = _build_prism(model, body, name, shape)
    elif isinstance(shape, Pipe):
        profile = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=0.10)
        _extrude(
            model,
            body,
            "IfcPipeSegment",
            name,
            profile,
            origin=shape.origin,
            depth=shape.length,
            axis=(1.0, 0.0, 0.0),
            x_axis=(0.0, 0.0, 1.0),
        )
        (product,) = model.by_type("IfcPipeSegment")
        if shape.thickness_m is not None:
            pset = ifcopenshell.api.pset.add_pset(model, product=product, name="Pset_PipeSegmentTypeCommon")
            ifcopenshell.api.pset.edit_pset(
                model, pset=pset, properties={"InsulationThickness": shape.thickness_m}
            )
    else:
        width, length, depth = shape.size
        _extrude(
            model,
            body,
            shape.ifc_class,
            name,
            _rectangle(model, width, length),
            origin=shape.origin,
            depth=depth,
            x_axis=shape.x_axis,
        )
        (product,) = model.by_type(shape.ifc_class)
    # One of each root class in these small models. Keep even serialized IFCs reproducible.
    for root in model.by_type("IfcRoot"):
        root.GlobalId = stable_guid(f"clash-corpus-{key}-{side}-{root.is_a()}")
    product.GlobalId = stable_guid(f"clash-corpus-{key}")
    return model, product.GlobalId


def _case(
    name: str,
    a: Box | Prism,
    b: Box | Pipe | Prism | None,
    *,
    hit: bool,
    mode: Mode = "hard",
    threshold_m: float = HARD_TOLERANCE_M,
    duplicate: bool = False,
    zone_kind: Literal["soft", "hard"] | None = None,
    insulation: tuple[str, float] | None = None,
) -> Case:
    left, left_guid = _build_model(f"{name}-a", "a", a)
    right, right_guid = _build_model(f"{name}-{'a' if duplicate else 'b'}", "b", b)
    expected = frozenset({(left_guid, right_guid)}) if hit else frozenset()
    return Case(name, left, right, mode, threshold_m, expected, zone_kind, insulation)


def _prism_cases() -> Iterable[Case]:
    w, h, arm, stem = 0.12, 0.016, 0.013, 0.045
    points = ((0.0, 0.0), (w, 0.0), (w, arm), (stem, arm), (stem, h), (0.0, h))
    left = Prism(points)
    tessellated = replace(left, representation="tessellation")
    yield _case("hard-duplicate-l-extrusion-tessellation", left, tessellated, hit=True)
    yield _case("hard-duplicate-l-shifted", left, replace(tessellated, origin=(0.0015, 0.0, 0.0)), hit=True)
    # All profiles share bounds, perimeter and area (the mirror's centroid stays within 2 mm), so they are
    # not duplicates. They still share the stem with coplanar faces: a real overlap at least 13 mm deep.
    mirror = tuple((x, h - y) for x, y in reversed(points))
    rotated = tuple((w - x, h - y) for x, y in points)
    x1, x2 = (w - stem) / 2, (w + stem) / 2
    tee = ((0.0, 0.0), (w, 0.0), (w, arm), (x2, arm), (x2, h), (x1, h), (x1, arm), (0.0, arm))
    for label, other in (("mirror", mirror), ("tee", tee), ("rotated", rotated)):
        yield _case(f"hard-distinct-l-{label}", left, Prism(other), hit=True)


def _ngon(sides: int, radius: float, phase: float = 0.0) -> tuple[tuple[float, float], ...]:
    return tuple(
        (radius * cos(phase + 2 * pi * i / sides), radius * sin(phase + 2 * pi * i / sides))
        for i in range(sides)
    )


def _curved_cases() -> Iterable[Case]:
    """Faceted round members: different tessellations of one solid, and solids nested with shared caps."""

    def round_(sides: int, radius: float = 0.2, phase: float = 0.0) -> Prism:
        return Prism(_ngon(sides, radius, phase), 3.0, representation="tessellation")

    yield _case("hard-round-16-vs-64", round_(16), round_(64), hit=True)
    yield _case(
        "hard-round-extrusion-vs-64", replace(round_(16), representation="extrusion"), round_(64), hit=True
    )
    yield _case("hard-round-phase-shifted", round_(16, phase=pi / 16), round_(64), hit=True)
    yield _case("hard-round-nested-caps", round_(64, 0.20), round_(64, 0.21), hit=True)
    yield _case("hard-pipe-12-vs-48", round_(12, 0.05), round_(48, 0.05), hit=True)
    yield _case("hard-square-in-round", round_(4, 0.2, pi / 4), round_(64), hit=True)
    corner = ((0.0, 0.0), (1.0, 0.0), (1.0, 0.2), (0.2, 0.2), (0.2, 1.0), (0.0, 1.0))
    notch = ((0.4, 0.4), (0.8, 0.4), (0.8, 0.8), (0.4, 0.8))
    # The block's bounds nest inside the L's bounds, but it sits in the empty corner.
    yield _case("hard-block-in-l-notch", Prism(corner, 3.0), Prism(notch, 3.0), hit=False)


def _hard_cases() -> Iterable[Case]:
    base = Box()
    # A starts at Z=0. The lower box's top is exactly the specified penetration or signed gap.
    for label, top_m, hit in (
        ("deep-overlap", 0.200, True),
        ("at-10-mm", 0.010, False),
        ("above-10-mm", 0.011, True),
        ("below-10-mm", 0.009, False),
        ("face-touch", 0.000, False),
        ("gap-1-mm", -0.001, False),
    ):
        lower = Box((-0.18, 0.23, top_m - 0.25), (0.30, 0.20, 0.25))
        yield _case(f"hard-{label}", base, lower, hit=hit)
    yield _case("hard-contained", base, Box((0.06, 0.08, 0.35), (0.2, 0.3, 0.2)), hit=True)
    yield _case("hard-rotated-overlap", base, Box((0.35, 0.1, 0.8), (0.4, 0.4, 0.4), DIAGONAL), hit=True)
    # This 45° strip crosses the box's AABB but stays beyond the x-y=1 corner plane.
    yield _case("hard-rotated-disjoint", base, Box((0.8, -0.8, 0.2), (2.0, 0.2, 0.4), DIAGONAL), hit=False)
    yield _case("hard-no-body", base, None, hit=False)
    # Separate federated models can repeat a GUID. Their identical occupied volumes still overlap.
    yield _case("hard-duplicate", base, base, hit=True, duplicate=True)
    yield _case("hard-duplicate-shifted", base, Box(origin=(0.002, 0.0, 0.0)), hit=True)
    yield from _prism_cases()
    yield from _curved_cases()
    wall = Box(size=(0.20, 1.40, 1.0), ifc_class="IfcWall")
    yield _case("hard-pipe-through-wall", wall, Pipe((-0.45, 0.15, 0.55), 0.90), hit=True)
    # The wall ends at Y=0.70 and the nearest point on the cylinder is Y=0.705.
    yield _case("hard-pipe-beside-wall", wall, Pipe((-0.45, 0.805, 0.55), 0.90), hit=False)


def _insulation_cases() -> Iterable[Case]:
    wall = Box(size=(0.20, 1.40, 1.0), ifc_class="IfcWall")
    # The wall starts at X=-0.1. The pipe ends at -0.12 (20 mm gap) or +0.05 (150 mm overlap).
    for label, length, thickness, hit, metadata in (
        ("30-mm", 0.33, 0.03, True, ("applied", 0.03)),
        ("10-mm", 0.33, 0.01, False, None),
        ("unknown-gap", 0.33, None, False, None),
        ("unknown-overlap", 0.50, None, True, ("unknown", 0.0)),
    ):
        pipe = Pipe((-0.45, 0.15, 0.55), length, thickness)
        yield _case(
            f"insulation-{label}",
            wall,
            pipe,
            hit=hit,
            mode="insulation",
            threshold_m=0.0,
            insulation=metadata,
        )


def _clearance_cases() -> Iterable[Case]:
    base = Box()
    scale = (0.30, 0.20, 0.25)
    for label, origin, hit in (
        ("gap-40-mm", (-0.18, 0.23, -0.29), True),
        ("gap-60-mm", (-0.18, 0.23, -0.31), False),
        ("face-touch", (-0.18, 0.23, -0.25), True),
        ("contained", (0.06, 0.08, 0.35), True),
        # 40 mm in X and 40 mm in Y give a diagonal gap of about 56.6 mm.
        ("diagonal-gap", (0.69, 0.64, 0.35), False),
    ):
        yield _case(
            f"clearance-{label}",
            base,
            Box(origin, scale),
            hit=hit,
            mode="clearance",
            threshold_m=CLEARANCE_M,
        )


def _zone_cases() -> Iterable[Case]:
    zone = Box(size=(4.0, 4.0, 2.0), ifc_class="IfcSpace")
    for label, x, kind in (("inside", 0.0, "soft"), ("crossing", 2.0, "hard"), ("outside", 2.8, None)):
        element = Box((x, 0.0, 0.5), (0.5, 0.5, 0.5))
        yield _case(
            f"zones-{label}",
            zone,
            element,
            hit=kind is not None,
            mode="zones",
            threshold_m=0.0,
            zone_kind=kind,
        )


def build_cases() -> tuple[Case, ...]:
    return (*_hard_cases(), *_insulation_cases(), *_clearance_cases(), *_zone_cases())


def evaluate(case: Case) -> dict[Pair, Hit]:
    """Call the same public detectors as the service, with cross-model ordering."""
    if case.mode == "zones":
        zones = clash_zones(case.a, case.b, [ZONE_NAME])
        if zones is None:
            raise ValueError(f"{case.name} has no evaluable zone")
        return {(hit.clash.a, hit.clash.b): hit for hit in zones}
    detect = clash_clearance if case.mode == "clearance" else clash_insulated
    return {(hit.a, hit.b): hit for hit in detect(case.a, case.b, case.threshold_m, preserve_sides=True)}


@dataclass(frozen=True)
class Score:
    cases: int
    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 1.0


def score(results: Iterable[tuple[Set[Pair], Set[Pair]]]) -> Score:
    cases = tp = fp = fn = 0
    for expected, actual in results:
        cases += 1
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
    return Score(cases, tp, fp, fn)
