from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, _greater
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _measure

from .common import (
    ACCESS_STANDARD,
    ACCESSIBLE,
    CORRIDOR,
    PUBLIC_TYPES,
    UNMATCHED,
    dimension,
    labels,
    matches,
    missing,
    rule,
    space_width,
    undecided,
)

THRESHOLD, THRESHOLD_LIMITS = "4.3.2.5", (0.014,)
CORRIDOR_WIDTH, CORRIDOR_WIDTH_LIMITS = "4.3.2.38", (1.5, 1.8)
LIMITS = (
    (f"{ACCESS_STANDARD[0]} {THRESHOLD}", THRESHOLD_LIMITS),
    (f"{ACCESS_STANDARD[0]} {CORRIDOR_WIDTH}", CORRIDOR_WIDTH_LIMITS),
)
TWO_WHEELCHAIRS = ("two wheelchairs", "две коляски", "двух колясок", "екі арба")


def _threshold(door: entity_instance) -> CheckResult:
    external = get_pset(door, DOOR_PSET, "IsExternal")
    accessible = get_pset(door, DOOR_PSET, "HandicapAccessible")
    if accessible is False:
        return NOT_APPLICABLE
    if external is None and accessible is None:
        return UNMATCHED  # an undeclared role is "not evaluated", not "not applicable"
    if accessible is not True or type(external) is not bool:
        return missing("entrance_role:unknown", f"{DOOR_PSET}.IsExternal и HandicapAccessible")
    for set_name in (DOOR_PSET, DOOR_QTO):
        height = _measure(door, set_name, "ThresholdHeight", "LENGTHUNIT")
        if height is not None and height >= 0:
            result = dimension((height, f"{set_name}.ThresholdHeight"), "м", maximum=THRESHOLD_LIMITS[0])
            if external is False and result.status is CheckStatus.PASS and _greater(height, 0.0):
                return undecided(
                    "отсутствие порога внутри (до 0,014 м — только по производственной необходимости)",
                    "производственная необходимость порога",
                )
            return result
    return missing("measurement:unknown", "максимальную высоту ступени порога (ThresholdHeight)")


def _corridor(room: entity_instance) -> CheckResult:
    use = labels(room)
    if not matches(use, CORRIDOR) or not matches(use, ACCESSIBLE + TWO_WHEELCHAIRS):
        return UNMATCHED
    ordinary, two = CORRIDOR_WIDTH_LIMITS
    return dimension(space_width(room), "м", minimum=two if matches(use, TWO_WHEELCHAIRS) else ordinary)


RULES = (
    rule(
        ACCESS_STANDARD,
        THRESHOLD,
        "Высота порога наружного доступного входа",
        PUBLIC_TYPES,
        "IfcDoor",
        ("IsExternal", "HandicapAccessible", "ThresholdHeight"),
        _threshold,
    ),
    rule(
        ACCESS_STANDARD,
        CORRIDOR_WIDTH,
        "Ширина доступного коридора",
        PUBLIC_TYPES,
        "IfcSpace",
        ("Назначение и режим прохода", "ClearWidth"),
        _corridor,
    ),
)
