"""Known-answer IFC cases for the sixth wave of geometry checks."""

import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity

FIRE = "2.02-01-2023"
PUBLIC = "3.02-107-2014"
ACCESS = "3.06-101-2012"
ADMIN = "3.02-108-2013"
HEALTH = "3.02-113-2014"
HOME = "3.02-101-2012"
INPUTS = "Axiom_KzNorm"

type Value = bool | int | float | str
type Case = tuple[str, str, str, str, dict[str, Value], dict[str, Value], str, Value]

CASES: tuple[Case, ...] = (
    (
        FIRE,
        "5.3.20",
        "residential",
        "IfcSlab",
        {"OnEgressRoute": True},
        {"ClearWidth": 1.2, "AdjoiningFlightClearWidth": 1.2},
        "ClearWidth",
        1.199,
    ),
    (
        PUBLIC,
        "4.2.2.3",
        "school",
        "IfcRailing",
        {"ChildGuardCase": "stair"},
        {"GuardHeight": 1.2, "VerticalGuardGap": 0.1, "HasHorizontalGuardDivisions": False},
        "GuardHeight",
        1.199,
    ),
    (
        PUBLIC,
        "4.2.2.3",
        "preschool",
        "IfcRailing",
        {"ChildGuardCase": "special_preschool_stair", "HasContinuousGuardMesh": True},
        {"GuardHeight": 1.5, "VerticalGuardGap": 0.0, "HasHorizontalGuardDivisions": False},
        "GuardHeight",
        1.499,
    ),
    (
        PUBLIC,
        "4.2.2.3",
        "preschool",
        "IfcRailing",
        {"ChildGuardCase": "porch", "PorchStepCount": 3},
        {"GuardHeight": 0.8},
        "GuardHeight",
        0.799,
    ),
    (
        PUBLIC,
        "4.2.2.57",
        "public",
        "IfcSpace",
        {"OpenLevelEdge": True, "StageAudienceEdge": False, "ChildrenUseLevelEdge": False},
        {"FloorLevelDifference": 1.1, "EquivalentFallProtection": False, "GuardHeight": 0.9},
        "GuardHeight",
        0.899,
    ),
    (
        ACCESS,
        "4.3.2.24",
        "public",
        "IfcRampFlight",
        {"AccessibleRamp": True},
        {"LongitudinalKerbHeight": 0.05, "TransverseEdgeDrop": 0.451, "HasTransverseKerb": True},
        "HasTransverseKerb",
        False,
    ),
    (
        ACCESS,
        "4.3.2.25",
        "public",
        "IfcStair",
        {"AccessibleStair": True},
        {"GuardHandrailsBothSides": True},
        "GuardHandrailsBothSides",
        False,
    ),
    (
        ACCESS,
        "4.3.2.25",
        "public",
        "IfcRamp",
        {"AccessibleRamp": True},
        {"GuardHandrailsBothSides": True},
        "GuardHandrailsBothSides",
        False,
    ),
    (
        ACCESS,
        "4.3.2.25",
        "public",
        "IfcSpace",
        {"AccessibleLevelEdge": True, "FloorLevelDifference": 0.451},
        {"HasGuardHandrail": True},
        "HasGuardHandrail",
        False,
    ),
    (
        ACCESS,
        "4.3.2.29",
        "public",
        "IfcStairFlight",
        {"AccessibleStair": True, "HasExposedStepEdges": True},
        {"MaxNosingRadius": 0.05, "ExposedStepKerbHeight": 0.02},
        "ExposedStepKerbHeight",
        0.019,
    ),
    (
        ACCESS,
        "4.3.2.36",
        "public",
        "IfcRamp",
        {"AccessibleRamp": True},
        {
            "HasFourRoundedHorizontalReturns": True,
            "ShortestHandrailReturn": 0.3,
            "LongestHandrailReturn": 0.3,
        },
        "LongestHandrailReturn",
        0.299,
    ),
    (
        ACCESS,
        "4.3.4.1",
        "public",
        "IfcTransportElement",
        {"WheelchairLift": True},
        {"CabinClearWidth": 1.3, "CabinClearDepth": 2.1},
        "CabinClearDepth",
        2.099,
    ),
    (
        ACCESS,
        "4.3.4.1",
        "public",
        "IfcBuilding",
        {"HasRoomsBeyondEntryStorey": True},
        {"LiftServesNonEntryRooms": True},
        "LiftServesNonEntryRooms",
        False,
    ),
    (
        ACCESS,
        "4.3.4.3",
        "public",
        "IfcSpace",
        {"LiftCallPoint": True},
        {"CallClearWidth": 1.2, "CallClearDepth": 0.9, "CallButtonHeight": 1.2},
        "CallButtonHeight",
        1.201,
    ),
    (
        ACCESS,
        "4.3.4.5",
        "public",
        "IfcTransportElement",
        {"MgnLift": True},
        {
            "HasHandrailsOnThreeSides": True,
            "LowestCabinHandrail": 0.8,
            "HighestCabinHandrail": 0.9,
            "MaxCabinHandrailGap": 0.15,
        },
        "MaxCabinHandrailGap",
        0.151,
    ),
    (
        ADMIN,
        "4.4.3.1",
        "administrative",
        "IfcTransportElement",
        {"StaffWheelchairLift": True},
        {"CabinClearWidth": 1.1, "CabinClearDepth": 1.4, "CabinDoorClearWidth": 0.9},
        "CabinDoorClearWidth",
        0.899,
    ),
    (
        ADMIN,
        "4.4.3.4",
        "administrative",
        "IfcSpace",
        {"LiftLobby": True, "LiftRowCount": 1},
        {"LobbyClearWidth": 2.6, "ShallowestCabinDepth": 2.0, "DeepestCabinDepth": 2.1},
        "LobbyClearWidth",
        2.599,
    ),
    (
        ADMIN,
        "4.4.3.4",
        "administrative",
        "IfcSpace",
        {"LiftLobby": True, "LiftRowCount": 2},
        {"LobbyClearWidth": 3.0, "ShallowestCabinDepth": 1.5, "DeepestCabinDepth": 1.8},
        "LobbyClearWidth",
        2.999,
    ),
    (
        ADMIN,
        "4.4.3.4",
        "administrative",
        "IfcSpace",
        {"LiftLobby": True, "LiftRowCount": 1},
        {"LobbyClearWidth": 2.5, "ShallowestCabinDepth": 1.4, "DeepestCabinDepth": 2.1},
        "LobbyClearWidth",
        2.499,
    ),
    (
        HEALTH,
        "4.6.12",
        "healthcare",
        "IfcSpace",
        {"WheelchairWcCabin": True, "AccessibleShower": False, "AccessibleBath": False},
        {"WcCabinClearWidth": 1.65, "WcCabinClearDepth": 1.8, "HasWallMountedGrabBars": True},
        "WcCabinClearDepth",
        1.799,
    ),
    (
        HEALTH,
        "4.6.12",
        "healthcare",
        "IfcSpace",
        {"AccessibleShower": True, "WheelchairWcCabin": False, "AccessibleBath": False},
        {"ShowerVerticalHandrailHeight": 1.3},
        "ShowerVerticalHandrailHeight",
        1.301,
    ),
    (
        HEALTH,
        "4.6.12",
        "healthcare",
        "IfcSpace",
        {"AccessibleBath": True, "WheelchairWcCabin": False, "AccessibleShower": False},
        {"HasHorizontalBathHandrails": True},
        "HasHorizontalBathHandrails",
        False,
    ),
    (
        HEALTH,
        "4.6.13",
        "healthcare",
        "IfcSpace",
        {"WheelchairConsultationRoom": True},
        {"DeskApproachClearWidth": 1.2, "WheelchairTurningDiameter": 1.4},
        "WheelchairTurningDiameter",
        1.399,
    ),
    (
        HEALTH,
        "4.5.6.6",
        "healthcare",
        "IfcTransportElement",
        {"TrolleyLift": True},
        {"FreePassageForTrolley1mBy2m": True},
        "FreePassageForTrolley1mBy2m",
        False,
    ),
    (
        HOME,
        "4.6.8",
        "residential",
        "IfcSpace",
        {"ResidentialWc": True},
        {"WcFrontToDoorClearance": 1.2},
        "WcFrontToDoorClearance",
        1.199,
    ),
)


