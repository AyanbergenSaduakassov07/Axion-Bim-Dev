"""Declared passage dimensions and graph-based exit counts from the wave-8 register."""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import cache, partial

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _greater
from axiom.topology import (
    OUTSIDE,
    UNKNOWN,
    Reach,
    SpaceGraph,
    build_graph,
    independent_exits,
    route_to_outside,
)

from .common import (
    ACCESS_STANDARD,
    HEALTHCARE_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    NormRule,
    dimension,
    missing,
    rule,
)
from .geometry5 import ACCESS_TYPES
from .geometry6 import _condition, _scoped
from .measure import INPUTS, checks, declared_bool, declared_length
from .residential import STANDARD as RESIDENTIAL_STANDARD

BOUNDARIES = "IfcRelSpaceBoundary с InternalOrExternalBoundary"


def _minimum(key: str, limit: float, element: entity_instance) -> CheckResult:
    return dimension(declared_length(element, key), "м", minimum=limit)


def _maximum(key: str, limit: float, element: entity_instance) -> CheckResult:
    return dimension(declared_length(element, key), "м", maximum=limit)


def _ward_sections(space: entity_instance) -> CheckResult:
    length = declared_length(space, "CorridorLength")[0]
    if length is not None and not _greater(length, 42):
        return PASS  # a corridor of 42 m or less needs no section division
    return checks(
        _maximum("MaxCorridorSectionLength", 42, space),
        _condition(space, "HasType2FirePartitions"),
    )


def _public_sections(space: entity_instance) -> CheckResult:
    length, source = declared_length(space, "CorridorLength")
    ordinary = missing("measurement:unknown", source) if length is None else PASS
    if length is not None and _greater(length, 60):
        ordinary = checks(
            _maximum("MaxCorridorSectionLength", 60, space),
            _condition(space, "HasSelfClosingSectionDoors"),
        )
    if declared_bool(space, "WardCorridor"):  # an undeclared ward flag is not ward evidence: 4.2.14 owns it
        return checks(ordinary, _ward_sections(space))
    return ordinary if length is None or _greater(length, 60) else NOT_APPLICABLE


def _h1_passage(space: entity_instance) -> CheckResult:
    return checks(
        _minimum("AirZoneClearWidth", 1.2, space),
        _minimum("AirZoneGuardHeight", 1.2, space),
        _minimum("AirZoneDoorAxisSpacing", 2.2, space),
        # the glazing ban names balconies and loggias only, not galleries
        PASS if declared_bool(space, "AirZoneIsGallery") else _condition(space, "AirZoneHasGlazing", False),
        _condition(space, "StairwellHasOnlyHeatingEquipment"),
    )


def _residential_corridor(space: entity_instance) -> CheckResult:
    distances = checks(
        _maximum("MaxApartmentToStairLiftDistance", 40, space),
        _maximum("MaxStairLiftSpacing", 80, space),
    )
    if declared_bool(space, "IsGallery"):  # the partition rule names corridors, not galleries
        return distances
    length, source = declared_length(space, "CorridorLength")
    if length is None:
        return checks(distances, missing("measurement:unknown", source))
    if not _greater(length, 30):
        return distances
    return checks(
        distances,
        _maximum("MaxCorridorSectionLength", 30, space),
        _condition(space, "HasSelfClosingSectionDoors"),
    )


def _stairwell_opening(element: entity_instance) -> CheckResult:
    width = declared_length(element, "ClearWidth", "Pset_DoorCommon", "Qto_DoorBaseQuantities")
    return dimension(width, "м", minimum=0.9)


def _through_passage(space: entity_instance) -> CheckResult:
    case = get_pset(space, INPUTS, "ThroughPassageCase")
    if case == "vehicle":
        return checks(
            _minimum("ThroughClearWidth", 3.5, space),
            _minimum("ThroughClearHeight", 4.25, space),
        )
    if case == "stairwell_pair":
        return _maximum("StairwellThroughPassageSpacing", 100, space)
    return NOT_APPLICABLE if case == "other" else UNMATCHED


def _smoke_free_door_axes(space: entity_instance) -> CheckResult:
    height, source = declared_length(space, "FireDesignBuildingHeight")
    if height is None:
        return missing("measurement:unknown", source)
    if _greater(28, height):
        return NOT_APPLICABLE
    return _minimum("StairDoorAxisSpacing", 2.5, space)


def _entrance_surface(space: entity_instance) -> CheckResult:
    case = get_pset(space, INPUTS, "AccessibleEntranceSurface")
    if case not in ("ramped_landing", "entrance_landing", "vestibule"):
        return NOT_APPLICABLE if case == "other" else UNMATCHED
    value = get_pset(space, INPUTS, "EntranceCrossfallPercent")
    source = f"{INPUTS}.EntranceCrossfallPercent"
    crossfall = value if type(value) in (int, float) and math.isfinite(value) else None
    slope = dimension((crossfall, source), "%", minimum=1, maximum=2)
    if case != "ramped_landing":
        return slope
    return checks(
        _minimum("EntranceClearWidth", 2.2, space),
        _minimum("EntranceClearDepth", 2.2, space),
        slope,
    )


def _exit_passages(graph: SpaceGraph, space_id: str) -> int:
    """Distinct passages of the space whose far side is outside or reaches outside without this space."""
    rest = SpaceGraph(
        graph.spaces - {space_id},
        tuple(edge for edge in graph.edges if space_id not in (edge.a, edge.b)),
        graph.incomplete,
    )
    return len(
        {
            edge.element_id
            for other, edge in graph.adjacency().get(space_id, ())
            if other == OUTSIDE
            or (other not in (UNKNOWN, space_id) and route_to_outside(rest, other).reach is Reach.YES)
        }
    )


