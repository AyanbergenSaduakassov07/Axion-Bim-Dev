"""Known-answer IFC inputs for the wave 10 stairs, guards, roofs, rooms and services checks."""

import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, geometry10, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _fixture, _part, _quantity

ACCESS = "3.06-101-2012"
HOME = "3.02-101-2012"
PUBLIC = "3.02-107-2014"
PRESCHOOL = "3.02-110-2012"
HEALTH = "3.02-113-2014"
ROOF = "3.02-37-2013"
DRAIN = "3.02-137-2013"
WATER = "4.01-101-2012"
HVAC = "4.02-101-2012"
ALARM = "2.02-102-2022"
INPUTS = "Axiom_KzNorm"
UNITLESS = {"SlopePercent", "PipeSlope", "DuctRise", "TreadCrossfallPercent"}

type Value = bool | int | float | str
type Case = tuple[str, str, str, str, dict[str, Value], str, float, float]

CASES: tuple[Case, ...] = (
    (
        ACCESS,
        "4.3.2.28",
        "public",
        "IfcStairFlight",
        {
            "AccessibleOpenStair": True,
            "IsExternalStair": True,
            "TreadLength": 0.4,
            "RiserHeight": 0.12,
            "TreadCrossfallPercent": 2,
        },
        "ClearWidth",
        1.35,
        1.34,
    ),
    (
        ACCESS,
        "4.3.2.42",
        "public",
        "IfcSpace",
        {"AccessibleEquipmentApproach": True, "RequiresWheelchairTurn90": True},
        "ApproachClearWidth",
        1.2,
        1.19,
    ),
    (
        HOME,
        "4.4.3.16",
        "residential",
        "IfcStairFlight",
        {"CommonStairFlight": True},
        "Headroom",
        2.0,
        1.9,
    ),
    (PUBLIC, "4.2.2.19", "public", "IfcSlab", {"StraightFlightLanding": True}, "ClearDepth", 1.0, 0.99),
    (
        PUBLIC,
        "4.2.2.27",
        "public",
        "IfcBuilding",
        {"ExternalFireLadders": True},
        "MaxFireLadderSpacing",
        150.0,
        150.01,
    ),
    (
        PRESCHOOL,
        "4.4.4.4",
        "preschool",
        "IfcRailing",
        {
            "PreschoolGuard": True,
            "VerticalGuardGap": 0.1,
            "HasHorizontalGuardDivisions": False,
            "NoSharpTopElements": True,
            "StairHandrailsAt0_85mAnd0_5m": True,
        },
        "GuardHeight",
        1.2,
        1.19,
    ),
    (
        PRESCHOOL,
        "4.8.2",
        "preschool",
        "IfcRamp",
        {"PreschoolEntranceRamp": True, "BarrierHeight": 0.3},
        "ClearWidth",
        1.0,
        0.99,
    ),
    (
        HEALTH,
        "4.2.9",
        "healthcare",
        "IfcRailing",
        {"RoofGuard": True, "BuildingHeight": 12.0, "FlatRoof": True},
        "GuardHeight",
        0.9,
        0.89,
    ),
    (HEALTH, "4.3.2.10", "healthcare", "IfcSpace", {"WardRoom": True}, "BedCount", 4, 5),
    (
        HEALTH,
        "4.5.6.8",
        "healthcare",
        "IfcLightFixture",
        {"WardNightLight": True, "ChildrenOrPsychiatricWard": True},
        "MountingHeight",
        2.2,
        2.19,
    ),
    (ROOF, "6.7.6", "public", "IfcRamp", {"OccupiedRoofRamp": True}, "SlopePercent", 10.0, 10.5),
    (ROOF, "6.7.7", "public", "IfcRoof", {"GreenRoof": True}, "SubstrateThickness", 0.15, 0.149),
    (
        ROOF,
        "7.2",
        "public",
        "IfcRoof",
        {"InternalDrainageRoof": True, "HasEmergencyOverflow": True},
        "OverflowThreshold",
        0.15,
        0.151,
    ),
    (
        DRAIN,
        "9.4",
        "public",
        "IfcWasteTerminal",
        {"InternalRoofDrain": True, "DepressionDepth": 0.015, "DepressionRadius": 0.5},
        "AxisDistanceToParapet",
        0.6,
        0.59,
    ),
    (WATER, "4.1.6", "public", "IfcPipeSegment", {"PipeRunRequiresSlope": True}, "PipeSlope", 0.002, 0.0019),
    (HVAC, "7.10.17", "public", "IfcDuctSegment", {"LightGasExhaustDuct": True}, "DuctRise", 0.005, 0.0049),
    (
        ALARM,
        "4.42",
        "public",
        "IfcController",
        {"FireAutomationUnit": True, "InServiceAccessZone": True},
        "MountingHeight",
        2.2,
        2.19,
    ),
    (
        ALARM,
        "4.43",
        "public",
        "IfcController",
        {"BelowCombustibleCeiling": True},
        "ClearanceToCeiling",
        1.0,
        0.99,
    ),
    (
        ALARM,
        "4.44",
        "public",
        "IfcController",
        {"HasAdjacentFireAutomationUnit": True, "AdjacentArrangement": "horizontal"},
        "AdjacentUnitSpacing",
        0.2,
        0.19,
    ),
)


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


