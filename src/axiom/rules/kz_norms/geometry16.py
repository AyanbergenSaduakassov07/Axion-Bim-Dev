"""Wave 16: СП РК 3.02-113-2014 4.3.2.11, the bed-to-window-wall part, from declared Axiom_KzNorm inputs.

Thresholds are the register quote only. The bed-end (1,6 / 1,2 м) and side-spacing parts depend on
measuring points and ward kinds the quote does not fix, so they are not read: a window-wall pass is
reported as a partial result (insufficient data), never as a clause PASS.
"""

from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE

from .common import HEALTHCARE_STANDARD, NormRule, dimension, missing, rule, undecided
from .measure import declared_bool, declared_length

WINDOW_WALL_BED = 0.9  # м, bed to window wall


def _flag(space: entity_instance, key: str) -> bool | CheckResult:
    value = declared_bool(space, key)
    return missing("property:unknown", f"Axiom_KzNorm.{key}") if value is None else value


def _ward(space: entity_instance) -> CheckResult:
    patient_ward = _flag(space, "PatientWard")
    if patient_ward is not True:
        return NOT_APPLICABLE if patient_ward is False else patient_ward
    radiology = _flag(space, "RadiologyWard")
    if radiology is not False:
        return NOT_APPLICABLE if radiology is True else radiology
    parallel = _flag(space, "BedRowsParallelToWindowWalls")
    if parallel is False:
        return NOT_APPLICABLE
    if parallel is not True:
        return parallel
    window = dimension(declared_length(space, "WindowWallBedDistanceM"), "м", minimum=WINDOW_WALL_BED)
    if window.status.value != "pass":
        return window
    return undecided("расстояния между торцами коек и стенами", "bed-end distances of the ward")


RULES: tuple[NormRule, ...] = (
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.11",
        "Размеры палат (кроме палат радиологических отделений) "
        "следует определять исходя из следующих условий",
        ("healthcare",),
        "IfcSpace",
        ("PatientWard", "RadiologyWard", "BedRowsParallelToWindowWalls", "WindowWallBedDistanceM"),
        _ward,
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["RULES", "rules_for"]
