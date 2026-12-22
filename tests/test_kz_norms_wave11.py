"""Known-answer IFC inputs for the wave 11 passage, stairwell, room and ramp checks."""

import ifcopenshell.api
import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, geometry11, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _fixture, _part

ACCESS = "3.06-101-2012"
HOME = "3.02-101-2012"
PUBLIC = "3.02-107-2014"
ADMIN = "3.02-108-2013"
PRESCHOOL = "3.02-110-2012"
HEALTH = "3.02-113-2014"
EVAC = "2.02-01-2023"
INPUTS = "Axiom_KzNorm"
UNITLESS = {
    "CompartmentArea",
    "OpenableSashArea",
    "RoofLightArea",
    "ShaftArea",
    "AreaReductionPercent",
    "SlopeRatio",
}

type Value = bool | int | float | str
type Case = tuple[str, str, str, str, dict[str, Value], str, Value, Value]

CASES: tuple[Case, ...] = (
    (
        HEALTH,
        "4.3.2.9",
        "healthcare",
        "IfcSpace",
        {"DaylitClinicalRoom": True, "RoomWidth": 3.0, "OneSidedDaylight": True, "RoomDepthClass": "general"},
        "RoomDepth",
        6.0,
        6.1,
    ),
    (
        PRESCHOOL,
        "4.4.2.8",
        "preschool",
        "IfcSpace",
        {"PreschoolBedroomBeds": True, "HeadboardSpacing": 0.2},
        "BedRowSpacing",
        0.5,
        0.49,
    ),
    (
        HOME,
        "4.1.6",
        "residential",
        "IfcSpace",
        {"ThroughPassage": True, "ClearHeight": 4.25, "SpacingAlongInnerContour": 300.0},
        "ClearWidth",
        3.5,
        3.4,
    ),
    (
        HOME,
        "4.2.13",
        "residential",
        "IfcSpace",
        {"NonSectionalTechnicalCompartment": True, "SeparatedByType1Partitions": True},
        "CompartmentArea",
        500.0,
        501.0,
    ),
    (HOME, "4.4.3.3", "residential", "IfcWindow", {"StairL1Window": True}, "OpenableSashArea", 1.2, 1.19),
    (
        HOME,
        "4.4.3.7",
        "residential",
        "IfcSpace",
        {"StairwellL2": True, "FlightGap": 0.7, "ShaftArea": 1.0},
        "RoofLightArea",
        4.0,
        3.9,
    ),
    (
        PUBLIC,
        "4.1.4",
        "public",
        "IfcSpace",
        {"RoomBelowNormArea": True, "BuiltIntoResidential": False},
        "AreaReductionPercent",
        5.0,
        5.1,
    ),
    (PUBLIC, "4.2.2.15", "public", "IfcRamp", {"IndoorPeopleRamp": True}, "SlopeRatio", 1 / 6, 0.2),
    (
        ADMIN,
        "4.2.9",
        "administrative",
        "IfcDoor",
        {"MobilityImpairedWorkforceRoute": True},
        "ClearWidth",
        0.9,
        0.89,
    ),
    (
        ACCESS,
        "4.3.5.7",
        "public",
        "IfcSpace",
        {
            "DisabledResidentRoom": True,
            "MobilityGroup": "wheelchair",
            "RoomDepth": 5.0,
            "HasSummerRoom": False,
        },
        "RoomWidth",
        3.4,
        3.3,
    ),
    (EVAC, "5.3.34", "public", "IfcStair", {"EgressStair": True}, "HasGuard", True, False),
    (EVAC, "5.3.36", "public", "IfcSpace", {"StairwellEnclosure": True}, "ContainsBuiltInRoom", False, True),
    (EVAC, "5.3.28", "public", "IfcSpace", {"StairH1AirZone": True}, "CrossingIsOpen", True, False),
    (EVAC, "5.3.29", "public", "IfcSpace", {"StairH1AirZone": True}, "InInternalCorner", False, True),
    (EVAC, "5.3.30", "public", "IfcSpace", {"StairH1AirZone": True}, "HasGuardrail", True, False),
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


def _place(building: entity_instance, ifc_class: str) -> entity_instance:
    """A window counts per storey, so it is contained in one."""
    if ifc_class != "IfcWindow":
        return _part(building, ifc_class)
    storey = _part(building, "IfcBuildingStorey")
    window = _part(building, ifc_class)
    ifcopenshell.api.run("aggregate.unassign_object", building.file, products=[window])
    ifcopenshell.api.run(
        "spatial.assign_container", building.file, products=[window], relating_structure=storey
    )
    return window


def _status(use: str, document: str, clause: str, ifc_class: str, values: dict[str, Value]) -> dict[str, int]:
    model, building = _fixture(use)
    _declare(_place(building, ifc_class), values)
    return run_norms(model, 42).counts[f"KZ-NORM-{document}-{clause}"]


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data"])
def test_declared_rule(case: Case, status: str) -> None:
    document, clause, use, ifc_class, scope, key, limit, bad = case
    model, building = _fixture(use)
    values = dict(scope)
    if status != "insufficient_data":
        values[key] = limit if status == "pass" else bad
    _declare(_place(building, ifc_class), values)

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
    assert _status(use, document, clause, ifc_class, {key: limit}) == {"not_evaluated": 1}


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_false_scope_is_not_applicable(case: Case) -> None:
    document, clause, use, ifc_class, scope, key, limit, _ = case
    flags = {name: False for name, value in scope.items() if value is True}
    assert _status(use, document, clause, ifc_class, {**scope, **flags, key: limit}) == {"not_applicable": 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"RoofLightArea": 4.0}, "insufficient_data"),  # gap between flights not declared
        ({"RoofLightArea": 4.0, "FlightGap": 0.7}, "pass"),
        ({"RoofLightArea": 1.0, "FlightGap": 0.1, "ShaftArea": 2.0}, "pass"),  # shaft alternative
        ({"RoofLightArea": 1.0, "FlightGap": 0.1, "ShaftArea": 1.0}, "fail"),
        ({"RoofLightArea": 1.0, "FlightGap": 0.1}, "insufficient_data"),
    ],
)
def test_l2_stairwell_accepts_either_solution(values: dict[str, Value], status: str) -> None:
    assert _status("residential", HOME, "4.4.3.7", "IfcSpace", {"StairwellL2": True, **values}) == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"AreaReductionPercent": 15.0, "BuiltIntoResidential": True}, "pass"),
        ({"AreaReductionPercent": 15.1, "BuiltIntoResidential": True}, "fail"),
        ({"AreaReductionPercent": 10.0, "BuiltIntoResidential": False}, "fail"),
        ({"AreaReductionPercent": 4.0}, "pass"),
        ({"AreaReductionPercent": 10.0}, "insufficient_data"),
    ],
)
def test_area_reduction_tiers(values: dict[str, Value], status: str) -> None:
    result = _status("public", PUBLIC, "4.1.4", "IfcSpace", {"RoomBelowNormArea": True, **values})
    assert result == {status: 1}


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"MobilityGroup": "disabled", "RoomWidth": 3.0, "RoomDepth": 6.0, "HasSummerRoom": False}, "pass"),
        ({"MobilityGroup": "limited", "RoomWidth": 3.0, "RoomDepth": 6.0, "HasSummerRoom": False}, "fail"),
        ({"RoomWidth": 3.0, "RoomDepth": 6.0}, "insufficient_data"),  # group decides 3.0 / 3.3 / 3.4 m
        ({"RoomWidth": 2.9, "RoomDepth": 5.0}, "fail"),  # below every group's minimum
        (
            {"MobilityGroup": "wheelchair", "RoomWidth": 3.4, "RoomDepth": 6.9},
            "fail",
        ),  # deeper than 2 x width
        ({"MobilityGroup": "wheelchair", "RoomWidth": 3.4, "RoomDepth": 5.0, "HasSummerRoom": True}, "fail"),
        ({"MobilityGroup": "wheelchair", "RoomWidth": 3.4, "RoomDepth": 4.5, "HasSummerRoom": True}, "pass"),
        ({"MobilityGroup": "wheelchair", "RoomWidth": 3.4, "RoomDepth": 5.0}, "insufficient_data"),
    ],
)
def test_disabled_resident_room(values: dict[str, Value], status: str) -> None:
    result = _status("public", ACCESS, "4.3.5.7", "IfcSpace", {"DisabledResidentRoom": True, **values})
    assert result == {status: 1}


