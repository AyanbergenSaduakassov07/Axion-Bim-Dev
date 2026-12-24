"""Wave 16: СП РК 3.02-113-2014 4.3.2.11 ward bed clearances, from declared Axiom_KzNorm lengths.

Thresholds are the register quote only. The side-spacing part ("до 0,8 / 1,2 м") is an upper
bound whose meaning the quote leaves open, so it is not checked.
"""

from __future__ import annotations

from functools import partial

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult

from .common import HEALTHCARE_STANDARD, NormRule, dimension, rule
from .geometry6 import _scoped
from .geometry10 import _tiered
from .measure import checks, declared_bool, declared_length

WINDOW_WALL_BED = 0.9  # м, bed to window wall
BED_END = (1.2, 1.6)  # м, other wards / rehabilitation ward


def _ward(space: entity_instance) -> CheckResult:
    window = declared_length(space, "WindowWallBedDistanceM")
    end = declared_length(space, "BedEndDistanceM")
    rehab = declared_bool(space, "RehabilitationWard")
    return checks(
        dimension(window, "м", minimum=WINDOW_WALL_BED),
        _tiered(end, *BED_END, rehab, "RehabilitationWard"),
    )


RULES: tuple[NormRule, ...] = (
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.11",
        "Расстояния между койками и до стен в палатах",
        ("healthcare",),
        "IfcSpace",
        ("WardBedClearanceScope", "WindowWallBedDistanceM", "BedEndDistanceM", "RehabilitationWard"),
        partial(_scoped, "WardBedClearanceScope", _ward),
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["RULES", "rules_for"]
