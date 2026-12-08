"""IFC4X3 checks from the pinned buildingSMART alignment features (MIT).

ALB000, ALS000, AXG000 and VRT000 only activate functional parts. ALB005 is disabled.
ALB021–023 and ALS010 compare business logic with representation by entity type and count; where upstream
reads a non-existent `Alignment.vertical`, the nested IfcAlignmentVertical is used.
ALS016/017 evaluate segment ends with the IfcOpenShell function evaluator; the vertical gradient check
compares end and start slopes (upstream never sets the following slope and raises instead).
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Iterable
from functools import partial
from typing import Any

import ifcopenshell.geom
import ifcopenshell.util.unit
from ifcopenshell import entity_instance, file, ifcopenshell_wrapper

from axiom.findings import Category, CheckStatus
from axiom.rules.bsi import PASS, _Check, _fail, _get, _is, _meta
from axiom.rules.engine import CheckResult, RuleMeta

log = logging.getLogger(__name__)

ALIGNMENT = "IfcAlignment"
SEGMENT = "IfcAlignmentSegment"
CURVE_SEGMENT = "IfcCurveSegment"
LAYOUTS = ("IfcAlignmentHorizontal", "IfcAlignmentVertical", "IfcAlignmentCant")
CURVES = ("IfcCompositeCurve", "IfcGradientCurve", "IfcSegmentedReferenceCurve")
POLYLINES = ("IfcIndexedPolycurve", "IfcPolyline")
AXIS_CURVES = (*POLYLINES, "IfcOffsetCurveByDistances")
RADIUS_TOLERANCE = 1e-3  # ALB012, in the length unit of the model
_DEFAULT_PRECISION = 1e-5  # features/steps/utils/ifc.py, in the model's length unit
ZERO_LENGTH_TOLERANCE = 1e-12  # thens/attributes.py uses utils/geometry.py GEOM_TOLERANCE

_Result = tuple[entity_instance, CheckResult]


def _verdict(ok: bool, key: str, expected: object, actual: object, *, warning: bool = False) -> CheckResult:
    if ok:
        return PASS
    return _fail(key, str(expected), str(actual), f"Expected {expected}, observed {actual}", warning)


def _precision(
    model: file, item: entity_instance, default: float | None = _DEFAULT_PRECISION
) -> float | None:
    """Use the largest defined precision of the representations using this item."""
    pending = [item]
    seen = {item}
    precisions = []
    while pending:
        current = pending.pop()
        if _is(current, "IfcRepresentation"):
            precision = _get(current.ContextOfItems, "Precision")
            if precision is not None:
                precisions.append(precision)
            continue
        for parent in model.get_inverse(current):
            if parent not in seen:
                seen.add(parent)
                pending.append(parent)
    return max(precisions, default=default)


def _related(inst: entity_instance, inverse: str, attr: str) -> Iterable[Any]:
    for rel in _get(inst, inverse) or ():
        try:
            value = getattr(rel, attr)
        except (AttributeError, RuntimeError):
            log.exception("Cannot read %s.%s on relationship #%s", rel.is_a(), attr, rel.id())
            continue
        if value is not None:
            yield value


def _children(inst: entity_instance, inverse: str) -> Iterable[entity_instance]:
    for group in _related(inst, inverse, "RelatedObjects"):
        yield from (child for child in group if child is not None)


def _segments(layout: entity_instance) -> Iterable[entity_instance]:
    return (child for child in _children(layout, "IsNestedBy") if _is(child, SEGMENT))


def _alb002(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        for i, child in enumerate(_children(alignment, "IsDecomposedBy")):
            cls = child.is_a()
            yield alignment, _verdict(cls == ALIGNMENT, f"decomposes:{i}", ALIGNMENT, cls)
    for layout_cls in LAYOUTS:
        param_cls = f"{layout_cls}Segment"
        for layout in model.by_type(layout_cls):
            for i, child in enumerate(_children(layout, "IsNestedBy")):
                cls = child.is_a()
                yield layout, _verdict(cls == SEGMENT, f"nests:{i}", SEGMENT, cls)
                params = _get(child, "DesignParameters")
                if params is not None:
                    cls = params.is_a()
                    yield layout, _verdict(cls == param_cls, f"design_parameters:{i}", param_cls, cls)


def _alb003(model: file) -> Iterable[_Result]:
    allowed = (*LAYOUTS, "IfcReferent")
    for alignment in model.by_type(ALIGNMENT):
        nested_types = {child.is_a() for child in _children(alignment, "IsNestedBy")}
        for cls in sorted(nested_types):
            yield alignment, _verdict(cls in allowed, f"nests:{cls}", " or ".join(allowed), cls)


def _aggregated_to_project(alignment: entity_instance) -> bool:
    pending = [alignment]
    seen = {alignment}
    while pending:
        for parent in _related(pending.pop(), "Decomposes", "RelatingObject"):
            if _is(parent, "IfcProject"):
                return True
            if parent not in seen:
                seen.add(parent)
                pending.append(parent)
    return False


def _alb004(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        ok = _aggregated_to_project(alignment)
        yield alignment, _verdict(ok, "aggregation:project", "IfcProject via IfcRelAggregates", "no path")


def _alb010(model: file) -> Iterable[_Result]:
    seen = set()
    for horizontal in model.by_type(LAYOUTS[0]):
        for alignment in _related(horizontal, "Nests", "RelatingObject"):
            if _is(alignment, ALIGNMENT) and alignment not in seen:
                seen.add(alignment)
                found = any(_is(child, "IfcReferent") for child in _children(alignment, "IsNestedBy"))
                yield (
                    alignment,
                    _verdict(
                        found, "nests:referent", "at least one nested IfcReferent", "none", warning=True
                    ),
                )


def _radius(params: entity_instance) -> CheckResult | None:
    radius = params.RadiusOfCurvature
    if params.PredefinedType == "CIRCULARARC":
        return None
    if params.PredefinedType != "PARABOLICARC":
        return _verdict(radius is None, "radius:empty", "unset RadiusOfCurvature", radius)
    length, start, end = params.HorizontalLength, params.StartGradient, params.EndGradient
    if None in (length, start, end):
        return CheckResult(
            CheckStatus.ERROR,
            "radius:undefined",
            message="Cannot calculate the parabolic radius from horizontal length and gradient difference",
        )
    if start == end:  # bSI labels this a failure (fail-alb012-scenario02-equal_gradients)
        return _fail(
            "radius:parabolic",
            "a calculable parabolic radius",
            "equal start and end gradients",
            "Equal gradients make the parabolic radius undefined",
        )
    if radius is None:  # the bSI step raises on None, so it gives no verdict either
        return CheckResult(
            CheckStatus.ERROR,
            "radius:parabolic_unset",
            message="RadiusOfCurvature is unset on a parabolic arc",
        )
    expected = length / (end - start)
    ok = math.isclose(radius, expected, rel_tol=0, abs_tol=RADIUS_TOLERANCE)
    return _verdict(ok, "radius:parabolic", f"{expected:g} within {RADIUS_TOLERANCE:g}", radius)


def _alb012(model: file) -> Iterable[_Result]:
    for vertical in model.by_type(LAYOUTS[1]):
        for segment in _segments(vertical):
            params = _get(segment, "DesignParameters")
            if _is(params, "IfcAlignmentVerticalSegment") and (result := _radius(params)) is not None:
                yield segment, result


def _zero_length(key: str, length: float) -> CheckResult:
    return _verdict(abs(length) <= ZERO_LENGTH_TOLERANCE, key, 0.0, length)


def _alb015(model: file) -> Iterable[_Result]:
    # The vertical scenario's relationship names Horizontal, but its Given, Then and fixtures use Vertical.
    for layout_cls, attr in zip(
        LAYOUTS, ("SegmentLength", "HorizontalLength", "HorizontalLength"), strict=True
    ):
        for layout in model.by_type(layout_cls):
            segments = tuple(_segments(layout))
            if not segments:
                continue
            final = segments[-1]
            params = _get(final, "DesignParameters")
            if _is(params, f"{layout_cls}Segment") and (length := _get(params, attr)) is not None:
                yield final, _zero_length(f"final:{attr}", length)


def _alb030(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        placement = _get(alignment, "ObjectPlacement")
        if placement is not None:
            cls = placement.is_a()
            yield alignment, _verdict(cls == "IfcLocalPlacement", "placement", "IfcLocalPlacement", cls)


def _alignment_children(inst: entity_instance) -> bool:
    return any(_is(child, ALIGNMENT) for child in _children(inst, "IsDecomposedBy"))


def _alignment_parent(inst: entity_instance) -> bool:
    return any(_is(parent, ALIGNMENT) for parent in _related(inst, "Decomposes", "RelatingObject"))


def _layout_check(
    alignment: entity_instance, key: str, allowed: tuple[tuple[int, int, int], ...]
) -> Iterable[_Result]:
    children = next(iter(_related(alignment, "IsNestedBy", "RelatedObjects")), ())
    if any(_is(child, "IfcObject") for child in children):
        types = Counter(child.is_a() for child in children if child is not None)
        counts = tuple(types[layout] for layout in LAYOUTS)
        yield alignment, _verdict(counts in allowed, key, f"{allowed} (horizontal, vertical, cant)", counts)


def _alb031(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        if not _alignment_parent(alignment) and not _alignment_children(alignment):
            yield from _layout_check(alignment, "layout:default", ((1, 0, 0), (1, 1, 0), (1, 1, 1)))


def _alb032(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        has_children = _alignment_children(alignment)
        if has_children:
            yield from _layout_check(alignment, "layout:parent", ((1, 0, 0),))
        if _alignment_parent(alignment):
            yield from _layout_check(alignment, "layout:child", ((0, 1, 0), (0, 1, 1)))
            yield alignment, _verdict(not has_children, "aggregation:depth", "one level", "deeper")


def _representations(inst: entity_instance) -> Iterable[entity_instance]:
    return (rep for rep in (_get(_get(inst, "Representation"), "Representations") or ()) if rep is not None)


def _shape(
    model: file, cls: str, rep_type: str, item_types: tuple[str, ...], *, optional_labels: bool = False
) -> Iterable[_Result]:
    for owner in model.by_type(cls):
        for i, rep in enumerate(_representations(owner)):
            for attr, expected in (("RepresentationIdentifier", "Axis"), ("RepresentationType", rep_type)):
                actual = _get(rep, attr)
                if optional_labels and actual is None:
                    continue
                ok = actual.casefold() == expected.casefold() if optional_labels else actual == expected
                yield owner, _verdict(ok, f"shape:{i}:{attr}", expected, actual)
            for j, item in enumerate(_get(rep, "Items") or ()):
                if item is not None:
                    actual = item.is_a()
                    yield (
                        owner,
                        _verdict(
                            actual in item_types, f"shape:{i}:item:{j}", " or ".join(item_types), actual
                        ),
                    )


def _als005(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        for i, rep in enumerate(_representations(alignment)):
            identifier, rep_type = rep.RepresentationIdentifier, rep.RepresentationType
            key = f"shape:{i}"
            yield (
                alignment,
                _verdict(
                    identifier in ("FootPrint", "Axis"), f"{key}:identifier", "FootPrint or Axis", identifier
                ),
            )
            if identifier == "FootPrint":
                yield alignment, _verdict(rep_type == "Curve2D", f"{key}:footprint", "Curve2D", rep_type)
            allowed = (*CURVES, *AXIS_CURVES)
            if identifier == "Axis" and rep_type in ("Curve2D", "Curve3D"):
                allowed = (*(CURVES[:1] if rep_type == "Curve2D" else CURVES[1:]), *AXIS_CURVES)
            for j, item in enumerate(_get(rep, "Items") or ()):
                if item is not None:
                    cls = item.is_a()
                    yield alignment, _verdict(cls in allowed, f"{key}:item:{j}", " or ".join(allowed), cls)


def _direct_items(alignment: entity_instance) -> Iterable[entity_instance]:
    for rep in _representations(alignment):
        yield from (item for item in (_get(rep, "Items") or ()) if item is not None)


def _als011(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        direct = tuple(item for item in _direct_items(alignment) if item.is_a() in CURVES)
        bases = (_get(curve, "BaseCurve") for curve in direct if curve.is_a() in CURVES[1:])
        curves = dict.fromkeys(
            (*direct, *(base for base in bases if base is not None and base.is_a() == CURVES[0]))
        )
        for i, curve in enumerate(curves):
            cls = curve.is_a()
            types = {seg.is_a() for seg in (_get(curve, "Segments") or ()) if seg is not None}
            if types:
                actual = ", ".join(sorted(types))
                yield (
                    alignment,
                    _verdict(len(types) == 1, f"curve:{i}:consistent", "one segment type", actual),
                )
                if cls in CURVES[1:]:
                    yield (
                        alignment,
                        _verdict(types == {CURVE_SEGMENT}, f"curve:{i}:segment_type", CURVE_SEGMENT, actual),
                    )


def _als012(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        refs = dict.fromkeys(inst for rep in _representations(alignment) for inst in model.traverse(rep))
        curves = (inst for inst in refs if inst.is_a() in CURVES)
        for i, curve in enumerate(curves):
            for j, segment in enumerate(_get(curve, "Segments") or ()):
                if segment is None or segment.is_a() != CURVE_SEGMENT:
                    continue
                for attr in ("SegmentStart", "SegmentLength"):
                    value = _get(segment, attr)
                    if value is not None:
                        cls = value.is_a()
                        yield (
                            alignment,
                            _verdict(
                                cls == "IfcLengthMeasure",
                                f"curve:{i}:segment:{j}:{attr}",
                                "IfcLengthMeasure",
                                cls,
                            ),
                        )


def _als015(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        for i, item in enumerate(_direct_items(alignment)):
            segments = tuple(seg for seg in (_get(item, "Segments") or ()) if _is(seg, "IfcSegment"))
            if not segments:
                continue
            final = segments[-1]
            # IfcCompositeCurveSegment has a ParentCurve but no explicit SegmentLength to inspect.
            length = _get(final, "SegmentLength")
            if length is not None:
                yield alignment, _zero_length(f"curve:{i}:final:length", length.wrappedValue)
            transition = _get(final, "Transition")
            if transition is not None:
                yield (
                    alignment,
                    _verdict(
                        transition == "DISCONTINUOUS",
                        f"curve:{i}:final:transition",
                        "DISCONTINUOUS",
                        transition,
                    ),
                )


# --- business logic vs representation (ALB021–023, ALS010; utils/ifc43x_alignment_validation) ---------

# layout segment PredefinedType -> allowed ParentCurve types of its representation segment(s)
_SEGMENT_CURVES = {
    "BLOSSCURVE": ("IfcThirdOrderPolynomialSpiral",),
    "CIRCULARARC": ("IfcCircle",),
    "CLOTHOID": ("IfcClothoid",),
    "COSINECURVE": ("IfcCosineSpiral",),
    "CUBIC": ("IfcPolynomialCurve",),
    "HELMERTCURVE": ("IfcSecondOrderPolynomialSpiral",),  # represented by two segments
    "LINE": ("IfcLine", "IfcPolyline"),
    "LINEARTRANSITION": ("IfcClothoid",),
    "SINECURVE": ("IfcSineSpiral",),
    "VIENNESEBEND": ("IfcSeventhOrderPolynomialSpiral",),
    "CONSTANTGRADIENT": ("IfcLine",),
    "PARABOLICARC": ("IfcPolynomialCurve",),
    "CONSTANTCANT": ("IfcLine",),
}
HELMERT = "HELMERTCURVE"


def _predefined(segment: entity_instance) -> str | None:
    return _get(_get(segment, "DesignParameters"), "PredefinedType")


def _expected_curves(layout: entity_instance) -> list[tuple[str, ...]]:
    """Allowed ParentCurve types per representation segment, in order (HELMERTCURVE counts twice)."""
    out = []
    for seg in _segments(layout):
        kind = _predefined(seg)
        allowed = _SEGMENT_CURVES.get(kind, ())
        out.extend([allowed] * (2 if kind == HELMERT else 1))
    return out


def _parent_types(curve: entity_instance) -> list[str]:
    return [seg.ParentCurve.is_a() for seg in curve.Segments]


def _rep_items(inst: entity_instance) -> Iterable[tuple[entity_instance, entity_instance]]:
    """(shape representation, item) for every item of the product's representations."""
    shape = _get(inst, "Representation")
    for rep in _get(shape, "Representations") or ():
        for item in rep.Items or ():
            yield rep, item


