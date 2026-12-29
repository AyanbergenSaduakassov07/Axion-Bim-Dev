"""False verdicts found by the W71 audit of rules against their register quotes."""

from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import counts, one


def _door_threshold(height: float, *, external: bool) -> dict[str, int]:
    model, building = _fixture("public")
    door = _part(building, "IfcDoor")
    _pset(
        door,
        "Pset_DoorCommon",
        HandicapAccessible=True,
        IsExternal=external,
        ThresholdHeight=model.createIfcLengthMeasure(height),
    )
    return counts(model, "access", "4.3.2.5")


def test_internal_threshold_above_14mm_fails() -> None:
    assert _door_threshold(50.0, external=False) == {"fail": 1}
    assert _door_threshold(0.0, external=False) == {"pass": 1}
    # 0..14 mm indoors is allowed only for a production necessity the model does not state
    assert _door_threshold(10.0, external=False) == {"insufficient_data": 1}
    assert _door_threshold(10.0, external=True) == {"pass": 1}


def _corridor(height: float) -> object:
    model, building = _fixture("public")
    space = _part(building, "IfcSpace", "office corridor")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", height)
    return model


def test_office_corridor_may_be_lowered_to_2_5() -> None:
    lowered = _corridor(2800.0)
    assert "fail" not in counts(lowered, "public", "4.1.6")
    assert counts(lowered, "public", "4.1.7") == {"pass": 1}
    assert counts(_corridor(2400.0), "public", "4.1.7") == {"fail": 1}


def _level_edge(guard: float) -> dict[str, int]:
    return one(
        "public",
        "public",
        "4.2.2.57",
        "IfcSpace",
        OpenLevelEdge=True,
        StageAudienceEdge=False,
        FloorLevelDifference=1.5,
        ChildrenUseLevelEdge=True,
        EquivalentFallProtection=False,
        GuardHeight=guard,
    )


def test_low_guard_fails_where_children_are() -> None:
    assert _level_edge(0.8) == {"fail": 1}
    assert _level_edge(1.0) == {"insufficient_data": 1}
    assert _level_edge(1.1) == {"pass": 1}


def test_two_exits_need_no_emergency_exit() -> None:
    result = one(
        "residential",
        "home",
        "4.2.25",
        "IfcBuildingStorey",
        ResidentialStoreyExits=True,
        ApartmentAreaOnStorey=400,
        EvacuationExitCount=2,
        EmergencyExitsForApartmentsAbove15m=False,
    )
    assert result == {"pass": 1}


def test_two_gallery_stairs_need_no_end_exits() -> None:
    result = one(
        "residential",
        "home",
        "4.2.26",
        "IfcBuildingStorey",
        GalleryCorridorStorey=True,
        BuildingStoreyCount=9,
        ApartmentAreaOnStorey=400,
        Type1StairExitCount=2,
    )
    assert result == {"pass": 1}


def test_staff_room_area_alone_is_not_a_pass() -> None:
    # the register quote is cut at "оборудованная": the equipment part cannot be checked
    for area, expected in ((11.0, "fail"), (13.0, "insufficient_data"), (20.0, "insufficient_data")):
        model, building = _fixture("healthcare")
        space = _part(building, "IfcSpace", "staff room")
        _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", area)
        assert counts(model, "health", "4.3.6.17.2") == {expected: 1}, area


def test_preschool_corridor_not_passed_by_4_1_7() -> None:
    model, building = _fixture("preschool")
    space = _part(building, "IfcSpace", "corridor")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700.0)
    assert "pass" not in counts(model, "public", "4.1.7")


def test_zero_exits_fails_even_with_emergency_exit_flag() -> None:
    result = one(
        "residential",
        "home",
        "4.2.25",
        "IfcBuildingStorey",
        ResidentialStoreyExits=True,
        ApartmentAreaOnStorey=400,
        EvacuationExitCount=0,
        EmergencyExitsForApartmentsAbove15m=True,
    )
    assert result == {"fail": 1}