def _declare(element: entity_instance, values: dict[str, Value]) -> None:
    _pset(
        element,
        INPUTS,
        **{
            key: element.file.createIfcLengthMeasure(value * 1000) if isinstance(value, float) else value
            for key, value in values.items()
        },
    )


def _scoped_element(building: entity_instance, ifc_class: str) -> entity_instance:
    if ifc_class == "IfcBuilding":
        return building
    element = _part(building, ifc_class)
    if ifc_class == "IfcTransportElement":
        element.PredefinedType = "ELEVATOR"
    elif ifc_class == "IfcSlab":
        element.PredefinedType = "LANDING"
    return element


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}-{i}" for i, c in enumerate(CASES)])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data"])
def test_geometry_rule(case: Case, status: str) -> None:
    doc, clause, kind, ifc_class, scope, measurements, test_key, bad_value = case
    model, building = _fixture(kind)
    element = _scoped_element(building, ifc_class)
    values = {**scope, **measurements}
    if status == "fail":
        values[test_key] = bad_value
    elif status == "insufficient_data":
        del values[test_key]
    _declare(element, values)

    result = run_norms(model, 42)
    rule_id = f"KZ-NORM-{doc}-{clause}"
    other_target = doc == ACCESS and clause == "4.3.4.1" and ifc_class == "IfcTransportElement"
    assert result.counts[rule_id] == ({status: 1, "not_evaluated": 1} if other_target else {status: 1})
    findings = [f for f in result.findings if f.rule_id == rule_id and f.global_id == element.GlobalId]
    if status == "pass":
        assert findings == []
    else:
        (finding,) = findings
        assert finding.evidence["register_row_id"].endswith(f" {clause}")
        assert finding.evidence["review"] == "draft"


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}-{i}" for i, c in enumerate(CASES)])
def test_unflagged_scope_folds(case: Case) -> None:
    doc, clause, kind, ifc_class, _, measurements, test_key, bad_value = case
    model, building = _fixture(kind)
    for _ in range(1 if ifc_class == "IfcBuilding" else 2):
        _declare(_scoped_element(building, ifc_class), {**measurements, test_key: bad_value})
    result = run_norms(model, 42)
    rule_id = f"KZ-NORM-{doc}-{clause}"
    count = 1 if ifc_class == "IfcBuilding" else 2
    if doc == ACCESS and clause == "4.3.4.1" and ifc_class == "IfcTransportElement":
        count += 1
    assert result.counts[rule_id] == {"not_evaluated": count}
    (finding,) = [f for f in result.findings if f.rule_id == rule_id]
    assert finding.evidence["unmatched_elements"] == count


