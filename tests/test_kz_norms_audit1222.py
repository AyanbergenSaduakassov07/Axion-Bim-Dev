"""Regression tests for the 2026-12-22 AI norm audit fixes (advisory, not the G-10 sign-off)."""

import ifcopenshell.api
import ifcopenshell.guid

from axiom.rules.kz_norms import run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity

INPUTS = "Axiom_KzNorm"
DOCS = {
    "evac": "2.02-01-2023",
    "home": "3.02-101-2012",
    "public": "3.02-107-2014",
    "admin": "3.02-108-2013",
    "pre": "3.02-110-2012",
    "health": "3.02-113-2014",
    "access": "3.06-101-2012",
    "lift": "3.02-109-2012",
}


def counts(model: object, doc: str, clause: str) -> dict[str, int]:
    return run_norms(model, 42).counts[f"KZ-NORM-{DOCS[doc]}-{clause}"]


def declare(element: object, **values: object) -> None:
    model = element.file
    _pset(
        element,
        INPUTS,
        **{
            k: model.createIfcLengthMeasure(v * 1000) if isinstance(v, float) else v
            for k, v in values.items()
        },
    )


def test_egress_landing_applies_to_every_use() -> None:
    for use in ("public", "school", "healthcare", "multifunctional"):
        model, building = _fixture(use)
        stair = _part(building, "IfcStair")
        landing = _part(stair, "IfcSlab")
        landing.PredefinedType = "LANDING"
        flight = _part(stair, "IfcStairFlight")
        model.createIfcRelConnectsElements(ifcopenshell.guid.new(), None, None, None, None, landing, flight)
        for obj, width in ((flight, 1200), (landing, 1000)):
            _pset(obj, f"Pset_{obj.is_a()[3:]}Common", ClearWidth=model.createIfcLengthMeasure(width))
        declare(landing, OnEgressRoute=True, AdjoiningFlightClearWidth=1.2)
        assert counts(model, "evac", "5.3.20") == {"fail": 1}, use


def one(use: str, doc: str, clause: str, ifc_class: str, **values: object) -> dict[str, int]:
    model, building = _fixture(use)
    declare(_part(building, ifc_class), **values)
    return counts(model, doc, clause)


def test_small_storey_needs_emergency_exit_flag() -> None:
    scope = {"ResidentialStoreyExits": True, "ApartmentAreaOnStorey": 400}
    assert one("residential", "home", "4.2.25", "IfcBuildingStorey", **scope) == {"insufficient_data": 1}
    ok = one(
        "residential",
        "home",
        "4.2.25",
        "IfcBuildingStorey",
        **scope,
        EmergencyExitsForApartmentsAbove15m=True,
    )
    assert ok == {"pass": 1}


def test_gallery_stairs_below_500_need_end_exits() -> None:
    scope = {"GalleryCorridorStorey": True, "BuildingStoreyCount": 9, "ApartmentAreaOnStorey": 400}
    assert one("residential", "home", "4.2.26", "IfcBuildingStorey", **scope, Type1StairExitCount=1) == {
        "insufficient_data": 1
    }


def test_sloped_ceiling_height_is_not_a_failure() -> None:
    values = {"SlopedCeilingRoom": True, "AreaBelow2_5mPercent": 40, "MinUsableHeight": 1.0}
    assert one("residential", "home", "4.4.4.24", "IfcSpace", **values) == {"pass": 1}


def test_technical_compartment_area_is_never_taken_from_one_space() -> None:
    scope = {"NonSectionalTechnicalCompartment": True}
    assert one("residential", "home", "4.2.13", "IfcSpace", **scope) == {"insufficient_data": 1}
    decided = {**scope, "CompartmentArea": 400}
    assert one("residential", "home", "4.2.13", "IfcSpace", **decided) == {"insufficient_data": 1}
    ok = one("residential", "home", "4.2.13", "IfcSpace", **decided, SeparatedByType1Partitions=True)
    assert ok == {"pass": 1}


def test_clinical_room_minimum_depth_by_class() -> None:
    base = {"DaylitClinicalRoom": True, "RoomWidth": 3.0, "RoomDepth": 4.0, "OneSidedDaylight": True}
    assert one("healthcare", "health", "4.3.2.9", "IfcSpace", **base) == {"insufficient_data": 1}
    assert one("healthcare", "health", "4.3.2.9", "IfcSpace", **base, RoomDepthClass="general") == {"pass": 1}
    assert one("healthcare", "health", "4.3.2.9", "IfcSpace", **base, RoomDepthClass="specialist") == {
        "fail": 1
    }


