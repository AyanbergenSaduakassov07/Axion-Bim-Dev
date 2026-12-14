from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult

from .common import UNMATCHED, dimension, floor_area, missing, quantity_area, rule
from .measure import INPUTS, declared_bool, measurement_missing, tagged_use
from .residential import BEDROOM, KITCHEN, KITCHEN_DINING, LIVING, STANDARD

LIGHT, LIGHT_LIMITS = "4.4.4.15", (8, 5.5, 10)


def _opening_ratio(space: entity_instance) -> CheckResult:
    if not tagged_use(space, {"daylit": LIVING + BEDROOM + KITCHEN + KITCHEN_DINING}):
        return UNMATCHED
    windows = {
        element
        for boundary in space.BoundedBy
        if boundary.PhysicalOrVirtualBoundary == "PHYSICAL"
        and boundary.InternalOrExternalBoundary == "EXTERNAL"
        and (element := boundary.RelatedBuildingElement) is not None
        and element.is_a("IfcWindow")
    }
    sloped = declared_bool(space, "SlopedUpperStoreyOpenings")
    if not windows or sloped is None:
        return missing("windows:unknown", f"наружные проёмы и {INPUTS}.SlopedUpperStoreyOpenings")
    floor, source = floor_area(space)
    if floor is None:
        return measurement_missing((floor, source))
    openings = [quantity_area(window, "Qto_WindowBaseQuantities", "LightOpeningArea") for window in windows]
    if absent := next((m for m in openings if m[0] is None), None):
        return measurement_missing(absent)
    area = sum(value for value, _ in openings if value is not None)
    ordinary_min, ordinary_max, sloped_min = LIGHT_LIMITS
    return dimension(
        (area / floor, f"LightOpeningArea ({area:g} м²) / {source} ({floor:g} м²)"),
        "",
        minimum=1 / (sloped_min if sloped else ordinary_min),
        maximum=None if sloped else 1 / ordinary_max,
    )


RULES = (
    rule(
        STANDARD,
        LIGHT,
        "Отношение площади световых проёмов к площади пола",
        ("residential",),
        "IfcSpace",
        ("IfcRelSpaceBoundary", "LightOpeningArea", "NetFloorArea", "SlopedUpperStoreyOpenings"),
        _opening_ratio,
    ),
)