def preschool_exits(
    space: entity_instance, *, graph_for: Callable[[entity_instance], SpaceGraph]
) -> CheckResult:
    scope = declared_bool(space, "PreschoolDispersedExits")
    if scope is None:
        return UNMATCHED
    if not scope:
        return NOT_APPLICABLE
    graph = graph_for(space)
    count = independent_exits(graph, space.GlobalId)
    if count.count >= 2:
        return _condition(space, "ExitsAreDispersed")
    # two passages into one corridor are two exits: disjoint routes are stricter than the quote
    if _exit_passages(graph, space.GlobalId) >= 2:
        return missing("property:unknown", f"{INPUTS}.ExitsAreDispersed")
    if count.lower_bound:
        return missing("exits:unknown", BOUNDARIES)
    return CheckResult(
        CheckStatus.FAIL,
        "exits:count",
        "≥ 2",
        str(count.count),
        "Недостаточно независимых эвакуационных выходов.",
        {"exit_count": count.count, "minimum": 2, "lower_bound": False},
    )


def _preschool_rule(graph_for: Callable[[entity_instance], SpaceGraph]) -> NormRule:
    return rule(
        PUBLIC_STANDARD,
        "4.2.2.1",
        "Два рассредоточенных выхода из помещений и площадок дошкольной организации",
        ("preschool",),
        "IfcSpace",
        ("PreschoolDispersedExits", "ExitsAreDispersed", BOUNDARIES),
        partial(preschool_exits, graph_for=graph_for),
    )


_CORRIDOR_RULES = (
    rule(
        HEALTHCARE_STANDARD,
        "4.2.14",
        "Разделение коридоров палатных корпусов",
        ("healthcare",),
        "IfcSpace",
        ("WardCorridor", "CorridorLength", "HasType2FirePartitions", "MaxCorridorSectionLength"),
        partial(_scoped, "WardCorridor", _ward_sections),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.56",
        "Длина участков коридоров между перегородками",
        PUBLIC_TYPES,
        "IfcSpace",
        (
            "Corridor",
            "CorridorLength",
            "WardCorridor",
            "MaxCorridorSectionLength",
            "HasSelfClosingSectionDoors",
            "HasType2FirePartitions",
        ),
        partial(_scoped, "Corridor", _public_sections),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.30",
        "Габариты наружной воздушной зоны лестничной клетки Н1",
        ("residential",),
        "IfcSpace",
        (
            "H1AirZonePassage",
            "AirZoneClearWidth",
            "AirZoneGuardHeight",
            "AirZoneDoorAxisSpacing",
            "AirZoneHasGlazing",
            "AirZoneIsGallery",
            "StairwellHasOnlyHeatingEquipment",
        ),
        partial(_scoped, "H1AirZonePassage", _h1_passage),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.32",
        "Длины путей и участков коридоров жилого здания",
        ("residential",),
        "IfcSpace",
        (
            "ResidentialCorridorGallery",
            "IsGallery",
            "CorridorLength",
            "MaxApartmentToStairLiftDistance",
            "MaxStairLiftSpacing",
            "MaxCorridorSectionLength",
            "HasSelfClosingSectionDoors",
        ),
        partial(_scoped, "ResidentialCorridorGallery", _residential_corridor),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.6.11",
        "Ширина проёмов на лестничную клетку",
        ("residential",),
        ("IfcDoor", "IfcOpeningElement"),
        ("AccessibleStairwellOpening", "ClearWidth"),
        partial(_scoped, "AccessibleStairwellOpening", _stairwell_opening),
    ),
    rule(
        PUBLIC_STANDARD,
        "4.1.12",
        "Габариты сквозных проездов и расстояния между сквозными проходами",
        PUBLIC_TYPES,
        "IfcSpace",
        ("ThroughPassageCase", "ThroughClearWidth", "ThroughClearHeight", "StairwellThroughPassageSpacing"),
        _through_passage,
    ),
    rule(
        PUBLIC_STANDARD,
        "4.2.2.63",
        "Расстояние между осями дверей у незадымляемой лестничной клетки",
        PUBLIC_TYPES,
        "IfcSpace",
        ("SmokeFreeStairDoorPair", "FireDesignBuildingHeight", "StairDoorAxisSpacing"),
        partial(_scoped, "SmokeFreeStairDoorPair", _smoke_free_door_axes),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.2",
        "Габариты входной площадки и поперечный уклон площадки и тамбура",
        ACCESS_TYPES,
        "IfcSpace",
        ("AccessibleEntranceSurface", "EntranceClearWidth", "EntranceClearDepth", "EntranceCrossfallPercent"),
        _entrance_surface,
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.39",
        "Ширина прохода между оборудованием и мебелью",
        ACCESS_TYPES,
        "IfcSpace",
        ("FurnishedAccessiblePassage", "FurnishedPassageClearWidth"),
        partial(_scoped, "FurnishedAccessiblePassage", partial(_minimum, "FurnishedPassageClearWidth", 1.2)),
    ),
)

RULES = (*_CORRIDOR_RULES, _preschool_rule(lambda space: build_graph(space.file)))


def rules_for(
    model: ifcopenshell.file, graph: Callable[[], SpaceGraph] | None = None
) -> tuple[NormRule, ...]:
    """Rules bound to one cached graph of `model`, so the graph is rebuilt per run."""
    shared = graph or cache(partial(build_graph, model))
    return (*_CORRIDOR_RULES, _preschool_rule(lambda _space: shared()))