def _layouts(alignment: entity_instance) -> dict[str, entity_instance]:
    return {child.is_a(): child for child in _children(alignment, "IsNestedBy") if child.is_a() in LAYOUTS}


def _curves(alignment: entity_instance) -> dict[str, entity_instance]:
    """Last representation item of each exact curve class; a segmented reference curve's base curve
    stands in for a missing gradient curve."""
    curves = {item.is_a(): item for _, item in _rep_items(alignment) if item.is_a() in CURVES}
    if CURVES[2] in curves and CURVES[1] not in curves:
        curves[CURVES[1]] = curves[CURVES[2]].BaseCurve
    return curves


def _als010(model: file) -> Iterable[_Result]:
    for segment in model.by_type(SEGMENT):
        expected = 2 if _predefined(segment) == HELMERT else 1
        for rep in _get(_get(segment, "Representation"), "Representations") or ():
            count = len(rep.Items or ())
            yield segment, _verdict(count == expected, "representation:items", expected, count)


def _alb021(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT, include_subtypes=False):
        layouts = _layouts(alignment)
        if not layouts or alignment.Representation is None:
            continue
        curves = _curves(alignment)
        has_vertical, has_cant = LAYOUTS[1] in layouts, LAYOUTS[2] in layouts
        items = list(_rep_items(alignment))
        axis_composite = any(
            item.is_a() == CURVES[0] and rep.RepresentationIdentifier == "Axis" for rep, item in items
        )
        problems = [
            (CURVES[2] in curves and not has_cant, "cant:missing", LAYOUTS[2], None),
            (CURVES[1] in curves and not has_vertical, "vertical:missing", LAYOUTS[1], None),
            (axis_composite and (has_vertical or has_cant), "axis:layouts", None, "vertical or cant layout"),
            (any(i.is_a() == CURVES[1] for _, i in items) and has_cant, "gradient:cant", None, LAYOUTS[2]),
        ]
        failed = [(key, exp, obs) for bad, key, exp, obs in problems if bad]
        for key, exp, obs in failed:
            yield alignment, _verdict(False, key, exp, obs)
        if not failed:
            yield alignment, PASS


