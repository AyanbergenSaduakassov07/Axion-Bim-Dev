"""Known-answer IFC inputs for the wave 12 declared-scope checks."""

import ifcopenshell.api
import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, geometry12, properties12, run_norms
from tests.test_kz_mgn import _element, _pset
from tests.test_kz_norms import REGISTER, _fixture, _part

ACCESS = "3.06-101-2012"
HOME = "3.02-101-2012"
PRESCHOOL = "3.02-110-2012"
HEALTH = "3.02-113-2014"
EVAC = "2.02-01-2023"
FIRE = "3.02-07-2014"
INPUTS = "Axiom_KzNorm"
UNITLESS = {"SiteAreaHectares", "ApartmentAreaOnStorey"}

type Value = bool | int | float | str
type Case = tuple[str, str, str, str, dict[str, Value], str, Value, Value]

CASES: tuple[Case, ...] = (
    (
        HEALTH,
        "4.3.1.10",
        "healthcare",
        "IfcBuilding",
        {"HealthcareFireRoads": True, "RoadsOnBothLongSides": True, "FireRoadMaxDistance": 8.0},
        "FireRoadMinDistance",
        5.0,
        4.9,
    ),
    (
        HEALTH,
        "4.3.1.25",
        "healthcare",
        "IfcBuilding",
        {"SitePath3To6Percent": True, "LevelSectionInterval": 100.0},
        "LevelSectionLength",
        6.0,
        5.9,
    ),
    (
        PRESCHOOL,
        "4.2.3",
        "preschool",
        "IfcBuilding",
        {"SpecialCorrectionalSite": True},
        "SiteAreaHectares",
        2.2,
        2.1,
    ),
    (
        ACCESS,
        "4.3.1.11",
        "public",
        "IfcBuilding",
        {"SitePedestrianPath": True, "PathLevelDifference": 0.05},
        "HasPathRamp",
        True,
        False,
    ),
    (
        HOME,
        "4.2.25",
        "residential",
        "IfcBuildingStorey",
        {"ResidentialStoreyExits": True, "ApartmentAreaOnStorey": 600.0},
        "EvacuationExitCount",
        2,
        1,
    ),
    (
        HOME,
        "4.2.26",
        "residential",
        "IfcBuildingStorey",
        {"GalleryCorridorStorey": True, "BuildingStoreyCount": 9, "ApartmentAreaOnStorey": 500.0},
        "Type1StairExitCount",
        2,
        1,
    ),
    (
        HOME,
        "4.4.4.24",
        "residential",
        "IfcSpace",
        {"SlopedCeilingRoom": True},
        "AreaBelow2_5mPercent",
        50,
        51,
    ),
    (EVAC, "5.3.32", "public", "IfcSpace", {"StairwellL1": True}, "GlazedOpeningEveryStorey", True, False),
    (
        EVAC,
        "5.3.33",
        "public",
        "IfcSpace",
        {"StairwellL2": True, "FullHeightLightShaft": False},
        "RoofGlazingWithFlightGap",
        True,
        False,
    ),
    (EVAC, "5.3.19", "public", "IfcStair", {"Type3Stair": True}, "LandingAtExitLevels", True, False),
    (
        EVAC,
        "5.3.17",
        "public",
        "IfcStair",
        {"BasementStair": True},
        "DischargesToType2LinkedVestibule",
        False,
        True,
    ),
    (
        FIRE,
        "5.3.2.5",
        "public",
        "IfcSpace",
        {"SharedBelowAboveStairwell": True, "SeparateBelowGradeExit": True, "SolidFirePartitionType1": True},
        "SeparationHeightStoreys",
        1,
        0,
    ),
    (
        HOME,
        "4.2.22",
        "residential",
        "IfcDoor",
        {"EgressExitDoor": True},
        "OpensInEgressDirection",
        True,
        False,
    ),
    (
        PRESCHOOL,
        "4.4.4.19",
        "preschool",
        "IfcSpace",
        {"PreschoolMainRoom": True, "GroupRoom": False},
        "DaylightNonUniformity",
        5,
        6,
    ),
    (
        ACCESS,
        "4.3.2.23",
        "public",
        "IfcRamp",
        {"AccessibleRamp": True, "StructureNonCombustible": True, "EnclosureRMinutes": 120},
        "StructureREIMinutes",
        60,
        59,
    ),
    (
        FIRE,
        "5.4.3.9",
        "public",
        "IfcSpace",
        {
            "StairwellSmokeScope": True,
            "BuildingHeight": 28.0,
            "EntranceViaLiftHall": False,
            "InInternalCornerOfWall": False,
        },
        "SmokeFree",
        True,
        False,
    ),
)


