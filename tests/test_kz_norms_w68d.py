"""W68d: counts, declared lengths and the crossfall use the shared domain check (invalid is never a PASS)."""

import pytest

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULES
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import mixed

INPUTS = "Axiom_KzNorm"


def _check(suffix: str):
    return next(r for r in NORM_RULES if r.meta.id.endswith(suffix)).check


def _reception(count):
    _, building = _fixture("public")
    room = _part(building, "IfcSpace")
    _pset(room, INPUTS, AccessibleVisitorReception=True, WorkstationCount=count)
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", 12.0)
    return _check("-4.3.6.9")(room), "WorkstationCount"


def _porch(count):
    _, building = _fixture("preschool")
    guard = _part(building, "IfcRailing")
    mixed(guard, {"GuardHeight": 0.8}, ChildGuardCase="porch", PorchStepCount=count)
    return _check("-4.2.2.3")(guard), "PorchStepCount"


def _lift_rows(count):
    _, building = _fixture("administrative")
    space = _part(building, "IfcSpace")
    lengths = {"LobbyClearWidth": 2.6, "ShallowestCabinDepth": 2.0, "DeepestCabinDepth": 2.1}
    mixed(space, lengths, LiftLobby=True, LiftRowCount=count)
    return _check("-4.4.3.4")(space), "LiftRowCount"


def _crossfall(value):
    _, building = _fixture("public")
    space = _part(building, "IfcSpace")
    _pset(space, INPUTS, AccessibleEntranceSurface="vestibule", EntranceCrossfallPercent=value)
    return _check("-4.3.2.2")(space), "EntranceCrossfallPercent"


def _rooms(count):
    _, building = _fixture("residential")
    space = _part(building, "IfcSpace", "Apartment total")
    _pset(space, INPUTS, HousingClass="IV", HabitableRooms=count, Multilevel=False, AccessibleDwelling=False)
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", 26.6)
    return _check("-table-7")(space), "HabitableRooms"


def _height(metres):
    _, building = _fixture("public")
    space = _part(building, "IfcSpace")
    mixed(
        space,
        {"FireDesignBuildingHeight": metres, "StairDoorAxisSpacing": 2.5},
        SmokeFreeStairDoorPair=True,
    )
    return _check("-4.2.2.63")(space), "FireDesignBuildingHeight"


@pytest.mark.parametrize(
    ("run", "good", "bad"),
    [
        (_reception, 1, (1.5, -1, 0)),
        (_porch, 3, (2.5, -1)),
        (_lift_rows, 1, (1.5, -1, 0)),
        (_rooms, 1, (1.5, -2, 0)),
        (_height, 30.0, (-5.0,)),
    ],
    ids=["workstations", "porch", "lift-rows", "rooms", "length"],
)
def test_invalid_value_is_insufficient_and_not_declared(run, good, bad) -> None:
    result, key = run(good)
    assert result.status == CheckStatus.PASS
    assert key in result.evidence["declared_inputs"]
    for value in bad:
        result, key = run(value)
        assert result.status == CheckStatus.INSUFFICIENT_DATA, value
        assert "invalid" in result.message and key in result.message, value
        assert key not in result.evidence.get("declared_inputs", []), value


def test_zero_porch_steps_is_a_valid_count() -> None:
    result, _ = _porch(0)
    assert result.status == CheckStatus.NOT_APPLICABLE


def test_zero_length_stays_missing_as_before() -> None:
    result, key = _height(0.0)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert key not in result.evidence.get("declared_inputs", [])


def test_signed_crossfall_stays_valid() -> None:
    result, key = _crossfall(1.5)
    assert result.status == CheckStatus.PASS and key in result.evidence["declared_inputs"]
    assert _crossfall(-1.5)[0].status == CheckStatus.FAIL


def _lift_rows_absent():
    _, building = _fixture("administrative")
    space = _part(building, "IfcSpace")
    mixed(space, {"LobbyClearWidth": 2.6}, LiftLobby=True)
    return _check("-4.4.3.4")(space)


@pytest.mark.parametrize("value", [None, 0, 1.5, -1, 3])
def test_lift_rows_hint_on_every_insufficient_result(value) -> None:
    result = _lift_rows_absent() if value is None else _lift_rows(value)[0]
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert "LiftRowCount" in result.message and result.message.endswith("(1 или 2).")
    assert ("invalid" in result.message) == (value in (0, 1.5, -1))


def test_boolean_crossfall_is_insufficient() -> None:
    result, key = _crossfall(True)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert key not in result.evidence.get("declared_inputs", [])