def _l1_storey(*windows: tuple[float, str | None]) -> dict[str, int]:
    model, building = _fixture("residential")
    storey = _part(building, "IfcBuildingStorey")
    for area, tag in windows:
        window = _part(building, "IfcWindow")
        ifcopenshell.api.run("aggregate.unassign_object", model, products=[window])
        ifcopenshell.api.run("spatial.assign_container", model, products=[window], relating_structure=storey)
        extra = {"StairwellTag": tag} if tag else {}
        _pset(window, INPUTS, StairL1Window=True, OpenableSashArea=model.createIfcReal(area), **extra)
    return counts(model, "home", "4.4.3.3")


def test_l1_window_area_adds_up_per_stairwell() -> None:
    assert _l1_storey((0.7, "A"), (0.6, "A")) == {"pass": 1, "not_applicable": 1}


def test_l1_windows_of_two_stairwells_are_not_summed() -> None:
    assert _l1_storey((0.7, "A"), (0.7, "B")) == {"fail": 2}  # 1.4 m2 in total, 0.7 m2 each
    assert _l1_storey((0.7, None), (0.7, None)) == {"insufficient_data": 2}  # which stairwell? unknown
    assert _l1_storey((1.2, None), (0.7, None)) == {"pass": 1, "insufficient_data": 1}
    assert _l1_storey((0.7, None)) == {"fail": 1}  # alone on its storey it is its own stairwell


def test_ward_corridor_up_to_42_m_needs_no_partitions() -> None:
    scope = {"WardCorridor": True}
    assert one("healthcare", "health", "4.2.14", "IfcSpace", **scope, CorridorLength=30.0) == {"pass": 1}
    long = {**scope, "CorridorLength": 50.0}
    assert one("healthcare", "health", "4.2.14", "IfcSpace", **long) == {"insufficient_data": 1}
    assert one("healthcare", "health", "4.2.14", "IfcSpace", **long, MaxCorridorSectionLength=45.0) == {
        "fail": 1
    }


def test_porch_needs_canopy_over_steps() -> None:
    model, building = _fixture("residential")
    stair = _part(building, "IfcStair", "Лестница входного крыльца")
    flight = _part(stair, "IfcStairFlight")
    landing = _part(stair, "IfcSlab")
    landing.PredefinedType = "LANDING"
    metre = model.createIfcLengthMeasure
    _pset(landing, "Pset_SlabCommon", ClearWidth=metre(1200), ClearDepth=metre(1200))
    _pset(flight, "Pset_StairFlightCommon", ClearWidth=metre(1000))
    assert counts(model, "home", "4.4.2.13") == {"insufficient_data": 1}
    _pset(stair, INPUTS, HasCanopyOverSteps=False)
    assert counts(model, "home", "4.4.2.13") == {"fail": 1}
    _pset(stair, INPUTS, HasCanopyOverSteps=True)
    assert counts(model, "home", "4.4.2.13") == {"pass": 1}


def test_straight_landing_reads_depth_along_travel_not_lateral_width() -> None:
    scope = {"StraightFlightLanding": True}

    def landing(**values: object) -> dict[str, int]:
        model, building = _fixture("public")
        slab = _part(building, "IfcSlab")
        slab.PredefinedType = "LANDING"
        _pset(slab, INPUTS, **scope, **{k: model.createIfcLengthMeasure(v) for k, v in values.items()})
        return counts(model, "public", "4.2.2.19")

    assert landing(ClearWidth=1500) == {"insufficient_data": 1}  # lateral width is no evidence
    assert landing(ClearDepth=900) == {"fail": 1}
    assert landing(ClearDepth=1000) == {"pass": 1}


def test_residential_flight_of_0_9_m_is_not_failed_for_width() -> None:
    values = {"CommonStairFlight": True, "Headroom": 2.0, "ClearWidth": 0.5}
    assert one("residential", "home", "4.4.3.16", "IfcStairFlight", **values) == {"pass": 1}
    assert one("residential", "home", "4.4.3.16", "IfcStairFlight", **{**values, "Headroom": 1.9}) == {
        "fail": 1
    }