def _target(building: entity_instance, ifc_class: str) -> entity_instance:
    return building if ifc_class == "IfcBuilding" else _part(building, ifc_class)


def _declare(element: entity_instance, values: dict[str, Value]) -> None:
    model = element.file
    props = {
        key: model.createIfcReal(value)
        if key in UNITLESS
        else model.createIfcLengthMeasure(value * 1000)
        if isinstance(value, float)
        else value
        for key, value in values.items()
    }
    _pset(element, INPUTS, **props)


def _status(use: str, document: str, clause: str, ifc_class: str, values: dict[str, Value]) -> dict[str, int]:
    model, building = _fixture(use)
    _declare(_target(building, ifc_class), values)
    return run_norms(model, 42).counts[f"KZ-NORM-{document}-{clause}"]


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data"])
def test_declared_rule(case: Case, status: str) -> None:
    document, clause, use, ifc_class, scope, key, limit, bad = case
    values = dict(scope)
    if status != "insufficient_data":
        values[key] = limit if status == "pass" else bad
    assert _status(use, document, clause, ifc_class, values) == {status: 1}


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_undeclared_scope_is_not_evaluated(case: Case) -> None:
    document, clause, use, ifc_class, _, key, limit, _ = case
    assert _status(use, document, clause, ifc_class, {key: limit}) == {"not_evaluated": 1}


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_false_scope_is_not_applicable(case: Case) -> None:
    document, clause, use, ifc_class, scope, key, limit, _ = case
    flags = {name: False for name, value in scope.items() if value is True}
    assert _status(use, document, clause, ifc_class, {**scope, **flags, key: limit}) == {"not_applicable": 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"ApartmentAreaOnStorey": 500.0}, "insufficient_data"),  # emergency exit above 15 m undeclared
        ({"ApartmentAreaOnStorey": 500.0, "EmergencyExitsForApartmentsAbove15m": True}, "pass"),
        ({"ApartmentAreaOnStorey": 500.0, "EmergencyExitsForApartmentsAbove15m": False}, "fail"),
        ({"ApartmentAreaOnStorey": 500.1, "EvacuationExitCount": 1}, "fail"),
        ({"ApartmentAreaOnStorey": 500.1, "EvacuationExitCount": 2}, "pass"),
        ({"EvacuationExitCount": 1}, "insufficient_data"),
    ],
)
def test_storey_exit_count(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"ResidentialStoreyExits": True, **values}
    assert _status("residential", HOME, "4.2.25", "IfcBuildingStorey", scope) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"BuildingStoreyCount": 10, "ApartmentAreaOnStorey": 900.0}, "not_applicable"),
        # below 500 m2 the corridor-end type-3 stair exits are also required
        (
            {"BuildingStoreyCount": 9, "ApartmentAreaOnStorey": 499.9, "Type1StairExitCount": 1},
            "insufficient_data",
        ),
        (
            {
                "BuildingStoreyCount": 9,
                "ApartmentAreaOnStorey": 499.9,
                "Type1StairExitCount": 1,
                "EndExitsToType3Stairs": True,
            },
            "pass",
        ),
        ({"BuildingStoreyCount": 9, "ApartmentAreaOnStorey": 500.0, "Type1StairExitCount": 1}, "fail"),
    ],
)
def test_gallery_corridor_stairs(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"GalleryCorridorStorey": True, **values}
    assert _status("residential", HOME, "4.2.26", "IfcBuildingStorey", scope) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"AreaBelow2_5mPercent": 50}, "pass"),
        ({"AreaBelow2_5mPercent": 51}, "fail"),
        (
            {"AreaBelow2_5mPercent": 40, "CeilingSlopeAngle": 45, "MinUsableHeight": 0.5},
            "pass",
        ),  # low eaves are no failure
        ({}, "insufficient_data"),
    ],
)
def test_sloped_ceiling_share(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"SlopedCeilingRoom": True, **values}
    assert _status("residential", HOME, "4.4.4.24", "IfcSpace", scope) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"SanitaryRoom": True}, "not_applicable"),
        ({"SimultaneousOccupants": 15}, "not_applicable"),
        ({"SimultaneousOccupants": 16}, "fail"),
        ({"StorageRoomArea": 200}, "not_applicable"),
        ({"StorageRoomArea": 201}, "fail"),
        ({"OpensToType3StairLanding": True}, "not_applicable"),
        ({"FireClassF13": True}, "not_applicable"),
    ],
)
def test_door_swing_exemptions(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"EgressExitDoor": True, "OpensInEgressDirection": False, **values}
    assert _status("residential", HOME, "4.2.22", "IfcDoor", scope) == {status: 1}