def _element(building: entity_instance, ifc_class: str) -> entity_instance:
    if ifc_class == "IfcBuilding":
        return building
    element = _part(building, ifc_class)
    if ifc_class == "IfcSlab":
        element.PredefinedType = "LANDING"
    return element


def _status(use: str, document: str, clause: str, ifc_class: str, values: dict[str, Value]) -> dict[str, int]:
    model, building = _fixture(use)
    _declare(_element(building, ifc_class), values)
    return run_norms(model, 42).counts[f"KZ-NORM-{document}-{clause}"]


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data"])
def test_dimension_rule(case: Case, status: str) -> None:
    document, clause, use, ifc_class, scope, key, limit, bad = case
    model, building = _fixture(use)
    element = _element(building, ifc_class)
    values = dict(scope)
    if status != "insufficient_data":
        values[key] = limit if status == "pass" else bad
    _declare(element, values)

    result = run_norms(model, 42)
    rule_id = f"KZ-NORM-{document}-{clause}"
    assert result.counts[rule_id] == {status: 1}
    if status != "pass":
        (finding,) = [f for f in result.findings if f.rule_id == rule_id]
        assert finding.evidence["register_row_id"].endswith(f" {clause}")
        assert finding.evidence["review"] == "draft"
        assert finding.expected


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_undeclared_scope_is_not_evaluated(case: Case) -> None:
    document, clause, use, ifc_class, _, key, limit, _ = case
    model, building = _fixture(use)
    _declare(_element(building, ifc_class), {key: limit})
    counts = run_norms(model, 42).counts[f"KZ-NORM-{document}-{clause}"]
    assert counts == {"not_evaluated": 1}


@pytest.mark.parametrize(
    ("steps", "status"),
    [(3, "pass"), (12, "pass"), (2, "fail"), (1, "fail"), (13, "fail"), (None, "insufficient_data")],
)
def test_open_flight_step_count(steps: int | None, status: str) -> None:
    model, building = _fixture("public")
    flight = _part(building, "IfcStairFlight")
    flight.NumberOfRisers = steps
    _declare(flight, {"AccessibleOpenStair": True})
    assert run_norms(model, 42).counts[f"KZ-NORM-{ACCESS}-4.3.2.31"] == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"TreadLength": 0.35, "RiserHeight": 0.13}, "insufficient_data"),  # exterior flag decides
        ({"TreadLength": 0.29, "RiserHeight": 0.13}, "fail"),  # fails either way
        ({"TreadLength": 0.35, "RiserHeight": 0.16}, "fail"),
        ({"TreadLength": 0.4, "RiserHeight": 0.12}, "pass"),  # meets the exterior limits
        ({"TreadLength": 0.35, "RiserHeight": 0.13, "IsExternalStair": False}, "pass"),
        ({"TreadLength": 0.35, "RiserHeight": 0.13, "IsExternalStair": True}, "fail"),
        ({"TreadLength": 0.4, "RiserHeight": 0.12, "TreadCrossfallPercent": 3}, "fail"),
    ],
)
def test_open_stair_exterior_and_interior_limits(values: dict[str, Value], status: str) -> None:
    base: dict[str, Value] = {"AccessibleOpenStair": True, "ClearWidth": 1.35, "TreadCrossfallPercent": 2}
    assert _status("public", ACCESS, "4.3.2.28", "IfcStairFlight", {**base, **values}) == {status: 1}


