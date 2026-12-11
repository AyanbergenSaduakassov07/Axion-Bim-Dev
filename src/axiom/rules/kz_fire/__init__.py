"""Advisory fire-safety checks for СП РК 2.02-101-2022 (evacuation exits and stairs), on IFC data only.

Exit widths are screened against the 0.9 m floor and the 1.2 m occupancy case of §5.2.2. Stair flight
widths also screen the storey occupancy and functional fire class cases of §5.3.9. The reviewer
confirms the recorded functional fire class and which stair flights serve evacuation.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from functools import cache, partial
from pathlib import Path

import ifcopenshell

from axiom.findings import CheckStatus, Finding
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, Rule, ruleset_version
from axiom.rules.kz_mgn import DOOR_PSET

from . import stairs
from .common import (
    FUNCTIONAL_CLASS_PROPERTY,
    SPACE_OCCUPANCY_PSET,
    STANDARD,
    _building_fire_data,
    _greater,
    _meta,
    _result,
    log,
)
from .corridors import _corridor_size
from .exit_count import _exit_count, _has_fire_exit_data
from .exits import (
    _apartment_travel_distance,
    _exit_height,
    _exit_spacing,
    _exit_width,
    _occupancy_exit_width,
    _residential_corridor_section,
    _travel_targets,
)
from .railings import _stair_guard
from .stairs import (
    HEADROOM_MIN_M,
    RISER_MAX_M,
    TREAD_MIN_M,
    _base_stair_width,
    _class_stair_width,
    _landing_length,
    _occupancy_stair_width,
    _stair_check,
)

FIRE_RULES = (
    Rule(
        _meta(
            "KZ-FIRE-001",
            "Evacuation exit clear width (0.90 m floor)",
            "5.2.2",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearWidth or IfcDoor.OverallWidth"),
        ),
        _exit_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-002",
            "Evacuation exit height",
            "5.2.1, 5.2.3",
            ("IfcDoor",),
            (f"{DOOR_PSET}.FireExit", "ClearHeight or IfcDoor.OverallHeight"),
        ),
        _exit_height,
    ),
    Rule(
        _meta(
            "KZ-FIRE-003",
            "Stair tread screening for evacuation",
            "5.3.11",
            ("IfcStairFlight",),
            ("TreadLength",),
        ),
        _stair_check(
            "TreadLength",
            "5.3.11",
            "tread",
            f"Tread > {TREAD_MIN_M:g} m on evacuation stairs",
            lambda v: _greater(v, TREAD_MIN_M),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-004",
            "Stair riser screening for evacuation",
            "5.3.12",
            ("IfcStairFlight",),
            ("RiserHeight",),
        ),
        _stair_check(
            "RiserHeight",
            "5.3.12",
            "riser",
            f"Riser ≤ {RISER_MAX_M:g} m on evacuation stairs",
            lambda v: not _greater(v, RISER_MAX_M),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-005",
            "Stair flight width screening for evacuation",
            "5.3.9",
            ("IfcStairFlight",),
            ("Body geometry", "NumberOfTreads", "TreadLength"),
        ),
        _base_stair_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-006",
            "Stair headroom screening for evacuation",
            "5.3.17",
            ("IfcStairFlight",),
            ("Headroom",),
        ),
        _stair_check(
            "Headroom",
            "5.3.17",
            "headroom",
            f"Headroom ≥ {HEADROOM_MIN_M:g} m above evacuation stairs",
            lambda v: not _greater(HEADROOM_MIN_M, v),
        ),
    ),
    Rule(
        _meta(
            "KZ-FIRE-007",
            "Evacuation exit clear width (1.2 m occupancy case)",
            "5.2.2",
            ("IfcDoor",),
            (
                f"{DOOR_PSET}.FireExit",
                "IfcRelSpaceBoundary relating an IfcSpace to the door",
                f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                "ClearWidth or IfcDoor.OverallWidth",
            ),
        ),
        _occupancy_exit_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-008",
            "Stair flight width 1.35 m (storey occupancy over 200)",
            "5.3.9",
            ("IfcStairFlight",),
            (
                "IfcBuildingStorey.Elevation",
                "IfcRelAggregates decomposing storeys into IfcSpace",
                f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                "Body geometry",
                "NumberOfTreads",
                "TreadLength",
            ),
        ),
        _occupancy_stair_width,
    ),
    Rule(
        _meta(
            "KZ-FIRE-009",
            "Evacuation exit spacing within a room or corridor",
            "5.2.9",
            ("IfcSpace",),
            (
                "IfcRelSpaceBoundary relating the space to each IfcDoor",
                f"{DOOR_PSET}.FireExit",
                "Space footprint geometry",
                "Door placements and project length unit",
            ),
        ),
        _exit_spacing,
    ),
    Rule(
        _meta(
            "KZ-FIRE-010",
            "Evacuation flight width by functional class",
            "5.3.9",
            ("IfcStairFlight",),
            (
                FUNCTIONAL_CLASS_PROPERTY,
                "IfcBuildingStorey.Elevation (Ф4.1)",
                "Body geometry",
                "NumberOfTreads",
                "TreadLength",
            ),
        ),
        _class_stair_width,
    ),
    Rule(
        replace(
            _meta(
                "KZ-FIRE-011",
                "Intermediate landing length in a straight stair",
                "5.3.16",
                ("IfcSlab",),
                (
                    "LANDING predefined type",
                    "IfcStair aggregation",
                    "Landing and flight body geometry",
                    "Project length unit",
                ),
            ),
            description=(
                f"Advisory check against {STANDARD} §5.3.16 for intermediate landings in straight runs. "
                "Dog-leg and quarter-turn stairs are not applicable."
            ),
        ),
        _landing_length,
    ),
    Rule(
        _meta(
            "KZ-FIRE-012",
            "Residential corridor section length",
            "Д.5",
            ("IfcSpace",),
            ("IfcSpace.Name, LongName or ObjectType", FUNCTIONAL_CLASS_PROPERTY, "Space footprint geometry"),
        ),
        _residential_corridor_section,
    ),
    Rule(
        _meta(
            "KZ-FIRE-015",
            "Corridor clear height and width",
            "5.3.1, 5.3.2",
            ("IfcSpace",),
            (
                "IfcSpace.Name, LongName or ObjectType",
                "Space footprint and body geometry",
                "Qto_SpaceBaseQuantities.FinishCeilingHeight or Height",
                "Door space boundaries",
                f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                FUNCTIONAL_CLASS_PROPERTY,
            ),
        ),
        _corridor_size,
    ),
    Rule(
        _meta(
            "KZ-FIRE-016",
            "Evacuation stair guard screening",
            "5.3.7",
            ("IfcStair",),
            ("Stair or flight body geometry", "IfcRailing relationships or same-storey footprints"),
        ),
        _stair_guard,
    ),
    Rule(
        _meta(
            "KZ-FIRE-013",
            "Apartment or dormitory door travel distance screen",
            "Д.6",
            ("IfcDoor",),
            (
                FUNCTIONAL_CLASS_PROPERTY,
                "Door space boundaries and corridor labels",
                "Door placement and storey",
                "Stair flight geometry or Pset_DoorCommon.IsExternal and exterior door placement",
                "Project length unit",
            ),
        ),
        _apartment_travel_distance,
    ),
    Rule(
        replace(
            _meta(
                "KZ-FIRE-014",
                "Minimum evacuation exits per room",
                "5.2.4",
                ("IfcSpace",),
                (
                    f"{SPACE_OCCUPANCY_PSET}.OccupancyNumber",
                    FUNCTIONAL_CLASS_PROPERTY,
                    "IfcBuildingStorey.Elevation",
                    "IfcRelSpaceBoundary",
                    f"{DOOR_PSET}.FireExit",
                ),
            ),
            description=f"Advisory room exit-count check against {STANDARD} §5.2.4.",
        ),
        _exit_count,
    ),
)
FIRE_RULE_IDS = frozenset(r.meta.id for r in FIRE_RULES)


def run_fire(ifc_path: Path, model_id: int) -> AuditOutput:
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    read_occupancy = cache(partial(stairs._storey_occupancy, model))
    read_buildings = cache(partial(_building_fire_data, model))
    read_targets = cache(_travel_targets)
    has_fire_exit_data = cache(partial(_has_fire_exit_data, model))
    for meta, rule_check in FIRE_RULES:
        check = rule_check
        if rule_check is _occupancy_stair_width:
            check = partial(rule_check, read_occupancy=read_occupancy)
        elif rule_check in (_class_stair_width, _residential_corridor_section, _corridor_size):
            check = partial(rule_check, read_buildings=read_buildings)
        elif rule_check is _apartment_travel_distance:
            check = partial(rule_check, read_buildings=read_buildings, read_targets=read_targets)
        elif rule_check is _exit_count:
            check = partial(rule_check, read_buildings=read_buildings, has_fire_exit_data=has_fire_exit_data)
        tally: Counter = Counter()
        for ifc_class in meta.applies_to:
            for element in model.by_type(ifc_class):
                try:
                    result = check(element)
                except Exception as exc:  # noqa: BLE001 - isolate malformed evidence to this element
                    log.warning("rule %s failed on #%s: %s", meta.id, element.id(), exc)
                    result = _result(
                        CheckStatus.ERROR,
                        meta.source.clause or "",
                        "rule:error",
                        meta.name,
                        "Could not read the IFC measurement.",
                    )
                tally[result.status.value] += 1
                if result.status in REPORTED:
                    findings.append(_finding(model_id, meta, element, result))
        counts[meta.id] = dict(tally) or {CheckStatus.NOT_APPLICABLE.value: 1}
    return AuditOutput(
        tuple(findings), counts, ruleset_version(FIRE_RULES), tuple(r.meta for r in FIRE_RULES)
    )
