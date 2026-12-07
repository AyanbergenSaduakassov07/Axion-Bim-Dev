"""Small IFC pairs with labels derived from the dimensions and positions below."""

from collections.abc import Iterable, Set
from dataclasses import dataclass
from math import sqrt
from typing import Literal

import ifcopenshell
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


def _build_model(key: str, side: str, shape: Box | Pipe | None) -> tuple[ifcopenshell.file, str]:
    model, body = _model()
    model.header.file_name.time_stamp = "2026-01-01T00:00:00"
    name = ZONE_NAME if isinstance(shape, Box) and shape.ifc_class == "IfcSpace" else key
    if shape is None:
        product = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBeam", name=name)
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
    a: Box,
    b: Box | Pipe | None,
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