@pytest.mark.parametrize(
    ("clause", "key", "nominal"), [("5.3.8", "TreadLength", 270), ("5.3.9", "RiserHeight", 160)]
)
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data", "not_evaluated"])
def test_egress_step_consistency(clause: str, key: str, nominal: int, status: str) -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    first = _part(stair, "IfcStairFlight")
    second = _part(stair, "IfcStairFlight")
    if status != "not_evaluated":
        _declare(stair, {"OnEgressRoute": True})
    setattr(first, key, float(nominal))
    if status != "insufficient_data":
        _quantity(second, "Qto_StairFlightBaseQuantities", key, float(nominal + 5 * (status == "fail")))
    assert run_norms(model, 42).counts[f"KZ-NORM-{FIRE}-{clause}"] == {status: 1}


@pytest.mark.parametrize(
    ("low", "high", "status"),
    [
        (0.27, 0.27, "pass"),
        (0.26, 0.27, "fail"),
        (0.28, 0.27, "insufficient_data"),
        (None, 0.27, "insufficient_data"),
    ],
)
def test_egress_single_flight_measured_treads(low: float | None, high: float, status: str) -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    flight = _part(stair, "IfcStairFlight")
    _declare(stair, {"OnEgressRoute": True})
    flight.TreadLength = 270.0
    values = {"MaxTreadLength": high}
    if low is not None:
        values["MinTreadLength"] = low
    _declare(flight, values)
    assert run_norms(model, 42).counts[f"KZ-NORM-{FIRE}-5.3.8"] == {status: 1}


def test_sharp_nosing_fails_with_explicit_zero_radius() -> None:
    model, building = _fixture("public")
    flight = _part(building, "IfcStairFlight")
    _declare(flight, {"AccessibleStair": True, "HasExposedStepEdges": False, "MaxNosingRadius": 0.0})
    assert run_norms(model, 42).counts[f"KZ-NORM-{ACCESS}-4.3.2.29"] == {"fail": 1}


