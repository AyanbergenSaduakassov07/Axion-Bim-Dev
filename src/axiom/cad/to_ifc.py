"""Turn a CadPlan into a concept IFC4 model through the authoring API."""

from __future__ import annotations

import ifcopenshell

from axiom.authoring import Building
from axiom.cad.dxf_plan import CadPlan


def plan_to_ifc(plan: CadPlan, name: str, storey_height: float = 3.0) -> ifcopenshell.file:
    building = Building(
        name, [storey_height], description="Concept model derived from a CAD plan, unverified."
    )
    specs: list[dict] = [
        {"type": "wall", "from": list(w.start), "to": list(w.end), "thickness": w.thickness}
        for w in plan.walls
    ]
    specs += [
        {"type": "space", "points": [list(p) for p in s.points], "name": s.label or "Space"}
        for s in plan.spaces
    ]
    building.add(0, specs)
    return building.model