_LAYOUT_CURVE = dict(zip(LAYOUTS, CURVES, strict=True))  # layout -> its representation curve class


def _alb022(model: file) -> Iterable[_Result]:
    for layout in (inst for cls in LAYOUTS for inst in model.by_type(cls)):
        for alignment in _related(layout, "Nests", "RelatingObject"):
            if alignment.is_a() != ALIGNMENT:
                continue
            curve = _curves(alignment).get(_LAYOUT_CURVE[layout.is_a()])
            if curve is None:
                continue  # business logic only
            expected, observed = len(_expected_curves(layout)), len(curve.Segments)
            yield (
                layout,
                _verdict(
                    expected == observed, "segments:count", f"{expected} segments", f"{observed} segments"
                ),
            )


def _types_match(expected: list[tuple[str, ...]], observed: list[str]) -> bool:
    return len(expected) == len(observed) and all(o in e for e, o in zip(expected, observed, strict=True))


def _compare(inst: entity_instance, layout: entity_instance, curve: entity_instance) -> _Result:
    expected, observed = _expected_curves(layout), _parent_types(curve)
    shown = ", ".join("/".join(e) or "None" for e in expected)
    return inst, _verdict(_types_match(expected, observed), "segments:types", shown, ", ".join(observed))


def _alb023(model: file) -> Iterable[_Result]:
    for alignment in model.by_type(ALIGNMENT):
        layouts = _layouts(alignment)
        for _, item in _rep_items(alignment):
            curve = item
            while curve.is_a() in CURVES[1:]:  # upstream compares the base curves of 3D representations
                curve = curve.BaseCurve
            if curve.is_a() == CURVES[0] and LAYOUTS[0] in layouts:
                yield _compare(alignment, layouts[LAYOUTS[0]], curve)
    for cls, curve_cls in _LAYOUT_CURVE.items():
        for layout in model.by_type(cls):
            for _, item in _rep_items(layout):
                if item.is_a(curve_cls):
                    yield _compare(layout, layout, item)
    for segment in model.by_type(SEGMENT):
        allowed = _SEGMENT_CURVES.get(_predefined(segment), ())
        for _, item in _rep_items(segment):
            parent = _get(item, "ParentCurve")
            if parent is not None:
                ok = parent.is_a() in allowed
                yield segment, _verdict(ok, "segment:type", "/".join(allowed) or "None", parent.is_a())