def test_preschool_guard_needs_the_rest_of_the_clause() -> None:
    values = {"PreschoolGuard": True, "GuardHeight": 1.2, "VerticalGuardGap": 0.1}
    assert one("preschool", "pre", "4.4.4.4", "IfcRailing", **values) == {"insufficient_data": 1}
    rest = {
        "HasHorizontalGuardDivisions": False,
        "NoSharpTopElements": True,
        "StairHandrailsAt0_85mAnd0_5m": True,
    }
    assert one("preschool", "pre", "4.4.4.4", "IfcRailing", **values, **rest) == {"pass": 1}
    assert one(
        "preschool", "pre", "4.4.4.4", "IfcRailing", **values, **{**rest, "NoSharpTopElements": False}
    ) == {"fail": 1}


def test_bath_height_uses_declared_complex_capacity() -> None:
    def room(**values: object) -> dict[str, int]:
        model, building = _fixture("public")
        space = _part(building, "IfcSpace", "основное помещение бани")
        _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 3400)
        _pset(space, "Pset_SpaceOccupancyRequirements", OccupancyNumber=10)  # one room: no evidence
        if values:
            _pset(space, INPUTS, **values)
        return counts(model, "public", "4.1.6")

    assert room() == {"insufficient_data": 1}
    assert room(BathComplexCapacity=50) == {"pass": 1}
    assert room(BathComplexCapacity=100) == {"fail": 1}  # 3,4 m < 3,6 m for 100 places or more


def raw(use: str, doc: str, clause: str, ifc_class: str, **values: object) -> dict[str, int]:
    """Plain numbers, as the property-based rules read them."""
    model, building = _fixture(use)
    _pset(_part(building, ifc_class), INPUTS, **values)
    return counts(model, doc, clause)


def test_exit_width_tables_are_never_passed_without_the_table() -> None:
    hall = {"HallExitDoor": True, "HallOccupants": 80.0, "ExitWidthM": 1.5}
    assert raw("public", "public", "4.2.2.34", "IfcDoor", **hall) == {"insufficient_data": 1}
    assert raw("public", "public", "4.2.2.34", "IfcDoor", **{**hall, "ExitWidthM": 1.1}) == {"fail": 1}
    exit_ = {"EvacuationExitDoor": True, "ExitWidthM": 1.2}
    assert raw("administrative", "admin", "4.2.7", "IfcDoor", **exit_) == {"insufficient_data": 1}
    assert raw("administrative", "admin", "4.2.7", "IfcDoor", **{**exit_, "ExitWidthM": 0.7}) == {"fail": 1}


def test_stairwell_door_fail_needs_a_stairwell_or_pressurised_lobby_flag() -> None:
    def door(**values: object) -> dict[str, int]:
        model, building = _fixture("residential")
        element = _part(building, "IfcDoor")
        _pset(element, "Pset_DoorCommon", SelfClosing=True)
        _pset(element, INPUTS, CommonCorridorStairwellOrLiftLobbyDoor=True, HasRebateSeals=False, **values)
        return counts(model, "evac", "5.3.51")

    assert door() == {"insufficient_data": 1}
    assert door(StairwellDoorToCommonCorridor=True) == {"fail": 1}
    assert door(PressurisedLiftLobbyDoor=True) == {"fail": 1}
    assert door(StairwellDoorToCommonCorridor=False, PressurisedLiftLobbyDoor=False) == {"not_applicable": 1}


def test_concierge_needs_wc_and_no_sleeping_place() -> None:
    def room(**values: object) -> dict[str, int]:
        model, building = _fixture("residential")
        space = _part(building, "IfcSpace", "Консьерж")
        space.LongName = "Рабочее помещение консьержа"
        _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", 4.0)
        _pset(space, INPUTS, HousingClass="III", **values)
        return counts(model, "home", "4.4.2.5")

    assert room() == {"insufficient_data": 1}
    assert room(HasWCWithSinkEnteredFromWorkRoom=True, HasSleepingPlace=False) == {"pass": 1}
    assert room(HasWCWithSinkEnteredFromWorkRoom=True, HasSleepingPlace=True) == {"fail": 1}


def test_spiral_flight_inside_a_plain_stair_fails_5_3_7() -> None:
    model, building = _fixture("public")
    stair = _part(building, "IfcStair")
    stair.PredefinedType = "STRAIGHT_RUN_STAIR"
    flight = _part(stair, "IfcStairFlight")
    flight.PredefinedType = "SPIRAL"
    declare(stair, EgressStair=True)
    assert counts(model, "evac", "5.3.7") == {"fail": 1}


def test_entrance_threshold_without_declared_role_is_not_evaluated() -> None:
    model, building = _fixture("public")
    _part(building, "IfcDoor")
    assert counts(model, "access", "4.3.2.5") == {"not_evaluated": 1}


