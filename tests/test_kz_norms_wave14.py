"""Known-answer IFC inputs for the wave 14 declared-scope checks."""

import re

import pytest
import yaml

from axiom.rules.kz_norms import NORM_RULES, geometry14
from tests.test_kz_norms import REGISTER
from tests.test_kz_norms_wave12 import Case, Value, _status

HEALTH = "3.02-113-2014"
HOSPITAL = "3.02-13-2014"
PUBLIC = "3.02-107-2014"
ADMIN = "3.02-108-2013"
ODVO = "3.02-10-2011"
EVAC = "2.02-01-2023"
HVAC = "4.02-101-2012"
HOME = "3.02-101-2012"
LIFT_NOTE = "annex-b-table-b1-note-3"

CASES: tuple[Case, ...] = (
    (
        HEALTH,
        "4.2.7",
        "healthcare",
        "IfcBuildingStorey",
        {
            "BasementWindowedStorey": True,
            "BasementArea": 400,
            "BasementWindowSizeAsRequired": True,
            "BasementWindowWells": True,
        },
        "BasementWindowCount",
        2,
        1,
    ),
    (
        HEALTH,
        "4.3.2.1",
        "healthcare",
        "IfcBuilding",
        {"HealthcareStoreyLimits": True, "HasChildrenWards": False, "HasYoungChildOrPsychiatricWards": False},
        "AboveGroundStoreys",
        9,
        10,
    ),
    (
        HEALTH,
        "4.3.2.27",
        "healthcare",
        "IfcSpace",
        {"BasementOrPlinthSpace": True},
        "HasProhibitedBasementUse",
        False,
        True,
    ),
    (
        PUBLIC,
        "4.1.9",
        "public",
        "IfcSpace",
        {"PublicSlopedCeilingRoom": True, "MeanHeightMeetsMinimum": True},
        "MinimumHeightAnyPart",
        2.5,
        2.4,
    ),
    (
        ADMIN,
        "4.1.3",
        "administrative",
        "IfcSpace",
        {"RoomHeightScope": True, "RoomHeightKind": "assembly", "MobileBuilding": False},
        "ClearHeight",
        3.0,
        2.9,
    ),
    (
        HOSPITAL,
        "5.3.7",
        "healthcare",
        "IfcSpace",
        {"ShaftConnectedToBasement": True, "IsLiftShaftWithPressurizedHalls": True},
        "HallDoorsSelfClosing",
        True,
        False,
    ),
    (
        ODVO,
        "5.3.7",
        "preschool",
        "IfcBuilding",
        {"PreschoolBuiltInOrBlocked": True, "HasIndependentOutdoorExits": True},
        "SchoolTransitRouteThroughPreschool",
        False,
        True,
    ),
    (
        EVAC,
        "5.3.24",
        "public",
        "IfcSpace",
        {"CorridorDividedByFirePartitions": True},
        "SmokeFreeStairsToDifferentSections",
        True,
        False,
    ),
    (
        HVAC,
        "7.10.15",
        "public",
        "IfcDuctSegment",
        {
            "TransitDuctPenetration": True,
            "ShaftFloorPassageExempt": False,
            "FireResistanceLimitMaintained": True,
        },
        "SealedWithNoncombustible",
        True,
        False,
    ),
    (
        HOME,
        LIFT_NOTE,
        "residential",
        "IfcTransportElement",
        {"LiftRated630Or1000kg": True, "CabinShortSide": 1.1},
        "CabinLongSide",
        2.1,
        2.0,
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


NO_YOUNG: dict[str, Value] = {"HasYoungChildOrPsychiatricWards": False}


def _basement(**extra: Value) -> dict[str, Value]:
    base: dict[str, Value] = {"BasementWindowedStorey": True, "BasementWindowSizeAsRequired": True}
    return {**base, "BasementWindowWells": True, **extra}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        (_basement(BasementArea=200, BasementWindowCount=1), "pass"),  # one window per 200 m2
        (_basement(BasementArea=201, BasementWindowCount=1), "fail"),
        (_basement(BasementArea=400), "insufficient_data"),
        (_basement(BasementWindowCount=2), "insufficient_data"),
        (_basement(BasementArea=100, BasementWindowCount=1, BasementWindowWells=False), "fail"),
        (_basement(BasementArea=100, BasementWindowCount=1, BasementWindowSizeAsRequired=False), "fail"),
    ],
)
def test_basement_windows(values: dict[str, Value], status: str) -> None:
    assert _status("healthcare", HEALTH, "4.2.7", "IfcBuildingStorey", values) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        (
            {"AboveGroundStoreys": 9, "HasChildrenWards": True, "ChildrenWardsHighestStorey": 5, **NO_YOUNG},
            "pass",
        ),
        (
            {"AboveGroundStoreys": 9, "HasChildrenWards": True, "ChildrenWardsHighestStorey": 6, **NO_YOUNG},
            "fail",
        ),
        ({"AboveGroundStoreys": 9, "HasChildrenWards": True, **NO_YOUNG}, "insufficient_data"),
        ({"AboveGroundStoreys": 9, "HasYoungChildOrPsychiatricWards": True}, "insufficient_data"),
        (
            {
                "AboveGroundStoreys": 9,
                "HasChildrenWards": False,
                "HasYoungChildOrPsychiatricWards": True,
                "YoungChildOrPsychiatricWardsHighestStorey": 3,
            },
            "fail",
        ),
        (
            {
                "AboveGroundStoreys": 9,
                "HasChildrenWards": False,
                "HasYoungChildOrPsychiatricWards": True,
                "YoungChildOrPsychiatricWardsHighestStorey": 2,
            },
            "pass",
        ),
        ({"AboveGroundStoreys": 3, "HasChildrenWards": False}, "insufficient_data"),  # young-child flag open
    ],
)
def test_healthcare_storey_limits(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"HealthcareStoreyLimits": True, **values}
    assert _status("healthcare", HEALTH, "4.3.2.1", "IfcBuilding", scope) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"RoomHeightKind": "assembly", "ClearHeight": 3.0}, "pass"),  # meets 3.0 and 2.4
        ({"RoomHeightKind": "assembly", "ClearHeight": 2.7}, "insufficient_data"),  # mobile flag open
        ({"RoomHeightKind": "assembly", "ClearHeight": 2.4, "MobileBuilding": True}, "pass"),
        ({"RoomHeightKind": "assembly", "ClearHeight": 2.3, "MobileBuilding": True}, "fail"),
        ({"RoomHeightKind": "amenity", "ClearHeight": 2.5, "MobileBuilding": False}, "insufficient_data"),
        (
            {
                "RoomHeightKind": "amenity",
                "ClearHeight": 2.5,
                "MobileBuilding": False,
                "ClimateSubregionIVA": False,
            },
            "pass",
        ),
        (
            {
                "RoomHeightKind": "amenity",
                "ClearHeight": 2.6,
                "MobileBuilding": False,
                "ClimateSubregionIVA": True,
            },
            "fail",
        ),
        (
            {
                "RoomHeightKind": "amenity",
                "ClearHeight": 2.7,
                "MobileBuilding": False,
                "ClimateSubregionIVA": True,
            },
            "pass",
        ),
        ({"RoomHeightKind": "amenity", "ClearHeight": 2.7}, "pass"),  # meets every possible minimum
        ({"RoomHeightKind": "amenity", "ClearHeight": 2.3}, "fail"),  # below every possible minimum
        ({"RoomHeightKind": "kitchen", "ClearHeight": 3.0, "MobileBuilding": False}, "insufficient_data"),
    ],
)
def test_staff_room_height(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"RoomHeightScope": True, **values}
    assert _status("administrative", ADMIN, "4.1.3", "IfcSpace", scope) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"ShaftFloorPassageExempt": True}, "not_applicable"),
        ({"ShaftFloorPassageExempt": False, "SealedWithNoncombustible": True}, "insufficient_data"),
        (
            {
                "ShaftFloorPassageExempt": False,
                "SealedWithNoncombustible": True,
                "FireResistanceLimitMaintained": False,
            },
            "fail",
        ),
        ({}, "insufficient_data"),
    ],
)
def test_transit_duct_exemption(values: dict[str, Value], status: str) -> None:
    scope: dict[str, Value] = {"TransitDuctPenetration": True, **values}
    assert _status("public", HVAC, "7.10.15", "IfcDuctSegment", scope) == {status: 1}


def test_rule_ids_are_registered_unique_and_implemented_once() -> None:
    ids = [rule.meta.id for rule in geometry14.RULES]
    assert len(ids) == len(set(ids)) == 10
    assert set(ids) <= {rule.meta.id for rule in NORM_RULES}
    assert all(re.fullmatch(r"KZ-NORM-[a-z0-9.-]+", rule_id) for rule_id in ids)
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    rows = {
        row["implemented"]: row
        for doc in register["documents"]
        for row in doc["clauses"]
        if row.get("implemented")
    }
    for rule_id in ids:
        assert rows[rule_id].get("implemented") == rule_id
        assert rows[rule_id]["basis"] == "declared"
        assert rows[rule_id]["checkable"] in {"ifc_geometry", "ifc_property"}