LIP_TOLERANCE = 1e-4  # thens/alignment.py compare_with_precision, model length unit


def _plan_origin(placement: entity_instance) -> tuple[float, float]:
    matrix = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), placement).matrix
    return matrix[12], matrix[13]


def _lip002(model: file) -> Iterable[_Result]:
    """CartesianPosition repeats the evaluated linear placement (plan x, y) as a fallback."""
    for placement in model.by_type("IfcLinearPlacement"):
        fallback = _get(placement, "CartesianPosition")
        if fallback is None:
            yield placement, _verdict(False, "cartesian:missing", "a CartesianPosition", None, warning=True)
            continue
        try:
            xc, yc = _plan_origin(fallback)
            xl, yl = _plan_origin(placement)
            relative = _get(placement, "PlacementRelTo")
            if relative is not None:
                xr, yr = _plan_origin(relative)
                xc, yc = xc + xr, yc + yr
        except RuntimeError as e:  # a placement the geometry kernel cannot evaluate gets no verdict
            log.warning("LIP002: cannot evaluate %s: %s", placement, e)
            continue
        ok = math.isclose(xc, xl, abs_tol=LIP_TOLERANCE) and math.isclose(yc, yl, abs_tol=LIP_TOLERANCE)
        yield (
            placement,
            _verdict(
                ok, "cartesian:position", f"({xl:.4f}, {yl:.4f})", f"({xc:.4f}, {yc:.4f})", warning=True
            ),
        )


