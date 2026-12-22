"""Known-answer IFC inputs for the wave 13 declared-condition checks."""

import pytest
import yaml

from axiom.rules.kz_norms import NORM_RULES, geometry13
from tests.test_kz_norms import REGISTER
from tests.test_kz_norms_wave12 import Case, Value, _status

SCHOOL = "3.02-11-2011"
HEALTH = "3.02-113-2014"
HOSPITAL = "3.02-13-2014"
PRESCHOOL = "3.02-110-2012"
HOUSING = "3.02-01-2023"
FIRE = "3.02-07-2014"
EVAC = "2.02-01-2023"

CASES: tuple[Case, ...] = (
    (
        SCHOOL,
        "5.3.10",
        "school",
        "IfcSpace",
        {"WoodworkShop": True, "ExitViaCorridorWithoutClassExits": False},
        "ExitOutsideViaVestibule",
        True,
        False,
    ),
    (
        SCHOOL,
        "5.4.3.12",
        "school",
        "IfcSpace",
        {"SchoolSportsHall": True, "PassageThroughTeachingSections": False},
        "EntranceFromChangingOrSeparateCorridor",
        True,
        False,
    ),
    (
        SCHOOL,
        "5.6.3.5",
        "school",
        "IfcSpace",
        {"TeachingRoomLighting": True, "LuminaireRowsParallelToWindowWall": True},
        "RowWiseSwitching",
        True,
        False,
    ),
    (
        HEALTH,
        "4.3.2.13",
        "healthcare",
        "IfcSpace",
        {"WardSectionCorridor": True},
        "LitViaEndWindowsOrLightPockets",
        True,
        False,
    ),
    (
        HOSPITAL,
        "5.7.4",
        "healthcare",
        "IfcBuilding",
        {"WheelchairPatients": True},
        "HasWheelchairRamps",
        True,
        False,
    ),
    (
        PRESCHOOL,
        "4.3.4",
        "preschool",
        "IfcSpace",
        {
            "StairConnectingCorridor": True,
            "DividedBySelfClosingDoors": True,
            "GroupCellsExitToDifferentSections": True,
        },
        "DoorsHaveSealedClosures",
        True,
        False,
    ),
    (
        PRESCHOOL,
        "4.3.10",
        "preschool",
        "IfcSpace",
        {"PreschoolBuiltIn": True, "SeparatedByFloorType3": True},
        "SeparatedByFirePartitionType1",
        True,
        False,
    ),
    (
        HOUSING,
        "5.2.14",
        "residential",
        "IfcSpace",
        {"PublicRoomInResidential": True},
        "EntrancesIsolatedFromResidential",
        True,
        False,
    ),
    (
        FIRE,
        "5.3.1.30",
        "public",
        "IfcSpace",
        {"StorageCompartment": True, "RareEditionStorage": False},
        "CompartmentDoorsFireRated",
        True,
        False,
    ),
    (
        EVAC,
        "5.2.8",
        "public",
        "IfcSpace",
        {
            "EvacuationCorridor": True,
            "HasObstructingEquipmentBelow2m": False,
            "HasGasOrFlammableLiquidPipes": False,
        },
        "HasProhibitedBuiltInCabinets",
        False,
        True,
    ),
    (
        EVAC,
        "5.3.35",
        "public",
        "IfcSpace",
        {
            "StairwellContentsScope": True,
            "HasGasOrFlammableLiquidPipes": False,
            "HasProhibitedBuiltInCabinets": False,
            "HasExposedLightingCables": False,
        },
        "HasFreightLiftExit",
        False,
        True,
    ),
    (
        EVAC,
        "5.3.6",
        "public",
        "IfcSpace",
        {"EvacuationRouteSpace": True},
        "RouteThroughLiftShaftOrEscalator",
        False,
        True,
    ),
    (EVAC, "5.3.11", "public", "IfcSpace", {"CommonEvacuationSpace": True}, "WallsFloorToSlab", True, False),
    (
        EVAC,
        "5.3.12",
        "public",
        "IfcSpace",
        {"RouteSeparationWalls": True},
        "PartitionsAbutSolidExteriorWall",
        True,
        False,
    ),
    (
        EVAC,
        "5.3.13",
        "public",
        "IfcSpace",
        {"RouteSeparationWalls": True},
        "HasUnfilledOpenings",
        False,
        True,
    ),
    (
        EVAC,
        "5.3.39",
        "public",
        "IfcSpace",
        {"StairwellEquipmentScope": True},
        "EquipmentObstructsEvacuation",
        False,
        True,
    ),
    (EVAC, "5.3.21", "public", "IfcSpace", {"SingleStairF5CategoryAB": True}, "SmokeFree", True, False),
    (
        EVAC,
        "5.3.22",
        "public",
        "IfcSpace",
        {"StairwellSmokeFreeScope": True, "BuildingHeight": 30.0},
        "SmokeFreeTypeH1",
        True,
        False,
    ),
    (
        EVAC,
        "5.3.23",
        "public",
        "IfcSpace",
        {"SingleStairF5Other": True, "BuildingHeight": 30.0},
        "SmokeFreeTypeH1",
        True,
        False,
    ),
    (
        EVAC,
        "5.3.54",
        "public",
        "IfcDoor",
        {"TallBuildingEvacuationDoor": True, "BuildingHeight": 60.0},
        "IsFireDoor",
        True,
        False,
    ),
)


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
    ("clause", "scope", "values", "status"),
    [
        (
            "5.3.22",
            "StairwellSmokeFreeScope",
            {"BuildingHeight": 28.0},
            "pass",
        ),  # "более 28 м": 28 m is exempt
        ("5.3.22", "StairwellSmokeFreeScope", {"BuildingHeight": 28.1}, "insufficient_data"),
        ("5.3.22", "StairwellSmokeFreeScope", {"BuildingHeight": 28.1, "SmokeFreeTypeH1": False}, "fail"),
        # generic SmokeFree (type Н2/Н3 stairwell) must not satisfy the Н1 clause
        (
            "5.3.22",
            "StairwellSmokeFreeScope",
            {"BuildingHeight": 30.0, "SmokeFree": True},
            "insufficient_data",
        ),
        (
            "5.3.22",
            "StairwellSmokeFreeScope",
            {"BuildingHeight": 30.0, "SmokeFree": True, "SmokeFreeTypeH1": False},
            "fail",
        ),
        ("5.3.23", "SingleStairF5Other", {"BuildingHeight": 30.0, "SmokeFree": True}, "insufficient_data"),
        (
            "5.3.23",
            "SingleStairF5Other",
            {"BuildingHeight": 30.0, "SmokeFree": True, "SmokeFreeTypeH1": False},
            "fail",
        ),
        ("5.3.23", "SingleStairF5Other", {"BuildingHeight": 20.0, "SmokeFreeTypeH1": False}, "pass"),
        ("5.3.23", "SingleStairF5Other", {}, "insufficient_data"),
        ("5.3.54", "TallBuildingEvacuationDoor", {"BuildingHeight": 50.0, "IsFireDoor": False}, "pass"),
        ("5.3.54", "TallBuildingEvacuationDoor", {"BuildingHeight": 50.1, "IsFireDoor": False}, "fail"),
    ],
)
def test_height_gated_conditions(clause: str, scope: str, values: dict[str, Value], status: str) -> None:
    ifc_class = "IfcDoor" if clause == "5.3.54" else "IfcSpace"
    assert _status("public", EVAC, clause, ifc_class, {scope: True, **values}) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"CompartmentDoorsFireRated": True}, "insufficient_data"),
        ({"CompartmentDoorsFireRated": True, "RareEditionStorage": False}, "pass"),
        ({"CompartmentDoorsFireRated": True, "RareEditionStorage": True}, "insufficient_data"),
        (
            {"CompartmentDoorsFireRated": True, "RareEditionStorage": True, "SeparatedByFireWalls": False},
            "fail",
        ),
        (
            {"CompartmentDoorsFireRated": True, "RareEditionStorage": True, "SeparatedByFireWalls": True},
            "pass",
        ),
    ],
)
def test_rare_edition_storage(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"StorageCompartment": True, **values}
    assert _status("public", FIRE, "5.3.1.30", "IfcSpace", scope) == {status: 1}


def test_rule_ids_are_registered_unique_and_implemented_once() -> None:
    ids = [rule.meta.id for rule in geometry13.RULES]
    assert len(ids) == len(set(ids)) == 20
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