def test_guard_exemption_and_missing_companion_measurement() -> None:
    model, building = _fixture("public")
    stage = _part(building, "IfcSpace")
    _declare(stage, {"OpenLevelEdge": True, "StageAudienceEdge": True, "FloorLevelDifference": 2.0})
    ramp = _part(building, "IfcRampFlight")
    _declare(ramp, {"AccessibleRamp": True, "LongitudinalKerbHeight": 0.01})
    result = run_norms(model, 42)
    assert result.counts[f"KZ-NORM-{PUBLIC}-4.2.2.57"] == {"not_applicable": 1}
    assert result.counts[f"KZ-NORM-{ACCESS}-4.3.2.24"] == {"fail": 1}


def _counts(model: object, clause: str, doc: str = ACCESS) -> dict[str, int]:
    return run_norms(model, 42).counts[f"KZ-NORM-{doc}-{clause}"]


def test_handrail_return_has_no_maximum() -> None:
    model, building = _fixture("public")
    ramp = _part(building, "IfcRamp")
    _declare(
        ramp,
        {
            "AccessibleRamp": True,
            "HasFourRoundedHorizontalReturns": True,
            "ShortestHandrailReturn": 0.3,
            "LongestHandrailReturn": 0.35,
        },
    )
    assert _counts(model, "4.3.2.36") == {"pass": 1}


def test_public_landing_reports_public_and_evacuation_rules() -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    landing = _part(stair, "IfcSlab")
    landing.PredefinedType = "LANDING"
    flight = _part(stair, "IfcStairFlight")
    model.createIfcRelConnectsElements(ifcopenshell.guid.new(), None, None, None, None, landing, flight)
    for obj, width in ((flight, 1200), (landing, 1000)):
        _pset(obj, f"Pset_{obj.is_a()[3:]}Common", ClearWidth=model.createIfcLengthMeasure(width))
    _declare(landing, {"OnEgressRoute": True, "AdjoiningFlightClearWidth": 1.2})
    assert _counts(model, "4.2.2.20", PUBLIC) == {"fail": 1}
    assert _counts(model, "5.3.20", FIRE) == {"fail": 1}  # 2.02-01 covers every use, not only housing


def test_confirmed_failure_wins_over_missing_input() -> None:
    model, building = _fixture("public")
    flight = _part(building, "IfcRampFlight")
    _declare(flight, {"AccessibleRamp": True, "LongitudinalKerbHeight": 0.01})
    assert _counts(model, "4.3.2.24") == {"fail": 1}


def test_wc_cabin_narrow_width_fails_with_depth_missing() -> None:
    model, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    _declare(
        space,
        {
            "WheelchairWcCabin": True,
            "AccessibleShower": False,
            "AccessibleBath": False,
            "WcCabinClearWidth": 1.0,
            "HasWallMountedGrabBars": True,
        },
    )
    assert _counts(model, "4.6.12", HEALTH) == {"fail": 1}


def test_sanitary_unknown_flag_is_not_evaluated() -> None:
    model, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    _declare(space, {"AccessibleShower": False, "AccessibleBath": False})
    assert _counts(model, "4.6.12", HEALTH) == {"not_evaluated": 1}


def test_sanitary_unknown_fixtures_are_not_compliant() -> None:
    model, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    _declare(
        space,
        {
            "WheelchairWcCabin": True,
            "WcCabinClearWidth": 1.65,
            "WcCabinClearDepth": 1.8,
            "HasWallMountedGrabBars": True,
        },
    )
    assert _counts(model, "4.6.12", HEALTH) == {"insufficient_data": 1}


@pytest.mark.parametrize(("height", "status"), [(176.4706, "pass"), (181.5, "fail")])
def test_egress_step_rounding_tolerance(height: float, status: str) -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    first = _part(stair, "IfcStairFlight")
    second = _part(stair, "IfcStairFlight")
    _declare(stair, {"OnEgressRoute": True})
    first.RiserHeight = 3000 / 17
    second.RiserHeight = height
    assert _counts(model, "5.3.9", FIRE) == {status: 1}


def test_nosing_flag_falls_back_to_stair() -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    flight = _part(stair, "IfcStairFlight")
    _declare(stair, {"AccessibleStair": True})
    _declare(flight, {"HasExposedStepEdges": False, "MaxNosingRadius": 0.06})
    assert _counts(model, "4.3.2.29") == {"fail": 1}