# --- segment continuity (ALS016/017; thens/alignment.py, utils/geometry.py) ---------------------------
_POSITION_CODES = ("CONTINUOUS", "CONTSAMEGRADIENT", "CONTSAMEGRADIENTSAMECURVATURE")
_TANGENCY_CODES = _POSITION_CODES[1:]
_SLOPE_EPS = 1e-12  # utils/geometry.py GEOM_TOLERANCE


def _segment_end(segment: entity_instance, at_end: bool) -> list[list[float]]:
    """4x4 transform at the start or end of a curve segment, lengths in metres."""
    settings = ifcopenshell.geom.settings()
    function = ifcopenshell_wrapper.map_shape(settings, segment)
    evaluator = ifcopenshell_wrapper.function_item_evaluator(settings, function)
    return evaluator.evaluate(function.length() if at_end else 0.0)


def _slope(run: float, rise: float) -> float:
    return math.copysign(math.inf, rise) if abs(run) < _SLOPE_EPS else rise / run


def _continuity(end: list[list[float]], start: list[list[float]], kind: str, scale: float) -> float:
    if kind == "position":
        return math.dist((end[0][3] / scale, end[1][3] / scale), (start[0][3] / scale, start[1][3] / scale))
    if kind == "tangency":  # upstream does not wrap the angle difference
        return abs(math.atan2(start[1][0], start[0][0]) - math.atan2(end[1][0], end[0][0]))
    return abs(_slope(start[0][0], start[1][0]) - _slope(end[0][0], end[1][0]))


