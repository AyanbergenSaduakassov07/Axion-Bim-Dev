from __future__ import annotations

from collections.abc import Iterator

import numpy as np
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_container, get_pset
from ifcopenshell.util.representation import get_representation
from ifcopenshell.util.shape import get_vertices

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult

from .common import NOT_APPLICABLE, STANDARD, _greater, _result
from .geometry import _plan_shape, _space_footprint

GUARD_RISE_M = 0.45
RISE_TOLERANCE_M = 0.005
RAILING_DISTANCE_M = 0.3
RAILING_PSET = "Pset_RailingCommon"


def _body_z_bounds(element: entity_instance) -> tuple[float, float] | None:
    body = get_representation(element, "Model", "Body")
    shape = _plan_shape(element, footprint=body) if body is not None else None
    if shape is None:
        return None
    z = get_vertices(shape.geometry)[:, 2]
    if len(z) and np.isfinite(z).all():
        return float(z.min()), float(z.max())
    return None


def _stair_rise(stair: entity_instance, flights: tuple[entity_instance, ...]) -> float | None:
    bounds = [bound for flight in flights if (bound := _body_z_bounds(flight)) is not None]
    if bounds and len(bounds) == len(flights):
        return max(top for _, top in bounds) - min(bottom for bottom, _ in bounds)
    body = _body_z_bounds(stair)
    return body[1] - body[0] if body is not None else None


def _related_elements(part: entity_instance) -> Iterator[entity_instance]:
    for rel in part.ConnectedTo:
        if rel.is_a("IfcRelConnectsElements"):
            yield rel.RelatedElement
    for rel in part.ConnectedFrom:
        if rel.is_a("IfcRelConnectsElements"):
            yield rel.RelatingElement
    for rel in part.ReferencedBy:
        if rel.is_a("IfcRelAssignsToProduct"):
            yield from rel.RelatedObjects
    for rel in part.HasAssignments:
        if rel.is_a("IfcRelAssignsToProduct"):
            yield rel.RelatingProduct


def _nearby_railings(flight: entity_instance, railings: list[entity_instance]) -> Iterator[entity_instance]:
    storey = get_container(flight, ifc_class="IfcBuildingStorey")
    if storey is None:
        return
    candidates = [
        railing for railing in railings if get_container(railing, ifc_class="IfcBuildingStorey") == storey
    ]
    plan = _space_footprint(flight) if candidates else None
    if plan is None or plan.is_empty:
        return
    # shortcut: plan distance can match an unrelated guard, rely on explicit links when exports support them.
    for railing in candidates:
        footprint = _space_footprint(railing)
        if (
            footprint is not None
            and not footprint.is_empty
            and not _greater(plan.distance(footprint), RAILING_DISTANCE_M)
        ):
            yield railing


def _handrail_indicated(railing: entity_instance) -> bool:
    if railing.PredefinedType == "HANDRAIL":
        return True
    pset = get_pset(railing, RAILING_PSET) or {}
    return pset.get("HasHandrail") is True or pset.get("Handrail") is True


def _stair_guard(stair: entity_instance) -> CheckResult:
    parts = [
        part for rel in stair.IsDecomposedBy if rel.is_a("IfcRelAggregates") for part in rel.RelatedObjects
    ]
    flights = tuple(part for part in parts if part.is_a("IfcStairFlight"))
    rise = _stair_rise(stair, flights)
    expected = f"IfcRailing guard on evacuation stairs with a rise > {GUARD_RISE_M:g} m"
    if rise is None:
        return _result(
            CheckStatus.INSUFFICIENT_DATA,
            "5.3.7",
            "stair:rise_unknown",
            expected,
            "Provide evaluable stair flight bodies or a stair body to determine the rise.",
            missing_inputs=("stair body geometry",),
        )
    if not _greater(rise, GUARD_RISE_M + RISE_TOLERANCE_M):
        return NOT_APPLICABLE

    guards = {part for part in parts if part.is_a("IfcRailing")}
    guards.update(
        element
        for part in (stair, *flights)
        for element in _related_elements(part)
        if element.is_a("IfcRailing")
    )
    handrail_indicated = any(_handrail_indicated(guard) for guard in guards)
    if not handrail_indicated and (railings := stair.file.by_type("IfcRailing")):
        nearby = {railing for flight in flights for railing in _nearby_railings(flight, railings)}
        guards |= nearby
        handrail_indicated = any(_handrail_indicated(railing) for railing in nearby)

    evidence = {"clause": "5.3.7", "rise_m": rise}
    if not guards:
        return CheckResult(
            CheckStatus.FAIL,
            "stair:guard",
            expected,
            "no IfcRailing",
            f"{STANDARD} §§5.3.7–5.3.8 require a guard with handrails on evacuation stairs above 0.45 m. "
            "Confirm whether a guard is modelled in a linked model, if any.",
            evidence,
        )
    handrail = "indicated" if handrail_indicated else "not stated"
    return CheckResult(
        CheckStatus.PASS,
        message=f"{STANDARD} §5.3.7. IfcRailing guard found. Handrail under §5.3.8: {handrail}.",
        evidence={**evidence, "handrail": handrail},
    )