def mixed(element: object, lengths: dict[str, float] | None = None, **plain: object) -> None:
    """Plain numbers and flags next to metre lengths (IfcLengthMeasure, as the file units expect)."""
    model = element.file
    values = {k: model.createIfcLengthMeasure(v * 1000) for k, v in (lengths or {}).items()}
    _pset(element, INPUTS, **values, **plain)


def lift_case(clause: str, ifc_class: str, lengths: dict[str, float] | None = None, **plain: object):
    model, building = _fixture("multifunctional")
    mixed(_part(building, ifc_class), lengths, **plain)
    return counts(model, "lift", clause)


def test_office_height_needs_scope_and_height() -> None:
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис 101")
    assert counts(model, "lift", "4.4.1.9") == {"insufficient_data": 1}
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2600)
    assert counts(model, "lift", "4.4.1.9") == {"fail": 1}
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис 101")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700)
    assert counts(model, "lift", "4.4.1.9") == {"pass": 1}
    model, building = _fixture("multifunctional")
    _part(building, "IfcSpace", "Склад")
    assert counts(model, "lift", "4.4.1.9") == {"not_evaluated": 1}
    model, building = _fixture("multifunctional")
    hall = _part(building, "IfcSpace", "Зал")
    mixed(hall, MultiUseOfficeScope=False)
    assert counts(model, "lift", "4.4.1.9") == {"not_applicable": 1}


def test_lift_speed_range_is_inclusive_and_scoped() -> None:
    def speed(**values: object) -> dict[str, int]:
        model, building = _fixture("multifunctional")
        lift = _part(building, "IfcTransportElement")
        lift.PredefinedType = "ELEVATOR"
        mixed(lift, **values)
        return counts(model, "lift", "4.4.3.3")

    p = {"LiftUse": "passenger"}
    assert speed(HighRiseBuilding=True, RatedSpeedMps=1.6, **p) == {"pass": 1}
    assert speed(HighRiseBuilding=True, RatedSpeedMps=7.0, **p) == {"pass": 1}
    assert speed(HighRiseBuilding=True, RatedSpeedMps=1.0, **p) == {"fail": 1}
    # freight and fire lifts are outside 4.4.3.3; an undeclared use cannot be told apart
    assert speed(HighRiseBuilding=True, RatedSpeedMps=1.0, LiftUse="freight") == {"not_applicable": 1}
    assert speed(HighRiseBuilding=True, RatedSpeedMps=1.0, LiftUse="fire") == {"not_applicable": 1}
    assert speed(HighRiseBuilding=True, RatedSpeedMps=1.0) == {"insufficient_data": 1}
    assert speed(HighRiseBuilding=True, **p) == {"insufficient_data": 1}
    assert speed(HighRiseBuilding=False, RatedSpeedMps=1.0) == {"not_applicable": 1}
    assert speed(RatedSpeedMps=1.0) == {"not_evaluated": 1}


def test_fire_lift_count_depends_on_height() -> None:
    def count(**values: object) -> dict[str, int]:
        model, building = _fixture("multifunctional")
        mixed(building, **values)
        return counts(model, "lift", "4.3.26")

    one = {"FireCompartmentCount": 1, "UndergroundStoreyCount": 0}
    assert count(BuildingHeightM=40, FireLiftCount=1, **one) == {"pass": 1}
    assert count(BuildingHeightM=40, FireLiftCount=0, **one) == {"fail": 1}
    assert count(BuildingHeightM=80, FireLiftCount=1, **one) == {"fail": 1}
    assert count(BuildingHeightM=80, FireLiftCount=2, **one) == {"pass": 1}
    assert count(FireLiftCount=2, **one) == {"insufficient_data": 1}
    assert count(BuildingHeightM=40, **one) == {"insufficient_data": 1}


def test_fire_lift_count_is_per_compartment_and_underground_aware() -> None:
    def count(**values: object) -> dict[str, int]:
        model, building = _fixture("multifunctional")
        mixed(building, BuildingHeightM=40, FireLiftCount=2, **values)
        return counts(model, "lift", "4.3.26")

    # a building-wide total says nothing about each compartment
    assert count() == {"insufficient_data": 1}
    assert count(FireCompartmentCount=2, UndergroundStoreyCount=0) == {"insufficient_data": 1}
    # underground space with two or more storeys needs its own lift: not decidable from one total
    assert count(FireCompartmentCount=1) == {"insufficient_data": 1}
    assert count(FireCompartmentCount=1, UndergroundStoreyCount=2) == {"insufficient_data": 1}
    assert count(FireCompartmentCount=1, UndergroundStoreyCount=1) == {"pass": 1}