def test_door_swing_undeclared_direction_needs_input_unless_exempt() -> None:
    scope: dict[str, Value] = {"EgressExitDoor": True}
    assert _status("residential", HOME, "4.2.22", "IfcDoor", scope) == {"insufficient_data": 1}
    assert _status("residential", HOME, "4.2.22", "IfcDoor", {**scope, "SanitaryRoom": True}) == {
        "not_applicable": 1
    }


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"BuildingHeight": 27.9}, "insufficient_data"),
        ({"BuildingHeight": 27.9, "SmokeFree": False}, "not_applicable"),
        ({"BuildingHeight": 28.0}, "insufficient_data"),
        ({"BuildingHeight": 28.0, "SmokeFree": True, "EntranceViaLiftHall": False}, "insufficient_data"),
        (
            {
                "BuildingHeight": 40.0,
                "SmokeFree": True,
                "EntranceViaLiftHall": False,
                "InInternalCornerOfWall": False,
            },
            "pass",
        ),
        (
            {
                "BuildingHeight": 20.0,
                "SmokeFree": True,
                "EntranceViaLiftHall": True,
                "InInternalCornerOfWall": False,
            },
            "fail",
        ),
    ],
)
def test_smoke_free_stairwell(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"StairwellSmokeScope": True, **values}
    assert _status("public", FIRE, "5.4.3.9", "IfcSpace", scope) == {status: 1}


def test_group_room_undeclared_is_insufficient_data() -> None:
    values: dict[str, Value] = {"PreschoolMainRoom": True, "DaylightNonUniformity": 5}
    assert _status("preschool", PRESCHOOL, "4.4.4.19", "IfcSpace", values) == {"insufficient_data": 1}


def test_group_room_needs_openable_share() -> None:
    base: dict[str, Value] = {"PreschoolMainRoom": True, "GroupRoom": True, "DaylightNonUniformity": 5}
    for share, status in ((50, "pass"), (49, "fail")):
        values = {**base, "OpenableWindowPercent": share}
        assert _status("preschool", PRESCHOOL, "4.4.4.19", "IfcSpace", values) == {status: 1}
    assert _status("preschool", PRESCHOOL, "4.4.4.19", "IfcSpace", base) == {"insufficient_data": 1}


def test_path_ramp_only_above_20_mm() -> None:
    values: dict[str, Value] = {"SitePedestrianPath": True, "PathLevelDifference": 0.02}
    assert _status("public", ACCESS, "4.3.1.11", "IfcBuilding", values) == {"pass": 1}


def test_rule_ids_are_registered_unique_and_implemented_once() -> None:
    ids = [rule.meta.id for rule in (*geometry12.RULES, *properties12.RULES)]
    assert len(ids) == len(set(ids)) == 16
    assert set(ids) <= {rule.meta.id for rule in NORM_RULES}
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    rows = {
        f"KZ-NORM-{doc['designation'].split()[-1]}-{row['id'].removeprefix(doc['designation']).strip()}": row
        for doc in register["documents"]
        for row in doc["clauses"]
    }
    for rule_id in ids:
        assert rows[rule_id].get("implemented") == rule_id
        assert rows[rule_id]["checkable"] in {"ifc_geometry", "ifc_property"}


def test_other_building_uses_are_skipped() -> None:
    model, building = _fixture("residential")
    _declare(building, {"HealthcareFireRoads": True, "FireRoadMinDistance": 1.0})
    result = run_norms(model, 42)
    assert not [f for f in result.findings if f.rule_id == f"KZ-NORM-{HEALTH}-4.3.1.10"]


SITE_CASES = [case for case in CASES if case[3] == "IfcBuilding"]
assert len(SITE_CASES) == 4  # 4.3.1.10, 4.3.1.25, 4.2.3, 4.3.1.11


def _site_model(
    use: str, buildings: int, *, with_site: bool = True
) -> tuple[ifcopenshell.file, entity_instance | None, *tuple[entity_instance, ...]]:
    model, first = _fixture(use)
    site = _element(model, "IfcSite") if with_site else None
    placed = [first]
    for _ in range(buildings - 1):
        extra = _element(model, "IfcBuilding")
        _pset(extra, "Pset_BuildingCommon", OccupancyType=use)
        placed.append(extra)
    if site is not None:
        ifcopenshell.api.run("aggregate.assign_object", model, products=placed, relating_object=site)
    return model, site, *placed


@pytest.mark.parametrize("case", SITE_CASES, ids=[c[1] for c in SITE_CASES])
@pytest.mark.parametrize("where", ["site", "building", "last_building"])
@pytest.mark.parametrize("status", ["pass", "fail"])
def test_site_rule_once_per_site(case: Case, where: str, status: str) -> None:
    document, clause, use, _, scope, key, limit, bad = case
    model, site, *buildings = _site_model(use, 2)
    holder = {"site": site, "building": buildings[0], "last_building": buildings[-1]}[where]
    _declare(holder, {**scope, key: limit if status == "pass" else bad})
    output = run_norms(model, 7)
    assert output.counts[f"KZ-NORM-{document}-{clause}"] == {status: 1}
    rule_id = f"KZ-NORM-{document}-{clause}"
    assert sum(f.rule_id == rule_id for f in output.findings) == (status == "fail")