def test_confirmed_stair_width_failure_beats_missing_inputs() -> None:
    values: dict[str, Value] = {"AccessibleOpenStair": True, "ClearWidth": 1.3}
    assert _status("public", ACCESS, "4.3.2.28", "IfcStairFlight", values) == {"fail": 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"GuardHeight": 0.5, "BuildingHeight": 12.0}, "fail"),
        ({"GuardHeight": 0.7, "BuildingHeight": 12.0, "FlatRoof": False}, "pass"),
        ({"GuardHeight": 0.7, "BuildingHeight": 12.0, "FlatRoof": True}, "fail"),
        ({"GuardHeight": 0.7, "BuildingHeight": 12.0}, "insufficient_data"),
        ({"GuardHeight": 0.1, "BuildingHeight": 9.9}, "not_applicable"),
        ({"GuardHeight": 0.1, "BuildingHeight": 10.0}, "fail"),
        ({"GuardHeight": 0.5}, "insufficient_data"),  # a low building may need no guard
        ({"GuardHeight": 0.9}, "pass"),  # meets the strictest limit for any building height
    ],
)
def test_roof_guard_height_tiers(values: dict[str, Value], status: str) -> None:
    result = _status("healthcare", HEALTH, "4.2.9", "IfcRailing", {"RoofGuard": True, **values})
    assert result == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"MountingHeight": 0.5}, "insufficient_data"),
        ({"MountingHeight": 0.2}, "fail"),
        ({"MountingHeight": 0.5, "ChildrenOrPsychiatricWard": False}, "pass"),
        ({"MountingHeight": 0.5, "ChildrenOrPsychiatricWard": True}, "fail"),
        ({"MountingHeight": 2.2}, "pass"),
    ],
)
def test_night_light_height_depends_on_ward_type(values: dict[str, Value], status: str) -> None:
    result = _status("healthcare", HEALTH, "4.5.6.8", "IfcLightFixture", {"WardNightLight": True, **values})
    assert result == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"MountingHeight": 1.5, "InServiceAccessZone": False}, "pass"),
        ({"MountingHeight": 1.5, "InServiceAccessZone": True}, "fail"),
        ({"MountingHeight": 1.8}, "insufficient_data"),
        ({"MountingHeight": 1.4}, "fail"),
    ],
)
def test_alarm_unit_height(values: dict[str, Value], status: str) -> None:
    result = _status("public", ALARM, "4.42", "IfcController", {"FireAutomationUnit": True, **values})
    assert result == {status: 1}


@pytest.mark.parametrize(
    ("arrangement", "spacing", "status"),
    [
        ("vertical", 0.05, "pass"),
        ("vertical", 0.04, "fail"),
        ("horizontal", 0.1, "fail"),
        (None, 0.3, "pass"),  # meets the stricter limit whatever the arrangement
        (None, 0.01, "fail"),  # misses both limits
        (None, 0.1, "insufficient_data"),
    ],
)
def test_adjacent_alarm_units_depend_on_arrangement(
    arrangement: str | None, spacing: float, status: str
) -> None:
    values: dict[str, Value] = {"HasAdjacentFireAutomationUnit": True, "AdjacentUnitSpacing": spacing}
    if arrangement:
        values["AdjacentArrangement"] = arrangement
    assert _status("public", ALARM, "4.44", "IfcController", values) == {status: 1}


@pytest.mark.parametrize(
    ("chairs", "universal", "area", "status"),
    [
        (1, 0, 14.0, "pass"),
        (1, 0, 13.9, "fail"),
        (3, 0, 28.0, "pass"),
        (3, 0, 27.9, "fail"),
        (2, 1, 24.0, "pass"),
        (2, 1, 21.0, "fail"),  # a universal unit raises the extra-chair area from 7 to 10 m2
        (2, None, 21.0, "insufficient_data"),
        (1, None, 14.0, "pass"),  # no extra chairs, so the universal count cannot matter
        (2, None, 24.0, "pass"),  # meets the 10 m2 per extra chair limit already
        (2, None, 20.0, "fail"),  # below the base area whatever the universal units
        (None, 0, 30.0, "insufficient_data"),
        (2, 2, 22.0, "insufficient_data"),  # more universal chairs than additional chairs
    ],
)
def test_dental_room_area(chairs: int | None, universal: int | None, area: float, status: str) -> None:
    model, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", area)
    values: dict[str, Value] = {"DentalTreatmentRoom": True}
    if chairs is not None:
        values["DentalChairCount"] = chairs
    if universal is not None:
        values["UniversalUnitAdditionalChairs"] = universal
    _declare(space, values)
    assert run_norms(model, 42).counts[f"KZ-NORM-{HEALTH}-4.3.6.12.15"] == {status: 1}


