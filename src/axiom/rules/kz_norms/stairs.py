"""Declared stair cases and dimensions for the residential and public standards."""

from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, _length

from .common import PUBLIC_STANDARD, PUBLIC_TYPES, UNMATCHED, dimension, missing, rule
from .measure import (
    INPUTS,
    checks,
    condition,
    declared_bool,
    declared_length,
    measurement_missing,
    table_id,
    tagged_use,
)
from .residential import STANDARD

PORCH, PORCH_LIMITS = "4.4.2.13", (1.2, 1.2, 1.0)
FLIGHT, FLIGHT_LIMITS = "Таблица 6", (1.05, 1.5, 1.05, 1.75, 1.2, 1.75, 0.9, 1.25)
RISERS, RISER_LIMITS = "4.2.2.2", (3, 16, 18)
SLOPE, SLOPE_LIMITS = "4.2.2.13", (1, 2)
STAIR_PSET = "Pset_StairFlightCommon"
STAIR_QTO = "Qto_StairFlightBaseQuantities"

FLIGHT_USES = {
    "two": (
        "two storey sectional residential flight",
        "марш двухэтажного секционного дома",
        "екі қабатты секциялық үйдің саты маршы",
    ),
    "sectional": (
        "sectional residential flight 3 or more storeys",
        "марш секционного дома от трех этажей",
        "үш және одан көп қабатты секциялық үйдің саты маршы",
    ),
    "corridor": (
        "corridor block residential flight",
        "марш жилого дома коридорного типа",
        "дәліз типті тұрғын үйдің саты маршы",
    ),
    "private": (
        "basement flight",
        "plinth flight",
        "in dwelling flight",
        "марш в подвал",
        "марш на цокольный этаж",
        "внутриквартирный марш",
        "жертөлеге түсетін саты маршы",
        "цоколь қабатына түсетін саты маршы",
        "пәтер ішіндегі саты маршы",
    ),
}
RISER_USES = {
    "ordinary": (
        "ordinary straight flight between landings",
        "обычный прямой марш между площадками",
        "алаңдар арасындағы кәдімгі тік саты маршы",
    ),
    "exception": (
        "single flight stair",
        "first storey exception flight",
        "одномаршевая лестница",
        "марш первого этажа с исключением",
        "бір маршты баспалдақ",
        "бірінші қабаттың ерекше саты маршы",
    ),
}
EGRESS_USES = {"egress": ("egress flight", "эвакуационный марш", "эвакуациялық саты маршы")}


def _flight_width(flight: entity_instance) -> tuple[float | None, str]:
    return declared_length(flight, "ClearWidth", STAIR_PSET, STAIR_QTO)


def _check_slope(flight: entity_instance, limit: float) -> CheckResult:
    # The ratio uses the rise and going of a straight flight. Curved flights need a measured walking line.
    if getattr(flight, "PredefinedType", None) != "STRAIGHT":
        return missing("going:unknown", "расчётный уклон по линии хода марша")
    rise = _length(flight, "RiserHeight", STAIR_PSET)
    going = _length(flight, "TreadLength", STAIR_PSET)
    if rise[0] is None or going[0] is None:
        return missing("slope:unknown", "высоту подступенка (RiserHeight) и ширину проступи (TreadLength)")
    return dimension((rise[0] / going[0], f"{rise[1]} / {going[1]}"), "", maximum=limit)


def _porch(stair: entity_instance) -> CheckResult:
    if not tagged_use(
        stair, {"porch": ("entrance porch stair", "лестница входного крыльца", "кіреберіс баспалдағы")}
    ):
        return UNMATCHED
    landing_width, landing_depth, flight_width = PORCH_LIMITS
    parts = [
        part for rel in stair.IsDecomposedBy if rel.is_a("IfcRelAggregates") for part in rel.RelatedObjects
    ]
    flights = [part for part in parts if part.is_a("IfcStairFlight")]
    landings = [
        part for part in parts if part.is_a("IfcSlab") and getattr(part, "PredefinedType", None) == "LANDING"
    ]
    results = [dimension(_flight_width(flight), "м", minimum=flight_width) for flight in flights]
    for landing in landings:
        results.extend(
            (
                dimension(
                    declared_length(landing, "ClearWidth", "Pset_SlabCommon"), "м", minimum=landing_width
                ),
                dimension(
                    declared_length(landing, "ClearDepth", "Pset_SlabCommon"), "м", minimum=landing_depth
                ),
            )
        )
    if not flights or not landings:
        results.append(missing("porch_parts:unknown", "марши и входную площадку в составе лестницы крыльца"))
    results.append(condition(stair, "HasCanopyOverSteps"))  # the canopy covers the steps too
    return checks(*results)


def _residential_flight(flight: entity_instance) -> CheckResult:
    use = tagged_use(flight, FLIGHT_USES)
    if use is None:
        return UNMATCHED
    index = tuple(FLIGHT_USES).index(use) * 2
    width, slope_run = FLIGHT_LIMITS[index : index + 2]
    return checks(dimension(_flight_width(flight), "м", minimum=width), _check_slope(flight, 1 / slope_run))


def _riser_count(flight: entity_instance) -> CheckResult:
    use = tagged_use(flight, RISER_USES)
    if use is None:
        return UNMATCHED
    if getattr(flight, "PredefinedType", None) not in (None, "STRAIGHT", "NOTDEFINED"):
        return UNMATCHED
    count = getattr(flight, "NumberOfRisers", getattr(flight, "NumberOfRiser", None))
    if type(count) is not int or count < 0:
        return measurement_missing((None, "IfcStairFlight.NumberOfRisers"))
    minimum, ordinary, exception = RISER_LIMITS
    return dimension(
        (count, "IfcStairFlight.NumberOfRisers"),
        "подъёмов",
        minimum=minimum,
        maximum=exception if use == "exception" else ordinary,
    )


def _egress_slope(flight: entity_instance) -> CheckResult:
    if not tagged_use(flight, EGRESS_USES):
        return UNMATCHED
    sports = declared_bool(flight, "SportsStandFlight")
    if sports is None:
        return missing("sports_stand:unknown", f"{INPUTS}.SportsStandFlight")
    if sports:
        return NOT_APPLICABLE
    rise, going = SLOPE_LIMITS
    return _check_slope(flight, rise / going)


RULES = (
    rule(
        STANDARD,
        PORCH,
        "Габариты лестницы и площадки крыльца",
        ("residential",),
        "IfcStair",
        ("IfcRelAggregates", "ClearWidth", "ClearDepth", "HasCanopyOverSteps"),
        _porch,
    ),
    table_id(
        rule(
            STANDARD,
            FLIGHT,
            "Ширина и уклон маршей жилого дома",
            ("residential",),
            "IfcStairFlight",
            ("Назначение", "ClearWidth", "RiserHeight", "TreadLength"),
            _residential_flight,
        ),
        6,
    ),
    rule(
        PUBLIC_STANDARD,
        RISERS,
        "Число подъёмов между площадками",
        PUBLIC_TYPES,
        "IfcStairFlight",
        ("Назначение", "NumberOfRisers"),
        _riser_count,
    ),
    rule(
        PUBLIC_STANDARD,
        SLOPE,
        "Уклон эвакуационного лестничного марша",
        PUBLIC_TYPES,
        "IfcStairFlight",
        ("Назначение", "SportsStandFlight", "RiserHeight", "TreadLength"),
        _egress_slope,
    ),
)