@pytest.mark.parametrize(
    ("width", "depth", "one_sided", "status"),
    [
        (3.0, 7.0, False, "fail"),  # two-sided light has no depth cap, but the 0.5 ratio still holds
        (4.0, 7.0, False, "pass"),
        (4.0, 7.0, None, "insufficient_data"),
        (4.0, 7.0, True, "fail"),
        (2.9, 6.0, True, "fail"),
    ],
)
def test_clinical_room_depth_and_ratio(
    width: float, depth: float, one_sided: bool | None, status: str
) -> None:
    values: dict[str, Value] = {
        "DaylitClinicalRoom": True,
        "RoomWidth": width,
        "RoomDepth": depth,
        "RoomDepthClass": "general",
    }
    if one_sided is not None:
        values["OneSidedDaylight"] = one_sided
    assert _status("healthcare", HEALTH, "4.3.2.9", "IfcSpace", values) == {status: 1}


def test_impaired_workforce_flight_needs_1_2_m() -> None:
    for width, status in ((1.2, "pass"), (1.19, "fail")):
        values: dict[str, Value] = {"MobilityImpairedWorkforceRoute": True, "ClearWidth": width}
        assert _status("administrative", ADMIN, "4.2.9", "IfcStairFlight", values) == {status: 1}


@pytest.mark.parametrize(
    ("kind", "status"),
    [("STRAIGHT_RUN_STAIR", "pass"), ("SPIRAL_STAIR", "fail"), ("NOTDEFINED", "insufficient_data")],
)
def test_spiral_stair_on_egress_route(kind: str, status: str) -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    stair.PredefinedType = kind
    _declare(stair, {"EgressStair": True})
    assert run_norms(model, 42).counts[f"KZ-NORM-{EVAC}-5.3.7"] == {status: 1}


