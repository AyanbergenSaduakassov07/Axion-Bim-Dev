"""Hard clashes with insulation offsets, from thicknesses the model itself records (P23 T10).

Insulation is never assumed. A thickness comes from `Pset_*Common.InsulationThickness` on the element, or
from `Pset_CoveringCommon.Thickness` of a nested `IfcCovering` of type INSULATION. An insulatable element
(a duct, pipe or fitting) with neither is reported as `unknown` and is not inflated.
"""

from __future__ import annotations

from dataclasses import replace
from fnmatch import fnmatchcase

import ifcopenshell
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.unit import calculate_unit_scale

from axiom.clash import (
    MAX_CLEARANCE_M,
    Clash,
    OnSkip,
    _over_tolerance,
    clash_clearance,
    clash_tree,
    mesh_cache,
)

Classes = tuple[str, ...] | None


def _number(value: object) -> float | None:
    return (
        float(value)
        if isinstance(value, int | float) and not isinstance(value, bool) and value >= 0
        else None
    )


def _own_thickness(element: ifcopenshell.entity_instance) -> float | None:
    for name, props in get_psets(element, psets_only=True).items():
        if (
            fnmatchcase(name, "Pset_*Common")
            and (value := _number(props.get("InsulationThickness"))) is not None
        ):
            return value
    return None


def _covering_thickness(element: ifcopenshell.entity_instance) -> float | None:
    for rel in getattr(element, "IsNestedBy", None) or ():
        for part in rel.RelatedObjects:
            if part.is_a("IfcCovering") and part.PredefinedType == "INSULATION":
                value = _number(
                    get_psets(part, psets_only=True).get("Pset_CoveringCommon", {}).get("Thickness")
                )
                if value is not None:
                    return value
    return None


def insulation_of(model: ifcopenshell.file) -> tuple[dict[str, float], set[str]]:
    """Thickness in metres per element that records one, and the insulatable elements that do not."""
    scale = calculate_unit_scale(model)
    known: dict[str, float] = {}
    unknown: set[str] = set()
    for element in model.by_type("IfcElement"):
        raw = _own_thickness(element)
        raw = _covering_thickness(element) if raw is None else raw
        if raw is not None:
            known[element.GlobalId] = raw * scale
        elif element.is_a("IfcDistributionFlowElement"):
            unknown.add(element.GlobalId)
    return known, unknown


def _state(inflated: float, a_unknown: bool, b_unknown: bool) -> str:
    if inflated > 0:
        return "applied"
    return "unknown" if a_unknown or b_unknown else "none"


@mesh_cache()
def clash_insulated(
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
    """Hard clashes where each insulated body is offset outward by its thickness.

    Offsetting both bodies by ta and tb moves their surfaces ta+tb closer, so a pair clashes when the gap
    between the bare bodies is below ta+tb, and the depth grows by ta+tb.
    """
    options = {
        "preserve_sides": preserve_sides,
        "on_skip_a": on_skip_a,
        "on_skip_b": on_skip_b,
        "a_classes": a_classes,
        "b_classes": b_classes,
    }
    # Inside one model the pair is sorted by GlobalId, so look both elements up in the one map.
    hard = clash_tree(a, b, tolerance_m, **options)
    ka, ua = insulation_of(a)
    kb, ub = (ka, ua) if b is a else insulation_of(b)

    def offset(hit: Clash) -> float:
        return ka.get(hit.a, 0.0) + kb.get(hit.b, 0.0)

    found = {
        (h.a, h.b): replace(
            h,
            depth_m=h.depth_m + offset(h),
            inflated_by_m=offset(h),
            insulation=_state(offset(h), h.a in ua, h.b in ub),
        )
        for h in hard
    }
    reach = min(max(ka.values(), default=0.0) + max(kb.values(), default=0.0), MAX_CLEARANCE_M)
    if reach > 0:
        for gap in clash_clearance(a, b, reach, **options):
            inflated = ka.get(gap.a, 0.0) + kb.get(gap.b, 0.0)
            depth = inflated - gap.distance_m
            if (gap.a, gap.b) not in found and inflated > 0 and _over_tolerance(depth, tolerance_m):
                found[(gap.a, gap.b)] = Clash(gap.a, gap.b, depth, gap.point, inflated, "applied")
    return [found[key] for key in sorted(found)]