def _continuity_rule(
    model: file, rep_type: str, curve_type: str, kinds: tuple[str, str]
) -> Iterable[_Result]:
    scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    for alignment in model.by_type(ALIGNMENT):
        for rep in _representations(alignment):
            if rep.RepresentationType != rep_type:
                continue
            for curve in (c for c in model.traverse(rep) if c.is_a() == curve_type):
                segments = [s for s in curve.Segments or () if s.is_a() == CURVE_SEGMENT]
                pairs = list(zip(segments, segments[1:], strict=False))
                for kind in kinds:
                    yield from _pair_continuity(model, pairs, kind, scale)


def _pair_continuity(
    model: file, pairs: list[tuple[entity_instance, entity_instance]], kind: str, scale: float
) -> Iterable[_Result]:
    codes = _POSITION_CODES if kind == "position" else _TANGENCY_CODES
    for current, following in pairs:
        if current.Transition not in codes:
            return  # upstream returns at the first pair the scenario does not apply to
        precision = _precision(model, current)
        try:
            observed = _continuity(_segment_end(current, True), _segment_end(following, False), kind, scale)
        except RuntimeError as e:
            log.warning("continuity: cannot evaluate %s: %s", current, e)
            continue
        if kind == "tangency":
            expected = math.atan2(precision, current.SegmentLength.wrappedValue)
        else:
            expected = precision
        ok = not abs(observed) > expected
        yield (
            current,
            _verdict(ok, f"continuity:{kind}", f"at most {expected:.3g}", f"{observed:.3g}", warning=True),
        )