def test_ramp_slope_compares_magnitude() -> None:
    values: dict[str, Value] = {"IndoorPeopleRamp": True, "SlopeRatio": -0.1}
    assert _status("public", PUBLIC, "4.2.2.15", "IfcRamp", values) == {"pass": 1}


def test_rule_ids_are_registered_unique_and_implemented_once() -> None:
    ids = [rule.meta.id for rule in geometry11.RULES]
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
        assert rows[rule_id]["checkable"] == "ifc_geometry"


@pytest.mark.parametrize(
    ("document", "clause", "ifc_class", "values"),
    [
        (HEALTH, "4.3.2.9", "IfcSpace", {"DaylitClinicalRoom": True, "RoomDepth": 9.0}),
        (PRESCHOOL, "4.4.2.8", "IfcSpace", {"PreschoolBedroomBeds": True, "BedRowSpacing": 0.1}),
        (ADMIN, "4.2.9", "IfcDoor", {"MobilityImpairedWorkforceRoute": True, "ClearWidth": 0.1}),
    ],
)
def test_other_building_uses_are_skipped(
    document: str, clause: str, ifc_class: str, values: dict[str, Value]
) -> None:
    model, building = _fixture("residential")
    _declare(_place(building, ifc_class), values)
    result = run_norms(model, 42)
    assert not [f for f in result.findings if f.rule_id == f"KZ-NORM-{document}-{clause}"]
