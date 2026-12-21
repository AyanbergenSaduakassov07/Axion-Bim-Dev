"""Known-answer IFC inputs for corridor, vestibule and exit-count checks."""

import pytest

from axiom.rules.kz_norms import run_norms
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_wave6 import Value, _declare
from tests.test_topology_egress import Builder

PUBLIC = "3.02-107-2014"
HEALTH = "3.02-113-2014"
HOME = "3.02-101-2012"
ACCESS = "3.06-101-2012"

type Case = tuple[str, str, str, str, dict[str, Value], str, Value, Value]

CASES: tuple[Case, ...] = (
    (
        HEALTH,
        "4.2.14",
        "healthcare",
        "IfcSpace",
        {"WardCorridor": True, "HasType2FirePartitions": True},
        "MaxCorridorSectionLength",
        42.0,
        42.01,
    ),
    (
        PUBLIC,
        "4.2.2.56",
        "public",
        "IfcSpace",
        {"Corridor": True, "WardCorridor": False, "CorridorLength": 61.0, "HasSelfClosingSectionDoors": True},
        "MaxCorridorSectionLength",
        60.0,
        60.01,
    ),
    (
        PUBLIC,
        "4.2.2.56",
        "healthcare",
        "IfcSpace",
        {
            "Corridor": True,
            "WardCorridor": True,
            "CorridorLength": 61.0,
            "HasSelfClosingSectionDoors": True,
            "HasType2FirePartitions": True,
        },
        "MaxCorridorSectionLength",
        42.0,
        42.01,
    ),
    (
        HOME,
        "4.2.30",
        "residential",
        "IfcSpace",
        {
            "H1AirZonePassage": True,
            "AirZoneGuardHeight": 1.2,
            "AirZoneDoorAxisSpacing": 2.2,
            "AirZoneHasGlazing": False,
            "StairwellHasOnlyHeatingEquipment": True,
        },
        "AirZoneClearWidth",
        1.2,
        1.19,
    ),
    (
        HOME,
        "4.2.32",
        "residential",
        "IfcSpace",
        {
            "ResidentialCorridorGallery": True,
            "MaxApartmentToStairLiftDistance": 40.0,
            "MaxStairLiftSpacing": 80.0,
            "HasSelfClosingSectionDoors": True,
        },
        "MaxCorridorSectionLength",
        30.0,
        30.01,
    ),
    (
        HOME,
        "4.6.11",
        "residential",
        "IfcOpeningElement",
        {"AccessibleStairwellOpening": True},
        "ClearWidth",
        0.9,
        0.89,
    ),
    (
        PUBLIC,
        "4.1.12",
        "public",
        "IfcSpace",
        {"ThroughPassageCase": "vehicle", "ThroughClearWidth": 3.5},
        "ThroughClearHeight",
        4.25,
        4.24,
    ),
    (
        PUBLIC,
        "4.1.12",
        "public",
        "IfcSpace",
        {"ThroughPassageCase": "stairwell_pair"},
        "StairwellThroughPassageSpacing",
        100.0,
        100.01,
    ),
    (
        PUBLIC,
        "4.2.2.63",
        "public",
        "IfcSpace",
        {"SmokeFreeStairDoorPair": True, "FireDesignBuildingHeight": 28.0},
        "StairDoorAxisSpacing",
        2.5,
        2.49,
    ),
    (
        ACCESS,
        "4.3.2.2",
        "public",
        "IfcSpace",
        {"AccessibleEntranceSurface": "ramped_landing", "EntranceClearWidth": 2.2, "EntranceClearDepth": 2.2},
        "EntranceCrossfallPercent",
        1,
        0,
    ),
    (
        ACCESS,
        "4.3.2.2",
        "public",
        "IfcSpace",
        {"AccessibleEntranceSurface": "vestibule"},
        "EntranceCrossfallPercent",
        2,
        3,
    ),
    (
        ACCESS,
        "4.3.2.39",
        "public",
        "IfcSpace",
        {"FurnishedAccessiblePassage": True},
        "FurnishedPassageClearWidth",
        1.2,
        1.19,
    ),
)


@pytest.mark.parametrize("case", CASES, ids=[f"{row[0]}-{row[1]}-{i}" for i, row in enumerate(CASES)])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data"])
def test_dimension_rule(case: Case, status: str) -> None:
    document, clause, use, ifc_class, scope, key, limit, bad = case
    model, building = _fixture(use)
    element = _part(building, ifc_class)
    values = dict(scope)
    if status != "insufficient_data":
        values[key] = limit if status == "pass" else bad
    _declare(element, values)

    result = run_norms(model, 42)
    rule_id = f"KZ-NORM-{document}-{clause}"
    assert result.counts[rule_id] == {status: 1}
    if status != "pass":
        (finding,) = [finding for finding in result.findings if finding.rule_id == rule_id]
        assert finding.evidence["register_row_id"].endswith(f" {clause}")
        assert finding.evidence["review"] == "draft"
        assert finding.expected


@pytest.mark.parametrize(
    ("exits", "uncertain", "status"),
    [(2, False, "pass"), (1, False, "fail"), (1, True, "insufficient_data"), (2, True, "pass")],
)
def test_preschool_separate_exits(exits: int, uncertain: bool, status: str) -> None:
    builder = Builder()
    builder.building.ObjectType = "preschool"
    unit = builder.space("group unit")
    _declare(unit, {"PreschoolDispersedExits": True, "ExitsAreDispersed": True})
    for _ in range(exits):
        builder.door(unit, external=True)
    if uncertain:
        builder.door(unit)
    result = run_norms(builder.m, 42)
    assert result.counts[f"KZ-NORM-{PUBLIC}-4.2.2.1"] == {status: 1}


def test_confirmed_air_zone_width_failure_beats_missing_guard_and_spacing() -> None:
    model, building = _fixture("residential")
    _declare(_part(building, "IfcSpace"), {"H1AirZonePassage": True, "AirZoneClearWidth": 1.19})
    assert run_norms(model, 42).counts[f"KZ-NORM-{HOME}-4.2.30"] == {"fail": 1}


@pytest.mark.parametrize(("dispersed", "status"), [(None, "insufficient_data"), (False, "fail")])
def test_two_exits_alone_do_not_verify_dispersal(dispersed: bool | None, status: str) -> None:
    builder = Builder()
    builder.building.ObjectType = "preschool"
    unit = builder.space("group unit")
    values: dict[str, Value] = {"PreschoolDispersedExits": True}
    if dispersed is not None:
        values["ExitsAreDispersed"] = dispersed
    _declare(unit, values)
    builder.door(unit, external=True)
    builder.door(unit, external=True)
    assert run_norms(builder.m, 42).counts[f"KZ-NORM-{PUBLIC}-4.2.2.1"] == {status: 1}


def test_graph_is_rebuilt_after_model_changes() -> None:
    builder = Builder()
    builder.building.ObjectType = "preschool"
    unit = builder.space("group unit")
    _declare(unit, {"PreschoolDispersedExits": True, "ExitsAreDispersed": True})
    builder.door(unit, external=True)
    rule_id = f"KZ-NORM-{PUBLIC}-4.2.2.1"
    assert run_norms(builder.m, 42).counts[rule_id] == {"fail": 1}
    builder.door(unit, external=True)
    assert run_norms(builder.m, 42).counts[rule_id] == {"pass": 1}
