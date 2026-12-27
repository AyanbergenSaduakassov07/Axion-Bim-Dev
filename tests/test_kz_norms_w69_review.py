"""W69 review fixes: each expectation follows the clause quote in standards/kz/norm-register.yaml."""

import pytest

from axiom.findings import CheckStatus, basis_of
from axiom.rules.kz_norms import NORM_RULES, geometry17
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import mixed

FAIL, PASS = CheckStatus.FAIL, CheckStatus.PASS
UNKNOWN, WARNING = CheckStatus.INSUFFICIENT_DATA, CheckStatus.WARNING


def _rule(suffix: str):
    return next(r for r in geometry17.RULES if r.meta.id.endswith(suffix))


@pytest.mark.parametrize("use", ["public", "school"])
@pytest.mark.parametrize(("persons", "status"), [(81, UNKNOWN), (125, UNKNOWN), (126, FAIL)])
def test_dead_end_capacity_between_80_and_125_is_undecided(use: str, persons: int, status) -> None:
    _, building = _fixture(use)
    space = _part(building, "IfcSpace")
    mixed(space, OpensToDeadEndCorridor=True, OccupantCapacity=persons)
    assert _rule("-4.2.2.31").check(space).status == status


@pytest.mark.parametrize(
    ("width", "exit_width", "status"),
    [
        (0.89, None, FAIL),
        (0.89, 0.8, FAIL),
        (1.0, 0.9, UNKNOWN),
        (1.0, 1.1, FAIL),
        (1.4, 1.2, PASS),
        (1.4, None, UNKNOWN),
    ],
)
def test_flight_width_against_the_most_populous_storey_exit(width, exit_width, status) -> None:
    _, building = _fixture("public")
    flight = _part(building, "IfcStairFlight")
    values = {"ClearWidth": width}
    if exit_width is not None:
        values["MostPopulousStoreyExitWidth"] = exit_width
    mixed(flight, lengths=values)
    result = _rule("-4.2.2.18").check(flight)
    assert result.status == status
    if (width, exit_width) == (1.0, 0.9):
        assert "purpose" in str(result)


@pytest.mark.parametrize("predefined", [None, "NOTDEFINED", "USERDEFINED"])
def test_untyped_lift_is_missing_data(predefined) -> None:
    _, building = _fixture("public")
    lift = _part(building, "IfcTransportElement")
    lift.PredefinedType = predefined
    assert _rule("-4.3.4.2").check(lift).status == UNKNOWN


def test_lift_door_warning_carries_the_declared_label() -> None:
    _, building = _fixture("public")
    lift = _part(building, "IfcTransportElement")
    lift.PredefinedType = "ELEVATOR"
    mixed(lift, {"LiftDoorOpeningWidth": 0.8}, NewConstruction=True)
    result = _rule("-4.3.4.2").check(lift)
    assert result.status == WARNING
    assert basis_of(result.evidence) == "declared"


def test_partly_checked_clauses_never_pass() -> None:
    model, building = _fixture("school")
    space = _part(building, "IfcSpace")
    mixed(space, PupilToilet=True, ToiletsInClosedCabins=True, SeparateAccessibleToiletsProvided=True)
    assert _rule("-5.4.3.16").check(space).status == UNKNOWN
    door = _part(building, "IfcDoor")
    mixed(
        door,
        CorridorToStairExit=True,
        CinemaClubTheatreOrSportsBuilding=False,
        EvacueeCount=100,
        FireResistanceDegree="III",
    )
    _pset(door, "Pset_DoorCommon", ClearWidth=model.createIfcLengthMeasure(1000.0))
    assert _rule("-4.2.2.28").check(door).status == UNKNOWN


def test_enumerated_fire_resistance_degree_is_missing_data() -> None:
    model, building = _fixture("public")
    door = _part(building, "IfcDoor")
    mixed(door, CorridorToStairExit=True, CinemaClubTheatreOrSportsBuilding=False, EvacueeCount=100)
    value = model.createIfcPropertyEnumeratedValue(
        "FireResistanceDegree", None, [model.createIfcLabel("III")]
    )
    pset = next(
        r.RelatingPropertyDefinition
        for r in door.IsDefinedBy
        if r.RelatingPropertyDefinition.Name == "Axiom_KzNorm"
    )
    pset.HasProperties = [*pset.HasProperties, value]
    assert _rule("-4.2.2.28").check(door).status == UNKNOWN


@pytest.mark.parametrize(
    ("room", "kind", "values", "area", "status"),
    [
        ("bedroom", "general", {"PreschoolAgeGroup": True}, 49, FAIL),
        ("bedroom", "general", {"PreschoolAgeGroup": False}, 36, PASS),
        ("bedroom", "general", {"PreschoolAgeGroup": False}, 35, FAIL),
        ("bedroom", "general", {}, 60, UNKNOWN),
        ("bedroom", "development_centre", {"NurseryGroup": True, "ChildCount": 20}, 35, FAIL),
        ("bedroom", "development_centre", {"NurseryGroup": True, "ChildCount": 20}, 36, PASS),
        ("bedroom", "development_centre", {"NurseryGroup": False, "ChildCount": 20}, 39, FAIL),
        ("bedroom", "development_centre", {"ChildCount": 20}, 60, UNKNOWN),
        ("bedroom", "small", {"PreschoolAgeGroup": True}, 60, UNKNOWN),
        ("toilet", "general", {}, 15, FAIL),
        ("toilet", "small", {}, 16, PASS),
        ("toilet", "development_centre", {"ChildCount": 20}, 15, FAIL),
        ("toilet", "development_centre", {"ChildCount": 20}, 16, PASS),
        ("toilet", "development_centre", {"ChildCount": 10}, 11, FAIL),
        ("toilet", "development_centre", {"ChildCount": 10}, 12, PASS),
        ("toilet", "development_centre", {}, 60, UNKNOWN),
    ],
)
def test_group_cell_quoted_areas(room, kind, values, area, status) -> None:
    _, building = _fixture("preschool")
    space = _part(building, "IfcSpace")
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", float(area))
    mixed(space, GroupCellRoom=room, PreschoolType=kind, **values)
    assert _rule("-4.4.2.6").check(space).status == status


def test_group_cell_inputs_are_listed() -> None:
    meta = next(r.meta for r in NORM_RULES if r.meta.id.endswith("3.02-110-2012-4.4.2.6"))
    for key in ("ChildCount", "NurseryGroup", "PreschoolAgeGroup"):
        assert f"Axiom_KzNorm.{key}" in meta.required_inputs