def test_dental_room_without_area_is_insufficient() -> None:
    values: dict[str, Value] = {
        "DentalTreatmentRoom": True,
        "DentalChairCount": 1,
        "UniversalUnitAdditionalChairs": 0,
    }
    assert _status("healthcare", HEALTH, "4.3.6.12.15", "IfcSpace", values) == {"insufficient_data": 1}


def test_overflow_must_be_declared_present() -> None:
    values: dict[str, Value] = {
        "InternalDrainageRoof": True,
        "HasEmergencyOverflow": False,
        "OverflowThreshold": 0.1,
    }
    assert _status("public", ROOF, "7.2", "IfcRoof", values) == {"fail": 1}
    del values["HasEmergencyOverflow"]
    assert _status("public", ROOF, "7.2", "IfcRoof", values) == {"insufficient_data": 1}


def test_roof_drain_depression_is_bounded_both_sides() -> None:
    base: dict[str, Value] = {
        "InternalRoofDrain": True,
        "AxisDistanceToParapet": 0.6,
        "DepressionRadius": 0.5,
    }
    for depth, status in ((0.015, "pass"), (0.02, "pass"), (0.014, "fail"), (0.021, "fail")):
        assert _status("public", DRAIN, "9.4", "IfcWasteTerminal", {**base, "DepressionDepth": depth}) == {
            status: 1
        }


def test_landing_slab_only() -> None:
    model, building = _fixture("public")
    slab = _part(building, "IfcSlab")  # not a landing
    _declare(slab, {"StraightFlightLanding": True, "ClearWidth": 0.5})
    assert run_norms(model, 42).counts[f"KZ-NORM-{PUBLIC}-4.2.2.19"] == {"not_applicable": 1}


def test_rule_ids_are_registered_unique_and_implemented_once() -> None:
    ids = [rule.meta.id for rule in geometry10.RULES]
    assert len(ids) == len(set(ids)) == 21
    assert {i for i in ids} <= {rule.meta.id for rule in NORM_RULES}
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    rows = {
        f"KZ-NORM-{doc['designation'].split()[-1]}-{row['id'].removeprefix(doc['designation']).strip()}": row
        for doc in register["documents"]
        for row in doc["clauses"]
    }
    for rule_id in ids:
        assert rows[rule_id].get("implemented") == rule_id
        assert rows[rule_id]["checkable"] == "ifc_geometry"


@pytest.mark.parametrize(
    ("clause", "ifc_class", "values"),
    [
        ("4.2.2.19", "IfcSlab", {"StraightFlightLanding": True, "ClearWidth": 0.1}),
        ("4.2.2.27", "IfcBuilding", {"ExternalFireLadders": True, "MaxFireLadderSpacing": 500.0}),
    ],
)
def test_public_only_rules_skip_residential(clause: str, ifc_class: str, values: dict[str, Value]) -> None:
    model, building = _fixture("residential")
    _declare(_element(building, ifc_class), values)
    result = run_norms(model, 42)
    assert not [f for f in result.findings if f.rule_id.endswith(f"-{clause}")]


@pytest.mark.parametrize(
    ("key", "ifc_class", "scope", "value", "status"),
    [
        ("SlopePercent", "IfcRamp", {"OccupiedRoofRamp": True}, -12.0, "fail"),
        ("SlopePercent", "IfcRamp", {"OccupiedRoofRamp": True}, -8.0, "pass"),
        ("PipeSlope", "IfcPipeSegment", {"PipeRunRequiresSlope": True}, -0.003, "pass"),
        ("PipeSlope", "IfcPipeSegment", {"PipeRunRequiresSlope": True}, -0.001, "fail"),
    ],
)
def test_negative_slope_compares_magnitude(
    key: str, ifc_class: str, scope: dict[str, Value], value: float, status: str
) -> None:
    document, clause = (ROOF, "6.7.6") if key == "SlopePercent" else (WATER, "4.1.6")
    assert _status("public", document, clause, ifc_class, {**scope, key: value}) == {status: 1}


def test_negative_tread_crossfall_compares_magnitude() -> None:
    values: dict[str, Value] = {
        "AccessibleOpenStair": True,
        "ClearWidth": 1.35,
        "TreadLength": 0.4,
        "RiserHeight": 0.12,
        "TreadCrossfallPercent": -3,
    }
    assert _status("public", ACCESS, "4.3.2.28", "IfcStairFlight", values) == {"fail": 1}