def test_fire_lift_distance_applies_from_50_m() -> None:
    assert lift_case("4.3.15", "IfcBuildingStorey", LevelAboveGradeM=30) == {"not_applicable": 1}
    assert lift_case("4.3.15", "IfcBuildingStorey") == {"not_evaluated": 1}
    ok = {"LevelAboveGradeM": 60, "FireLiftLobbyExitsToStreet": True}
    assert lift_case("4.3.15", "IfcBuildingStorey", {"MaxDistanceToFireLiftM": 60.0}, **ok) == {"pass": 1}
    assert lift_case("4.3.15", "IfcBuildingStorey", {"MaxDistanceToFireLiftM": 61.0}, **ok) == {"fail": 1}
    assert lift_case(
        "4.3.15", "IfcBuildingStorey", {"MaxDistanceToFireLiftM": 20.0}, LevelAboveGradeM=60
    ) == {"insufficient_data": 1}


def _tower(first: dict, upper: dict) -> dict[str, int]:
    model, building = _fixture("multifunctional")
    for values in (first, upper):
        lengths = {k: v for k, v in values.items() if k == "MaxDistanceToFireLiftM"}
        plain = {k: v for k, v in values.items() if k != "MaxDistanceToFireLiftM"}
        mixed(_part(building, "IfcBuildingStorey"), lengths, **plain)
    return counts(model, "lift", "4.3.15")


def test_fire_lift_street_exit_is_checked_on_the_first_storey_only() -> None:
    dist = {"MaxDistanceToFireLiftM": 40.0}
    top = {"LevelAboveGradeM": 60, **dist}
    # a truthful False on an upper storey is not the first-storey exit: no FAIL
    assert _tower(
        {"LevelAboveGradeM": 0, "FireLiftLobbyExitsToStreet": True},
        {**top, "FireLiftLobbyExitsToStreet": False},
    ) == {"pass": 2}
    # the first storey decides the exit; undeclared there is insufficient_data
    assert _tower({"LevelAboveGradeM": 0}, top) == {"insufficient_data": 1, "pass": 1}
    assert _tower({"LevelAboveGradeM": 0, "FireLiftLobbyExitsToStreet": False}, top) == {"fail": 1, "pass": 1}
    assert _tower({"LevelAboveGradeM": 0, "FireLiftLobbyExitsToStreet": True}, top) == {"pass": 2}
    # no level from 50 m: the first storey has nothing to check
    assert _tower({"LevelAboveGradeM": 0}, {"LevelAboveGradeM": 30}) == {"not_applicable": 2}


def test_control_panel_distance_and_room_content() -> None:
    clean = {"NoUnrelatedDevicesInControlRoom": True}
    assert lift_case("4.4.3.14", "IfcTransportElement", {"ShaftToControlPanelM": 3.0}, **clean) == {"pass": 1}
    assert lift_case("4.4.3.14", "IfcTransportElement", {"ShaftToControlPanelM": 3.5}, **clean) == {"fail": 1}
    assert lift_case("4.4.3.14", "IfcTransportElement", {"ShaftToControlPanelM": 2.0}) == {
        "insufficient_data": 1
    }


def _exit_door(operation: str | None, fire_exit: bool | None, **declared: object) -> dict[str, int]:
    model, building = _fixture("public")
    door = _part(building, "IfcDoor")
    if operation:
        door.OperationType = operation
    if fire_exit is not None:
        _pset(door, "Pset_DoorCommon", FireExit=fire_exit)
    if declared:
        mixed(door, **declared)
    return counts(model, "evac", "5.2.2")


def test_egress_door_operation_is_fail_only() -> None:
    assert _exit_door("SLIDING_TO_LEFT", True) == {"fail": 1}
    assert _exit_door("REVOLVING", True) == {"fail": 1}
    assert _exit_door("ROLLINGUP", True) == {"fail": 1}
    assert _exit_door("SINGLE_SWING_LEFT", True, Turnstile=True) == {"fail": 1}
    assert _exit_door("SLIDING_TO_LEFT", False) == {"not_applicable": 1}
    assert _exit_door("SLIDING_TO_LEFT", None) == {"insufficient_data": 1}
    assert _exit_door("SINGLE_SWING_LEFT", True) == {"insufficient_data": 1}
    assert _exit_door(None, True) == {"insufficient_data": 1}
