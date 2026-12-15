"""Turn a CadPlan into a concept IFC4 model through the authoring API."""

from __future__ import annotations

from typing import Any

import ifcopenshell

from axiom.authoring import MAX_SPAN_M, Building
from axiom.cad.dxf_plan import CadPlan, CadPlanError

MAX_NAME = 80


def _bbox(plan: CadPlan) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for w in plan.walls:
        xs += [w.start[0], w.end[0]]
        ys += [w.start[1], w.end[1]]
    for s in plan.spaces:
        xs += [p[0] for p in s.points]
        ys += [p[1] for p in s.points]
    if not xs:
        raise CadPlanError("no walls or rooms found on wall/room layers")
    return min(xs), min(ys), max(xs), max(ys)


def plan_to_ifc(plan: CadPlan, name: str, storey_height: float = 3.0) -> ifcopenshell.file:
    """The plan is moved so its lower-left corner is the origin; the offset is kept in the description."""
    x0, y0, x1, y1 = _bbox(plan)
    if max(x1 - x0, y1 - y0) > MAX_SPAN_M:
        raise CadPlanError(
            f"plan spans {max(x1 - x0, y1 - y0):.0f} m (limit {MAX_SPAN_M:.0f} m): check the drawing units"
        )
    shift = lambda p: [round(p[0] - x0, 6), round(p[1] - y0, 6)]  # noqa: E731
    building = Building(
        name[:MAX_NAME] or "CAD plan",
        [storey_height],
        description=(
            "Concept model derived from a CAD plan, unverified. "
            f"Drawing origin offset: x={x0:.3f} m, y={y0:.3f} m."
        ),
    )
    specs: list[dict[str, Any]] = [
        {"type": "wall", "id": str(i), "from": shift(w.start), "to": shift(w.end), "thickness": w.thickness}
        for i, w in enumerate(plan.walls)
    ]
    specs += [
        {"type": "space", "points": [shift(p) for p in s.points], "name": s.label or "Space"}
        for s in plan.spaces
    ]
    specs += [
        {"type": o.kind, "host": str(o.wall_index), "offset": o.offset_along_wall, "width": o.width}
        for o in plan.openings
    ]
    building.add(0, specs)
    return building.model