_PORTS: tuple[tuple[str, str, _Check], ...] = (
    ("ALB002", "Alignment-layout-relationships", _alb002),
    ("ALB003", "Alignment-nesting", _alb003),
    ("ALB004", "Alignment-in-spatial-structure-relationships", _alb004),
    ("ALB010", "Alignment-nesting-referents", _alb010),
    ("ALB012", "Alignment-vertical-segment-radius-of-curvature", _alb012),
    ("ALB015", "Alignment-business-logic-zero-length-final-segment", _alb015),
    ("ALB021", "Alignment-overall-agreement-of-business-logic-and-geometry", _alb021),
    ("ALB022", "Alignment-agreement-on-number-of-segments", _alb022),
    ("ALB023", "Alignment-same-segment-types-in-business-logic-and-geometry", _alb023),
    ("ALB030", "Alignment-local-placement", _alb030),
    ("ALB031", "Alignment-layouts-default-case", _alb031),
    ("ALB032", "Alignment-layouts-reusing-horizontal", _alb032),
    (
        "ALS004",
        "Alignment-segment-shape-representation",
        partial(_shape, cls=SEGMENT, rep_type="Segment", item_types=(CURVE_SEGMENT,)),
    ),
    ("ALS005", "Alignment-shape-representation", _als005),
    (
        "ALS006",
        "Alignment-horizontal-shape-representation",
        partial(_shape, cls=LAYOUTS[0], rep_type="Curve2D", item_types=(CURVES[0], *POLYLINES)),
    ),
    (
        "ALS007",
        "Alignment-vertical-shape-representation",
        partial(_shape, cls=LAYOUTS[1], rep_type="Curve3D", item_types=(CURVES[1],), optional_labels=True),
    ),
    (
        "ALS008",
        "Alignment-cant-shape-representation",
        partial(_shape, cls=LAYOUTS[2], rep_type="Curve3D", item_types=(CURVES[2],), optional_labels=True),
    ),
    ("ALS010", "Alignment-segment-shape-representation-has-the-correct-number-of-items", _als010),
    ("ALS011", "Alignment-segment-entity-type-consistency", _als011),
    ("ALS012", "Alignment-segment-start-and-length-attribute-types", _als012),
    ("ALS015", "Alignment-representation-zero-length-final-segment", _als015),
    (
        "ALS016",
        "Alignment-horizontal-segment-geometric-continuity",
        partial(_continuity_rule, rep_type="Curve2D", curve_type=CURVES[0], kinds=("position", "tangency")),
    ),
    (
        "ALS017",
        "Alignment-vertical-segment-geometric-continuity",
        partial(_continuity_rule, rep_type="Curve3D", curve_type=CURVES[1], kinds=("position", "gradient")),
    ),
    ("LIP002", "Linear-placement-fallback-coordinates", _lip002),
)

BSI_ALIGNMENT_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rule_id,
            f"{rule_id[:3]}/{rule_id}_{stem}.feature",
            stem.replace("-", " "),
            f"IFC4X3: {stem.replace('-', ' ').lower()}.",
            category=Category.SPATIAL if rule_id.startswith("ALB") else Category.GEOMETRY,
            warning=rule_id in {"ALB010", "ALS016", "ALS017", "LIP002"},
        ),
        check,
    )
    for rule_id, stem, check in _PORTS
)
