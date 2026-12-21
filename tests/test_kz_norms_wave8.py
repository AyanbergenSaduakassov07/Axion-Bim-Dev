"""Known-answer IFC inputs for corridor, vestibule and exit-count checks."""

from pathlib import Path

import pytest
import yaml

from axiom.rules.kz_norms import NORM_RULES, run_norms
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_wave6 import Value, _declare
from tests.test_topology_egress import Builder

ROOT = Path(__file__).resolve().parents[1]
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
            "CorridorLength": 31.0,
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


def test_group_cell_with_two_doors_into_one_corridor_is_not_a_failure() -> None:
    builder = Builder()
    builder.building.ObjectType = "preschool"
    unit, corridor = builder.space("group unit"), builder.space("corridor")
    _declare(unit, {"PreschoolDispersedExits": True, "ExitsAreDispersed": True})
    _declare(corridor, {"PreschoolDispersedExits": False})
    builder.door(unit, corridor)
    builder.door(unit, corridor)
    builder.door(corridor, external=True)
    result = run_norms(builder.m, 42)
    assert result.counts[f"KZ-NORM-{PUBLIC}-4.2.2.1"].get("insufficient_data") == 1
    assert "fail" not in result.counts[f"KZ-NORM-{PUBLIC}-4.2.2.1"]


def test_door_to_dead_end_room_is_not_a_second_exit() -> None:
    builder = Builder()
    builder.building.ObjectType = "preschool"
    unit, closet = builder.space("group unit"), builder.space("closet")
    _declare(unit, {"PreschoolDispersedExits": True, "ExitsAreDispersed": True})
    builder.door(unit, external=True)
    _declare(closet, {"PreschoolDispersedExits": False})
    builder.door(unit, closet)
    assert run_norms(builder.m, 42).counts[f"KZ-NORM-{PUBLIC}-4.2.2.1"].get("fail") == 1


def _counts(use: str, document: str, clause: str, ifc_class: str, values: dict[str, Value]) -> dict[str, int]:
    model, building = _fixture(use)
    _declare(_part(building, ifc_class), values)
    return run_norms(model, 42).counts[f"KZ-NORM-{document}-{clause}"]


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"Corridor": True, "CorridorLength": 20.0}, "not_applicable"),  # no ward evidence: 4.2.14 owns it
        ({"Corridor": True, "CorridorLength": 60.0, "WardCorridor": False}, "not_applicable"),
        ({"Corridor": True, "CorridorLength": 61.0, "WardCorridor": False}, "insufficient_data"),
    ],
)
def test_public_corridor_sections_apply_only_to_long_or_ward_corridors(
    values: dict[str, Value], status: str
) -> None:
    assert _counts("school", PUBLIC, "4.2.2.56", "IfcSpace", values) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"CorridorLength": 25.0}, "pass"),  # short corridor: no partition checks
        ({"IsGallery": True}, "pass"),
        ({"CorridorLength": 31.0, "MaxCorridorSectionLength": 30.0}, "insufficient_data"),  # door flag absent
        (
            {"CorridorLength": 31.0, "MaxCorridorSectionLength": 31.0, "HasSelfClosingSectionDoors": True},
            "fail",
        ),
        ({"IsGallery": True, "MaxStairLiftSpacing": 80.01}, "fail"),  # 40/80 m always apply
        ({}, "insufficient_data"),
    ],
)
def test_residential_partitions_only_for_corridors_over_30_m(values: dict[str, Value], status: str) -> None:
    base: dict[str, Value] = {
        "ResidentialCorridorGallery": True,
        "MaxApartmentToStairLiftDistance": 40.0,
        "MaxStairLiftSpacing": 80.0,
    }
    assert _counts("residential", HOME, "4.2.32", "IfcSpace", {**base, **values}) == {status: 1}


def test_glazing_ban_does_not_apply_to_galleries() -> None:
    values: dict[str, Value] = {
        "H1AirZonePassage": True,
        "AirZoneClearWidth": 1.2,
        "AirZoneGuardHeight": 1.2,
        "AirZoneDoorAxisSpacing": 2.2,
        "StairwellHasOnlyHeatingEquipment": True,
        "AirZoneHasGlazing": True,
    }
    assert _counts("residential", HOME, "4.2.30", "IfcSpace", values) == {"fail": 1}
    assert _counts("residential", HOME, "4.2.30", "IfcSpace", {**values, "AirZoneIsGallery": True}) == {
        "pass": 1
    }


@pytest.mark.parametrize(
    ("use", "document", "clause", "values"),
    [
        ("public", PUBLIC, "4.1.12", {"ThroughPassageCase": "other"}),
        ("public", PUBLIC, "4.2.2.63", {"SmokeFreeStairDoorPair": True, "FireDesignBuildingHeight": 27.99}),
        ("public", ACCESS, "4.3.2.2", {"AccessibleEntranceSurface": "other"}),
    ],
)
def test_not_applicable_branches(use: str, document: str, clause: str, values: dict[str, Value]) -> None:
    assert _counts(use, document, clause, "IfcSpace", values) == {"not_applicable": 1}


def test_rule_ids_are_unique_and_each_implemented_row_has_one_rule() -> None:
    ids = [rule.meta.id for rule in NORM_RULES]
    assert len(ids) == len(set(ids))
    register = yaml.safe_load((ROOT / "standards/kz/norm-register.yaml").read_text(encoding="utf-8"))
    implemented = [
        row["implemented"] for doc in register["documents"] for row in doc["clauses"] if "implemented" in row
    ]
    assert sorted(implemented) == sorted(set(implemented))
    assert set(implemented) <= set(ids)