@pytest.mark.parametrize("case", SITE_CASES, ids=[c[1] for c in SITE_CASES])
def test_site_flag_false_or_missing(case: Case) -> None:
    document, clause, use, _, scope, key, limit, _ = case
    model, site, *buildings = _site_model(use, 2)
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"not_evaluated": 1}
    off = {name: False for name, value in scope.items() if value is True}
    _declare(site, {**scope, **off, key: limit})
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"not_applicable": 1}


@pytest.mark.parametrize("case", SITE_CASES, ids=[c[1] for c in SITE_CASES])
def test_building_without_site_still_checked(case: Case) -> None:
    document, clause, use, _, scope, key, limit, bad = case
    model, _, *buildings = _site_model(use, 2, with_site=False)
    _declare(buildings[0], {**scope, key: bad})
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"fail": 1}


@pytest.mark.parametrize("case", SITE_CASES, ids=[c[1] for c in SITE_CASES])
@pytest.mark.parametrize("with_site", [True, False])
def test_site_buildings_declared_failure_not_masked(case: Case, with_site: bool) -> None:
    document, clause, use, _, scope, key, limit, bad = case
    rule_id = f"KZ-NORM-{document}-{clause}"
    model, _, first, second = _site_model(use, 2, with_site=with_site)
    _declare(first, {**scope, key: limit})
    _declare(second, {**scope, key: bad})
    output = run_norms(model, 7)
    assert output.counts[rule_id] == {"pass": 1, "fail": 1}
    assert sum(f.rule_id == rule_id for f in output.findings) == 1
    model, _, first, second = _site_model(use, 2, with_site=with_site)
    _declare(first, {**scope, key: limit})
    _declare(second, {**scope, key: limit})
    assert run_norms(model, 7).counts[rule_id] == {"pass": 2}
    model, *_ = _site_model(use, 2, with_site=with_site)
    assert run_norms(model, 7).counts[rule_id] == {"not_evaluated": 1}


def test_site_value_used_is_noted_in_evidence() -> None:
    document, clause, use, _, scope, key, limit, bad = SITE_CASES[0]
    model, site, building, _ = _site_model(use, 2)
    _declare(site, {**scope, key: bad})
    _declare(building, {**scope, key: limit})
    output = run_norms(model, 7)
    rule_id = f"KZ-NORM-{document}-{clause}"
    assert output.counts[rule_id] == {"fail": 1}
    (finding,) = [f for f in output.findings if f.rule_id == rule_id]
    assert "site-level" in str(finding.evidence)


def test_site_flag_wins_over_building_flag() -> None:
    document, clause, use, _, scope, key, limit, bad = SITE_CASES[0]
    model, site, building, _ = _site_model(use, 2)
    _declare(site, {**scope, key: limit})
    _declare(building, {**scope, key: bad})
    # the site's passing value decides; the override is surfaced as a warning, never a building fail
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"warning": 1}


def test_conflicting_building_declaration_is_reported() -> None:
    document, clause, use, _, scope, key, limit, bad = SITE_CASES[0]
    rule_id = f"KZ-NORM-{document}-{clause}"
    model, site, building, _ = _site_model(use, 2)
    _declare(site, {**scope, key: limit})
    _declare(building, {**scope, key: bad})
    output = run_norms(model, 7)
    assert output.counts[rule_id] == {"warning": 1}
    (finding,) = [f for f in output.findings if f.rule_id == rule_id]
    assert "conflicts with the site-level" in str(finding.evidence)
    assert finding.evidence["conflicting_buildings"] == [building.GlobalId]


def test_scope_only_building_declaration_is_not_a_conflict() -> None:
    document, clause, use, _, scope, key, limit, _ = SITE_CASES[0]
    model, site, building, _ = _site_model(use, 2)
    _declare(site, {**scope, key: limit})
    _declare(building, scope)  # the flag alone: its own result is insufficient_data
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"pass": 1}


def test_agreeing_building_declaration_is_not_a_conflict() -> None:
    document, clause, use, _, scope, key, limit, _ = SITE_CASES[0]
    model, site, building, _ = _site_model(use, 2)
    _declare(site, {**scope, key: limit})
    _declare(building, {**scope, key: limit})
    assert run_norms(model, 7).counts[f"KZ-NORM-{document}-{clause}"] == {"pass": 1}
