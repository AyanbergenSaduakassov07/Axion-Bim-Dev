"""Known-answer IFCs for the advisory fire-safety checks (СП РК 2.02-101-2022)."""

from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.rules.engine import AuditOutput
from axiom.rules.kz_fire import FIRE_RULE_IDS, FIRE_RULES, common, exits, run_fire, stairs
from axiom.services.gate import ADVISORY_RULE_IDS
from tests.test_kz_mgn import _element, _model, _pset

OCCUPANCY_WIDTH = "KZ-FIRE-007"
FLIGHT_OCCUPANCY_WIDTH = "KZ-FIRE-008"
EXIT_SPACING = "KZ-FIRE-009"
FLIGHT_CLASS_WIDTH = "KZ-FIRE-010"
CORRIDOR_SECTION = "KZ-FIRE-012"
APARTMENT_TRAVEL = "KZ-FIRE-013"


def _run(tmp_path: Path, model: ifcopenshell.file) -> AuditOutput:
    path = tmp_path / "fire.ifc"
    model.write(str(path))
    return run_fire(path, 1)


def _exit(
    model: ifcopenshell.file, width: float, height: float, clear: float | None = None, *, fire_exit=True
):
    door = _element(model, "IfcDoor")
    door.OverallWidth, door.OverallHeight = width, height  # millimetres
    values: dict[str, object] = {"FireExit": fire_exit}
    if clear is not None:
        values["ClearWidth"] = model.createIfcPositiveLengthMeasure(clear)
    _pset(door, "Pset_DoorCommon", **values)
    return door


def _keys(out: AuditOutput, rule_id: str) -> dict[str | None, str]:
    return {f.global_id: f.issue_key for f in out.findings if f.rule_id == rule_id}


def _missing(out: AuditOutput, rule_id: str, global_id: str) -> list[str]:
    (f,) = [f for f in out.findings if f.rule_id == rule_id and f.global_id == global_id]
    return f.evidence["missing_inputs"]


def test_exit_width_uses_clear_width_and_overall_as_upper_bound(tmp_path):
    model = _model()
    narrow = _exit(model, 1000, 2100, clear=850)
    ok = _exit(model, 1000, 2100, clear=900)  # exactly 0.9 m passes ("не менее")
    tight = _exit(model, 880, 2100)  # overall below 0.9 m: a definite failure
    unknown = _exit(model, 1000, 2100)  # overall fine, clear width unknown
    _exit(model, 700, 1800, fire_exit=False)  # not an evacuation exit
    out = _run(tmp_path, model)
    keys = _keys(out, "KZ-FIRE-001")
    assert keys == {
        narrow.GlobalId: "exit:width",
        tight.GlobalId: "exit:width",
        unknown.GlobalId: "exit:width_unknown",
    }
    assert ok.GlobalId not in keys
    assert _missing(out, "KZ-FIRE-001", unknown.GlobalId) == ["Pset_DoorCommon.ClearWidth"]
    assert out.counts["KZ-FIRE-001"] == {"fail": 2, "insufficient_data": 1, "pass": 1, "not_applicable": 1}
    (f,) = [f for f in out.findings if f.rule_id == "KZ-FIRE-001" and f.global_id == narrow.GlobalId]
    assert f.evidence["clause"] == "5.2.2" and "СП РК 2.02-101-2022" in f.message


def _space_boundary(
    door: ifcopenshell.entity_instance, occupancy: int | None, *, external: bool = False
) -> ifcopenshell.entity_instance:
    model = door.file
    space = _element(model, "IfcExternalSpatialElement" if external else "IfcSpace")
    if occupancy is not None:
        _pset(
            space, "Pset_SpaceOccupancyRequirements", OccupancyNumber=model.createIfcCountMeasure(occupancy)
        )
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, space, door, None, "PHYSICAL", "EXTERNAL"
    )
    return space


@pytest.mark.parametrize(
    ("occupancy", "overall", "clear", "status", "key"),
    [
        (51, 1300, 1100, "fail", "exit:width"),
        (51, 1300, 1200, "pass", None),
        (51, 1150, None, "fail", "exit:width"),
        (51, 1200, None, "insufficient_data", "exit:width_unknown"),
        (30, 1300, 1100, "insufficient_data", "exit:class_unknown"),
        (50, 1300, 1200, "insufficient_data", "exit:class_unknown"),
        (10, 1300, 1100, "not_applicable", None),
        (15, 1300, 1100, "not_applicable", None),
        (None, 1300, 1100, "insufficient_data", "exit:occupancy_unknown"),
    ],
)
def test_exit_width_by_occupancy(
    tmp_path: Path,
    *,
    occupancy: int | None,
    overall: float,
    clear: float | None,
    status: str,
    key: str | None,
) -> None:
    model = _model()
    door = _exit(model, overall, 2100, clear)
    space = _space_boundary(door, occupancy)

    out = _run(tmp_path, model)

    assert out.counts.get(OCCUPANCY_WIDTH) == {status: 1}
    findings = [f for f in out.findings if f.rule_id == OCCUPANCY_WIDTH]
    if key is None:
        assert findings == []
        return
    (finding,) = findings
    assert finding.issue_key == key
    assert finding.status == status
    assert finding.evidence["clause"] == "5.2.2"
    assert finding.evidence["occupancy_number"] == occupancy
    assert finding.evidence["space_global_ids"] == [space.GlobalId]
    if occupancy is not None:
        assert finding.actual is not None and f"{occupancy} persons" in finding.actual
    if status == "fail":
        assert "Ф1.3/Ф1.4" in finding.message and "confirm" in finding.message.lower()
        assert finding.actual is not None
        assert ("1.15 m overall" if clear is None else "1.1 m") in finding.actual
    if key == "exit:class_unknown":
        assert "Ф1.1" in finding.message and "confirm" in finding.message.lower()


def test_exit_width_uses_the_maximum_known_occupancy_and_identifies_tied_spaces(tmp_path: Path) -> None:
    model = _model()
    door = _exit(model, 1300, 2100, clear=1100)
    _space_boundary(door, 10)
    _space_boundary(door, None)
    busiest = _space_boundary(door, 65)
    tied = _space_boundary(door, 65)

    (finding,) = [f for f in _run(tmp_path, model).findings if f.rule_id == OCCUPANCY_WIDTH]

    assert finding.status == "fail"
    assert finding.evidence["occupancy_number"] == 65
    assert finding.evidence["space_global_ids"] == sorted([busiest.GlobalId, tied.GlobalId])


def test_occupancy_width_requires_a_fire_exit_with_an_ifc_space(tmp_path: Path) -> None:
    model = _model()
    unbounded = _exit(model, 1000, 2100, clear=850)
    exterior = _exit(model, 1300, 2100, clear=1100)
    _space_boundary(exterior, 65, external=True)
    ordinary = _exit(model, 1300, 2100, clear=1100, fire_exit=False)
    _space_boundary(ordinary, 65)

    out = _run(tmp_path, model)

    assert out.counts.get(OCCUPANCY_WIDTH) == {"not_applicable": 3}
    assert _keys(out, OCCUPANCY_WIDTH) == {}
    assert _keys(out, "KZ-FIRE-001") == {unbounded.GlobalId: "exit:width"}


def test_exit_height_distinguishes_clear_height_and_technical_floor_exception(tmp_path: Path) -> None:
    model = _model()
    low = _exit(model, 1000, 1790, clear=900)
    maybe_technical = _exit(model, 1000, 1950, clear=900)
    unknown_clear = _exit(model, 1000, 2100, clear=900)
    good = _exit(model, 1000, 2100)
    _pset(good, "Pset_DoorCommon", ClearHeight=model.createIfcPositiveLengthMeasure(2000))
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-002") == {
        low.GlobalId: "exit:height",
        maybe_technical.GlobalId: "exit:height_unknown",
        unknown_clear.GlobalId: "exit:height_unknown",
    }
    assert out.counts["KZ-FIRE-002"] == {"fail": 1, "insufficient_data": 2, "pass": 1}
    assert _missing(out, "KZ-FIRE-002", unknown_clear.GlobalId) == [
        "Pset_DoorCommon.ClearHeight",
        "exit floor type",
    ]


def test_stair_tread_and_riser_limits(tmp_path):
    model = _model()
    steep = _element(model, "IfcStairFlight")
    steep.RiserHeight, steep.TreadLength = 230, 250  # tread must be MORE than 0.25 m
    fine = _element(model, "IfcStairFlight")
    fine.RiserHeight, fine.TreadLength = 220, 280  # riser exactly 0.22 m passes ("не более")
    from_pset = _element(model, "IfcStairFlight")
    from_pset.RiserHeight, from_pset.TreadLength = 210, 280
    _pset(
        from_pset,
        "Pset_StairFlightCommon",
        RiserHeight=model.createIfcPositiveLengthMeasure(240),
        TreadLength=model.createIfcPositiveLengthMeasure(240),
    )
    blank = _element(model, "IfcStairFlight")
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-003") == {
        steep.GlobalId: "stair:tread",
        from_pset.GlobalId: "stair:tread",
        blank.GlobalId: "stair:tread_unknown",
    }
    assert _keys(out, "KZ-FIRE-004") == {
        steep.GlobalId: "stair:riser",
        from_pset.GlobalId: "stair:riser",
        blank.GlobalId: "stair:riser_unknown",
    }
    assert _missing(out, "KZ-FIRE-003", blank.GlobalId) == ["Pset_StairFlightCommon.TreadLength"]
    assert _missing(out, "KZ-FIRE-004", blank.GlobalId) == ["Pset_StairFlightCommon.RiserHeight"]
    assert fine.GlobalId not in _keys(out, "KZ-FIRE-003") | _keys(out, "KZ-FIRE-004")


def test_rule_ids_are_the_advisory_set():
    assert {f"KZ-FIRE-{i:03d}" for i in range(1, 17)} == FIRE_RULE_IDS
    assert FIRE_RULE_IDS <= ADVISORY_RULE_IDS


def test_overall_size_falls_back_to_door_base_quantities(tmp_path):
    # Qto_DoorBaseQuantities names the overall size Width/Height, not OverallWidth/OverallHeight.
    model = _model()
    door = _exit(model, 0, 0)
    door.OverallWidth = door.OverallHeight = None
    qto = ifcopenshell.api.run("pset.add_qto", model, product=door, name="Qto_DoorBaseQuantities")
    qto.Quantities = [
        model.createIfcQuantityLength("Width", None, None, 800),
        model.createIfcQuantityLength("Height", None, None, 1700),
    ]
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-001") == {door.GlobalId: "exit:width"}
    assert _keys(out, "KZ-FIRE-002") == {door.GlobalId: "exit:height"}


def _flight(model: ifcopenshell.file, x: float, y: float, treads: int, tread: float):
    """A straight flight with an extruded x × y (mm) plan footprint and attribute tread data."""
    context = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body = ifcopenshell.api.run(
        "context.add_context",
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=context,
    )
    flight = _element(model, "IfcStairFlight")
    flight.NumberOfTreads, flight.TreadLength = treads, tread
    profile = model.createIfcRectangleProfileDef("AREA", None, None, x, y)
    rep = ifcopenshell.api.run(
        "geometry.add_profile_representation", model, context=body, profile=profile, depth=1.0
    )
    ifcopenshell.api.run("geometry.assign_representation", model, product=flight, representation=rep)
    ifcopenshell.api.run("geometry.edit_object_placement", model, product=flight)
    return flight


def test_stair_width_from_footprint_tells_run_from_width(tmp_path):
    model = _model()
    narrow = _flight(model, 3000, 800, 10, 300)  # run 3.0 m, width 0.8 m
    short_wide = _flight(model, 900, 1200, 3, 300)  # run 0.9 m is the SHORT side; width 1.2 m passes
    exact = _flight(model, 900, 2800, 10, 280)  # width exactly 0.9 m passes ("не менее")
    no_treads = _element(model, "IfcStairFlight")
    curved = _flight(model, 3000, 600, 10, 300)
    curved.PredefinedType = "CURVED"
    keys = _keys(_run(tmp_path, model), "KZ-FIRE-005")
    assert keys == {
        narrow.GlobalId: "stair:width",
        no_treads.GlobalId: "stair:width_unknown",
        curved.GlobalId: "stair:width_unknown",
    }
    assert short_wide.GlobalId not in keys and exact.GlobalId not in keys


def _storey(
    model: ifcopenshell.file, name: str, elevation: float | None, occupancies: tuple[int | None, ...]
) -> ifcopenshell.entity_instance:
    storey = _element(model, "IfcBuildingStorey")
    storey.Name, storey.Elevation = name, elevation
    parent = storey
    for occupancy in occupancies:
        space = _element(model, "IfcSpace")
        model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, parent, [space])
        if occupancy is not None:
            _pset(
                space,
                "Pset_SpaceOccupancyRequirements",
                OccupancyNumber=model.createIfcCountMeasure(occupancy),
            )
        parent = space
    return storey


@pytest.mark.parametrize(
    ("occupancies", "width_mm", "status", "key", "persons"),
    [
        ((70, 70, 70), 900, "fail", "stair:width", 210),
        ((70, 70, 70), 1400, "pass", None, 210),
        ((70, 70, 70), 1350, "pass", None, 210),
        ((110, None, 100), 900, "fail", "stair:width", 210),
        ((70, 70, 70), None, "insufficient_data", "stair:width_unknown", 210),
        ((50, 50, 50), 900, "not_applicable", None, 150),
        ((100, 100), 900, "not_applicable", None, 200),
        ((None,), 900, "insufficient_data", "stair:occupancy_unknown", None),
        ((100, None), 900, "insufficient_data", "stair:occupancy_partial", 100),
    ],
)
def test_stair_width_by_storey_occupancy(
    tmp_path: Path,
    *,
    occupancies: tuple[int | None, ...],
    width_mm: float | None,
    status: str,
    key: str | None,
    persons: int | None,
) -> None:
    model = _model()
    _storey(model, "Level 2", 3500, occupancies)
    _storey(model, "Ground", 0, (None,))
    flight = _flight(model, 3000, width_mm, 10, 300) if width_mm else _element(model, "IfcStairFlight")

    out = _run(tmp_path, model)

    assert out.counts.get(FLIGHT_OCCUPANCY_WIDTH) == {status: 1}
    findings = [f for f in out.findings if f.rule_id == FLIGHT_OCCUPANCY_WIDTH]
    if key is None:
        assert findings == []
        return
    (finding,) = findings
    assert (finding.global_id, finding.status, finding.issue_key) == (flight.GlobalId, status, key)
    assert finding.evidence["clause"] == "5.3.9"
    assert finding.evidence["storey_name"] == "Level 2"
    assert finding.evidence["storey_occupancy"] == persons
    if width_mm is None:
        assert "width_m" not in finding.evidence
    else:
        assert finding.evidence["width_m"] == pytest.approx(width_mm / 1000)
    assert all(
        term in finding.message
        for term in ("Ф1.1", "Ф4.1", FLIGHT_CLASS_WIDTH, "Pset_BuildingCommon.OccupancyType")
    )
    if status == "fail":
        assert all(term in finding.message for term in ("Level 2", f"{persons} persons", "serves evacuation"))
        assert out.counts["KZ-FIRE-005"] == {"pass": 1}


@pytest.mark.parametrize("elevation", [0, 1000, -3000])
def test_stair_occupancy_excludes_first_floor_and_basements(tmp_path: Path, elevation: float) -> None:
    model = _model()
    _storey(model, "Excluded floor", elevation, (300 if elevation < 0 else 500,))
    _flight(model, 3000, 900, 10, 300)

    assert _run(tmp_path, model).counts.get(FLIGHT_OCCUPANCY_WIDTH) == {"not_applicable": 1}


def test_stair_occupancy_requires_storey_elevation(tmp_path: Path) -> None:
    model = _model()
    _storey(model, "Ground", 0, (0,))
    _storey(model, "Unknown elevation", None, (210,))
    flight = _flight(model, 3000, 900, 10, 300)

    out = _run(tmp_path, model)

    assert out.counts.get(FLIGHT_OCCUPANCY_WIDTH) == {"insufficient_data": 1}
    assert _keys(out, FLIGHT_OCCUPANCY_WIDTH) == {flight.GlobalId: "stair:occupancy_unknown"}


def test_stair_occupancy_is_counted_per_storey_once_per_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = _model()
    _storey(model, "Basement", -3000, (300,))
    _storey(model, "Ground", 0, (500,))
    _storey(model, "Level 2", 3500, (150,))
    _storey(model, "Level 3", 7000, (150,))
    _flight(model, 3000, 900, 10, 300)
    _flight(model, 3000, 1400, 10, 300)
    read_occupancies = stairs._storey_occupancy
    calls = 0

    def count_reads(model: ifcopenshell.file) -> stairs._StoreyOccupancy | None:
        nonlocal calls
        calls += 1
        return read_occupancies(model)

    monkeypatch.setattr(stairs, "_storey_occupancy", count_reads)

    assert _run(tmp_path, model).counts.get(FLIGHT_OCCUPANCY_WIDTH) == {"not_applicable": 2}
    assert calls == 1


def _building_storey(
    model: ifcopenshell.file, occupancy_type: str | None, elevations: tuple[float | None, ...]
) -> ifcopenshell.entity_instance:
    building = _element(model, "IfcBuilding")
    if occupancy_type is not None:
        _pset(building, "Pset_BuildingCommon", OccupancyType=occupancy_type)
    storeys = [_storey(model, f"Level {i + 1}", elevation, ()) for i, elevation in enumerate(elevations)]
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, building, storeys)
    return storeys[0]


@pytest.mark.parametrize(
    ("occupancy_type", "storeys", "width_mm", "status", "key", "functional_class", "minimum"),
    [
        ("Ф4.1 школа", 5, 1500, "fail", "stair:class_width", "Ф4.1", "1.80 m"),
        ("Ф4.1", 5, 1850, "pass", None, None, None),
        ("Ф4.1", 3, 1500, "not_applicable", None, None, None),
        ("school (f 4.1)", 4, 1500, "fail", "stair:class_width", "Ф4.1", "1.80 m"),
        ("F4.1", 4, 1800, "pass", None, None, None),
        ("Ф1.1", 1, 1200, "fail", "stair:class_width", "Ф1.1", "1.35 m"),
        ("Ф1.1", 1, 1400, "pass", None, None, None),
        (None, 5, 1200, "not_applicable", None, None, None),
        ("Ф1.3", 5, 1200, "not_applicable", None, None, None),
        ("Ф4.1", 5, None, "insufficient_data", "stair:width_unknown", "Ф4.1", "1.80 m"),
        ("Ф1.1 и Ф4.1", 6, 1500, "fail", "stair:class_width", "Ф4.1", "1.80 m"),
        ("Ф1.1 и Ф4.1", 3, 1200, "fail", "stair:class_width", "Ф1.1", "1.35 m"),
    ],
)
def test_stair_width_by_functional_class(
    tmp_path: Path,
    *,
    occupancy_type: str | None,
    storeys: int,
    width_mm: float | None,
    status: str,
    key: str | None,
    functional_class: str | None,
    minimum: str | None,
) -> None:
    model = _model()
    elevations = tuple(i * 3500.0 for i in range(-1, storeys))
    storey = _building_storey(model, occupancy_type, elevations)
    stair = _element(model, "IfcStair")
    flight = _flight(model, 3000, width_mm, 10, 300) if width_mm else _element(model, "IfcStairFlight")
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, stair, [flight])
    model.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [stair], storey)

    out = _run(tmp_path, model)

    assert out.counts.get(FLIGHT_CLASS_WIDTH) == {status: 1}
    findings = [f for f in out.findings if f.rule_id == FLIGHT_CLASS_WIDTH]
    if key is None:
        assert findings == []
        return
    (finding,) = findings
    assert (finding.global_id, finding.status, finding.issue_key) == (flight.GlobalId, status, key)
    assert finding.evidence["functional_class"] == functional_class
    assert finding.evidence["clause"] == "5.3.9"
    assert functional_class in finding.message and minimum in finding.message
    if functional_class == "Ф4.1":
        assert finding.evidence["storeys"] == storeys
        assert f"{storeys} above-ground storeys" in finding.message
    if width_mm is None:
        assert "Provide NumberOfTreads and TreadLength" in finding.message
    else:
        assert finding.actual == f"{width_mm / 1000:g} m"
        assert finding.evidence["width_m"] == pytest.approx(width_mm / 1000)
    if occupancy_type == "Ф1.1 и Ф4.1":
        assert "strictest applicable" in finding.message
    if storeys >= 6:
        assert "conservative" in finding.message


def test_stair_class_width_requires_elevations_in_its_building(tmp_path: Path) -> None:
    model = _model()
    school = _building_storey(model, "F4.1", (0, 3500, 7000, 10500))
    other_building = _building_storey(model, "F4.1", (0, 3500, 7000, 10500, None))
    wide = _flight(model, 3000, 1850, 10, 300)
    unknown = _flight(model, 3000, 1850, 10, 300)
    for storey, flight in ((school, wide), (other_building, unknown)):
        model.createIfcRelContainedInSpatialStructure(
            ifcopenshell.guid.new(), None, None, None, [flight], storey
        )

    out = _run(tmp_path, model)

    assert out.counts.get(FLIGHT_CLASS_WIDTH) == {"pass": 1, "insufficient_data": 1}
    assert _keys(out, FLIGHT_CLASS_WIDTH) == {unknown.GlobalId: "stair:storeys_unknown"}


def test_stair_headroom_limit(tmp_path):
    model = _model()
    low = _element(model, "IfcStairFlight")
    _pset(low, "Pset_StairFlightCommon", Headroom=model.createIfcPositiveLengthMeasure(2100))
    ok = _element(model, "IfcStairFlight")
    _pset(ok, "Pset_StairFlightCommon", Headroom=model.createIfcPositiveLengthMeasure(2200))
    blank = _element(model, "IfcStairFlight")
    assert _keys(_run(tmp_path, model), "KZ-FIRE-006") == {
        low.GlobalId: "stair:headroom",
        blank.GlobalId: "stair:headroom_unknown",
    }


def test_clear_width_property_with_its_own_unit(tmp_path):
    model = _model()  # project unit: millimetre
    door = _exit(model, 1000, 2100)
    prop = next(
        p
        for rel in door.IsDefinedBy
        for p in rel.RelatingPropertyDefinition.HasProperties
        if p.Name == "FireExit"
    )
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    clear = model.createIfcPropertySingleValue(
        "ClearWidth", None, model.createIfcPositiveLengthMeasure(1.2), metre
    )
    prop_set = next(
        rel.RelatingPropertyDefinition
        for rel in door.IsDefinedBy
        if prop in rel.RelatingPropertyDefinition.HasProperties
    )
    prop_set.HasProperties = (*prop_set.HasProperties, clear)
    assert _keys(_run(tmp_path, model), "KZ-FIRE-001") == {}  # 1.2 m passes; read as 1.2 mm it would fail


def _spacing_room(model: ifcopenshell.file, *, footprint: bool = True) -> ifcopenshell.entity_instance:
    space = _element(model, "IfcSpace")
    if footprint:
        context = ifcopenshell.api.run("context.add_context", model, context_type="Model")
        profile = model.createIfcRectangleProfileDef("AREA", None, None, 10_000.0, 6_000.0)
        rep = ifcopenshell.api.run(
            "geometry.add_profile_representation", model, context=context, profile=profile, depth=3.0
        )
        ifcopenshell.api.run("geometry.assign_representation", model, product=space, representation=rep)
        ifcopenshell.api.run("geometry.edit_object_placement", model, product=space)
    return space


def _spacing_exit(
    space: ifcopenshell.entity_instance, x: float | None, *, fire_exit: bool = True
) -> ifcopenshell.entity_instance:
    model = space.file
    door = _exit(model, 1000, 2100, clear=950, fire_exit=fire_exit)
    if x is not None:
        point = model.createIfcCartesianPoint((x, 0.0, 0.0))
        door.ObjectPlacement = model.createIfcLocalPlacement(None, model.createIfcAxis2Placement3D(point))
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, space, door, None, "PHYSICAL", "INTERNAL"
    )
    return door


@pytest.mark.parametrize(
    ("positions", "status", "required"),
    [
        ((0.0, 9000.0), "pass", None),
        ((0.0, 4000.0), "fail", "8.49"),
        ((0.0, 4300.0, 2000.0), "pass", None),
        ((0.0, 4000.0, 2000.0), "fail", "4.24"),
        ((0.0, 8476.0), "pass", None),
        ((0.0, 8474.0), "fail", "8.49"),
        ((0.0,), "not_applicable", None),
    ],
)
def test_room_exit_spacing(
    tmp_path: Path, positions: tuple[float, ...], status: str, required: str | None
) -> None:
    model = _model()  # Millimetres, with metre output for the room perimeter and exit separation.
    space = _spacing_room(model)
    for x in positions:
        _spacing_exit(space, x)
    _spacing_exit(space, 10_000.0, fire_exit=False)

    out = _run(tmp_path, model)

    assert out.counts.get(EXIT_SPACING) == {status: 1}
    if status == "fail":
        (finding,) = [f for f in out.findings if f.rule_id == EXIT_SPACING]
        assert (finding.global_id, finding.ifc_class, finding.issue_key) == (
            space.GlobalId,
            "IfcSpace",
            "exit:spacing",
        )
        assert all(
            value in finding.message
            for value in (
                f"L={max(positions) / 1000:.2f} m",
                f"{required} m",
                "P=32.00 m",
                f"n={len(positions)}",
            )
        )
    else:
        assert not _keys(out, EXIT_SPACING)


@pytest.mark.parametrize("footprint", [False, True])
def test_room_exit_spacing_requires_perimeter_and_all_exit_placements(
    tmp_path: Path, footprint: bool
) -> None:
    model = _model()
    space = _spacing_room(model, footprint=footprint)
    _spacing_exit(space, 0.0)
    _spacing_exit(space, 9000.0)
    if footprint:
        _spacing_exit(space, None)

    out = _run(tmp_path, model)

    assert out.counts.get(EXIT_SPACING) == {"insufficient_data": 1}
    key = "exit:position_unknown" if footprint else "exit:perimeter_unknown"
    assert _keys(out, EXIT_SPACING) == {space.GlobalId: key}


@pytest.mark.parametrize(
    ("field", "label"), [("Name", "КОРИДОР 1"), ("LongName", "ДӘЛІЗ"), ("ObjectType", "Corridor")]
)
def test_exit_spacing_uses_corridor_formula_for_label(tmp_path: Path, field: str, label: str) -> None:
    model = _model()
    space = _spacing_room(model)
    setattr(space, field, label)
    _spacing_exit(space, 0.0)
    _spacing_exit(space, 4000.0)

    out = _run(tmp_path, model)

    assert out.counts.get(EXIT_SPACING) == {"pass": 1}  # 4 m clears the 3.30 m corridor minimum.
    assert not _keys(out, EXIT_SPACING)


def test_room_exit_spacing_uses_world_xy_and_counts_each_exit_once(tmp_path: Path) -> None:
    model = _model()
    space = _spacing_room(model)
    first = _spacing_exit(space, 0.0)
    second = _spacing_exit(space, 9000.0)
    offset = model.createIfcCartesianPoint((-5000.0, 0.0, 9000.0))
    second.ObjectPlacement.PlacementRelTo = model.createIfcLocalPlacement(
        None, model.createIfcAxis2Placement3D(offset)
    )
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, space, first, None, "PHYSICAL", "INTERNAL"
    )

    out = _run(tmp_path, model)

    (finding,) = [f for f in out.findings if f.rule_id == EXIT_SPACING]
    assert finding.status == "fail"
    assert finding.actual == "4.00 m"
    assert "n=2" in finding.message


def test_room_exit_spacing_excludes_inner_footprint_rings(tmp_path: Path) -> None:
    model = _model()
    space = _spacing_room(model)
    solid = space.Representation.Representations[0].Items[0]

    def ring(x: float, y: float) -> ifcopenshell.entity_instance:
        xy = ((-x, -y), (x, -y), (x, y), (-x, y), (-x, -y))
        return model.createIfcPolyline([model.createIfcCartesianPoint(point) for point in xy])

    solid.SweptArea = model.createIfcArbitraryProfileDefWithVoids(
        "AREA", None, ring(5000, 3000), [ring(1000, 1000)]
    )
    _spacing_exit(space, 0.0)
    _spacing_exit(space, 9000.0)

    assert _run(tmp_path, model).counts.get(EXIT_SPACING) == {"pass": 1}


@pytest.mark.parametrize("closed", [True, False])
def test_room_exit_spacing_with_a_footprint_curve(tmp_path: Path, closed: bool) -> None:
    model = _model()
    space = _spacing_room(model, footprint=False)
    context = ifcopenshell.api.run("context.add_context", model, context_type="Plan")
    xy = [
        (0.0, 0.0),
        (10_000.0, 0.0),
        (10_000.0, 6000.0),
        (6000.0, 6000.0),
        (6000.0, 4000.0),
        (4000.0, 4000.0),
        (4000.0, 6000.0),
        (0.0, 6000.0),
    ]
    if closed:
        xy.append(xy[0])
    curve = model.createIfcPolyline([model.createIfcCartesianPoint(point) for point in xy])
    rep = model.createIfcShapeRepresentation(
        context, "FootPrint", "GeometricCurveSet", [model.createIfcGeometricCurveSet([curve])]
    )
    ifcopenshell.api.run("geometry.assign_representation", model, product=space, representation=rep)
    _spacing_exit(space, 0.0)
    _spacing_exit(space, 8800.0)

    (finding,) = [f for f in _run(tmp_path, model).findings if f.rule_id == EXIT_SPACING]
    if closed:
        assert finding.status == "fail"
        assert "P=36.00 m" in finding.message
    else:
        assert finding.status == "insufficient_data"
        assert finding.issue_key == "exit:perimeter_unknown"


@pytest.mark.parametrize(
    ("positions", "status", "required", "key"),
    [
        ((0.0, 12_000.0), "pass", None, None),
        ((0.0, 8000.0), "fail", "9.90", "exit:corridor_spacing"),
        ((0.0, 5000.0, 2000.0), "pass", None, None),
        ((0.0, 4800.0, 2000.0), "fail", "4.95", "exit:corridor_spacing"),
        ((0.0, None), "insufficient_data", None, "exit:position_unknown"),
        ((0.0,), "not_applicable", None, None),
    ],
)
def test_corridor_exit_spacing(
    tmp_path: Path,
    positions: tuple[float | None, ...],
    status: str,
    required: str | None,
    key: str | None,
) -> None:
    model = _model()
    space = _spacing_room(model)
    space.LongName = "Дәліз"
    profile = space.Representation.Representations[0].Items[0].SweptArea
    profile.XDim, profile.YDim = 30_000.0, 2000.0
    for x in positions:
        _spacing_exit(space, x)
    _spacing_exit(space, 14_000.0, fire_exit=False)

    out = _run(tmp_path, model)

    assert out.counts.get(EXIT_SPACING) == {status: 1}
    assert _keys(out, EXIT_SPACING) == ({space.GlobalId: key} if key else {})
    if required is not None:
        (finding,) = [f for f in out.findings if f.rule_id == EXIT_SPACING]
        assert finding.expected == f"Exit separation ≥ {required} m"
        assert all(value in finding.message for value in ("D=30.00 m", f"n={len(positions)}", "formula (2)"))


def test_corridor_exit_spacing_requires_footprint(tmp_path: Path) -> None:
    model = _model()
    space = _spacing_room(model, footprint=False)
    space.Name = "Corridor"
    _spacing_exit(space, 0.0)
    _spacing_exit(space, 12_000.0)

    out = _run(tmp_path, model)

    assert out.counts.get(EXIT_SPACING) == {"insufficient_data": 1}
    assert _keys(out, EXIT_SPACING) == {space.GlobalId: "exit:corridor_length_unknown"}


def _place_stair_part(
    part: ifcopenshell.entity_instance,
    origin: tuple[float, float, float],
    direction: tuple[float, float, float],
) -> None:
    model = part.file
    placement = model.createIfcAxis2Placement3D(
        model.createIfcCartesianPoint(origin),
        model.createIfcDirection((0.0, 0.0, 1.0)),
        model.createIfcDirection(direction),
    )
    part.ObjectPlacement = model.createIfcLocalPlacement(None, placement)


def _landing_stair(
    model: ifcopenshell.file, length_mm: float, layout: str
) -> tuple[ifcopenshell.entity_instance, ifcopenshell.entity_instance, ifcopenshell.entity_instance]:
    stair = _element(model, "IfcStair")
    lower = _flight(model, 3000, 1100, 10, 300)
    upper = _flight(model, 3000, 1100, 10, 300)
    landing = _element(model, "IfcSlab")
    landing.PredefinedType = "FLOOR" if layout == "floor_slab" else "LANDING"
    if layout != "no_landing_body":
        body = lower.Representation.Representations[0].ContextOfItems
        profile = model.createIfcRectangleProfileDef("AREA", None, None, length_mm, 2200.0)
        rep = ifcopenshell.api.run(
            "geometry.add_profile_representation", model, context=body, profile=profile, depth=0.2
        )
        ifcopenshell.api.run("geometry.assign_representation", model, product=landing, representation=rep)

    # Rotate the whole straight run 90° in plan so the slab's longer side is transverse.
    run = (0.0, 1.0, 0.0)
    _place_stair_part(lower, (0.0, 0.0, 0.0), run)
    _place_stair_part(landing, (0.0, 1500.0 + length_mm / 2, 800.0), run)
    if layout == "dog_leg":
        _place_stair_part(upper, (1100.0, 0.0, 1000.0), (0.0, -1.0, 0.0))
    else:
        _place_stair_part(upper, (0.0, 3000.0 + length_mm, 1000.0), run)
    if layout == "no_flight_body":
        upper.Representation = None

    parts = [lower, landing]
    if layout != "top":
        parts.append(upper)
    if layout == "detached":
        parts.remove(landing)
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, stair, parts)
    return landing, lower, upper


@pytest.mark.parametrize(
    ("length_mm", "layout", "status", "key"),
    [
        (800.0, "straight", "fail", "landing:length"),
        (1200.0, "straight", "pass", None),
        (995.0, "straight", "pass", None),
        (800.0, "dog_leg", "not_applicable", None),
        (800.0, "detached", "not_applicable", None),
        (800.0, "no_landing_body", "insufficient_data", "landing:geometry_unknown"),
        (800.0, "no_flight_body", "insufficient_data", "landing:geometry_unknown"),
        (800.0, "top", "not_applicable", None),
        (800.0, "floor_slab", "not_applicable", None),
    ],
)
def test_intermediate_landing_length(
    tmp_path: Path, length_mm: float, layout: str, status: str, key: str | None
) -> None:
    model = _model()
    landing, lower, upper = _landing_stair(model, length_mm, layout)

    out = _run(tmp_path, model)

    assert out.counts.get("KZ-FIRE-011") == {status: 1}
    findings = [f for f in out.findings if f.rule_id == "KZ-FIRE-011"]
    if key is None:
        assert findings == []
        return
    (finding,) = findings
    assert (finding.global_id, finding.status, finding.issue_key) == (landing.GlobalId, status, key)
    assert finding.evidence["clause"] == "5.3.16"
    if status == "fail":
        assert finding.actual == "0.800 m"
        assert all(text in finding.message for text in ("§5.3.16", lower.GlobalId, upper.GlobalId))


@pytest.mark.parametrize(
    ("occupancy_type", "label", "length_mm", "status", "key"),
    [
        ("Ф1.3", "Corridor", 28_000, "pass", None),
        ("Ф1.3", "Corridor", 34_000, "fail", "corridor:section_length"),
        ("Ф4.1", "Corridor", 34_000, "not_applicable", None),
        (None, "Corridor", 34_000, "insufficient_data", "corridor:class_unknown"),
        (None, "Corridor", 20_000, "not_applicable", None),
        (None, "Corridor", 30_005, "insufficient_data", "corridor:class_unknown"),
        ("Ф1.3", "Дәліз", 34_000, "fail", "corridor:section_length"),
        ("Ф1.3", "Room", 34_000, "not_applicable", None),
        ("Ф4.1 / Ф1.4", "Коридор", 34_000, "fail", "corridor:section_length"),
        ("Ф1.4", "Corridor", 30_005, "pass", None),
        ("Ф1.4", "Corridor", 30_020, "fail", "corridor:section_length"),
        ("Ф1.3", "Corridor", None, "insufficient_data", "corridor:length_unknown"),
        (None, "Corridor", None, "insufficient_data", "corridor:class_unknown"),
    ],
)
def test_residential_corridor_section(
    tmp_path: Path,
    *,
    occupancy_type: str | None,
    label: str,
    length_mm: float | None,
    status: str,
    key: str | None,
) -> None:
    model = _model()
    storey = _building_storey(model, occupancy_type, (0.0,))
    space = _spacing_room(model, footprint=length_mm is not None)
    space.LongName = label
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, storey, [space])
    length_m = None
    if length_mm is not None:
        profile = space.Representation.Representations[0].Items[0].SweptArea
        profile.XDim, profile.YDim = float(length_mm), 2000.0
        length_m = length_mm / 1000

    out = _run(tmp_path, model)

    assert out.counts.get(CORRIDOR_SECTION) == {status: 1}
    assert _keys(out, CORRIDOR_SECTION) == ({space.GlobalId: key} if key else {})
    if status == "pass":
        result = exits._residential_corridor_section(
            space, read_buildings=lambda: common._building_fire_data(model)
        )
        assert result.evidence["length_m"] == pytest.approx(length_m)
    elif key is not None:
        (finding,) = [f for f in out.findings if f.rule_id == CORRIDOR_SECTION]
        assert finding.evidence["clause"] == "Д.5"
        if key == "corridor:class_unknown":
            assert "Pset_BuildingCommon.OccupancyType" in finding.message
        elif status == "fail":
            assert length_m is not None
            assert finding.actual == f"{length_m:g} m"
            assert "fire barriers must be ≤ 30 m" in finding.message
            assert "fire doors or partitions" in finding.message


def _size_corridor(
    model: ifcopenshell.file, width_mm: float, height_mm: float
) -> ifcopenshell.entity_instance:
    space = _spacing_room(model)
    space.Name = "Corridor"
    solid = space.Representation.Representations[0].Items[0]
    solid.SweptArea.XDim, solid.SweptArea.YDim = 20_000.0, width_mm
    solid.Depth = height_mm
    return space


@pytest.mark.parametrize(
    ("width_mm", "height_mm", "label", "status", "key"),
    [
        (1500.0, 2700.0, "Corridor", "pass", None),
        (900.0, 2700.0, "Corridor", "fail", "corridor:width"),
        (1500.0, 1900.0, "Corridor", "fail", "corridor:height"),
        (900.0, 1700.0, "Corridor", "fail", "corridor:height"),
        (995.0, 1995.0, "Corridor", "insufficient_data", "corridor:occupancy_unknown"),
        (900.0, 1900.0, "Office", "not_applicable", None),
    ],
)
def test_corridor_clear_size(
    tmp_path: Path, *, width_mm: float, height_mm: float, label: str, status: str, key: str | None
) -> None:
    model = _model()
    space = _size_corridor(model, width_mm, height_mm)
    space.Name = label

    out = _run(tmp_path, model)

    assert out.counts.get("KZ-FIRE-015") == {status: 1}
    assert _keys(out, "KZ-FIRE-015") == ({space.GlobalId: key} if key else {})
    if status == "fail":
        (finding,) = [f for f in out.findings if f.rule_id == "KZ-FIRE-015"]
        assert finding.evidence["width_m"] == pytest.approx(width_mm / 1000)
        assert finding.evidence["height_m"] == pytest.approx(height_mm / 1000)
        assert finding.evidence["required_width_m"] == 1.0
        assert finding.evidence["required_height_m"] == 2.0


@pytest.mark.parametrize(
    ("building_class", "occupancies", "status", "key", "minimum"),
    [
        ("Ф4.3", (60,), "fail", "corridor:width", 1.2),
        ("Ф4.3", (30,), "pass", None, 1.0),
        ("Ф4.3", (50,), "pass", None, 1.0),
        ("Ф4.3", (30, 30), "fail", "corridor:width", 1.2),
        ("Ф4.3 / Ф1.3", (20,), "fail", "corridor:width", 1.2),
        ("Ф1.3", (15,), "pass", None, 1.0),
        ("Ф4.3", (30, None), "insufficient_data", "corridor:occupancy_unknown", 1.0),
    ],
)
def test_corridor_width_by_served_occupancy(
    tmp_path: Path,
    *,
    building_class: str,
    occupancies: tuple[int | None, ...],
    status: str,
    key: str | None,
    minimum: float,
) -> None:
    model = _model()
    storey = _building_storey(model, building_class, (0.0,))
    corridor = _size_corridor(model, 1100.0, 2700.0)
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, storey, [corridor])
    door = _spacing_exit(corridor, 0.0, fire_exit=False)
    rooms = [_space_boundary(door, count) for count in occupancies]
    second_door = _spacing_exit(corridor, 2000.0, fire_exit=False)
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, rooms[0], second_door, None, "PHYSICAL", "INTERNAL"
    )
    other_corridor = _space_boundary(door, 100)
    other_corridor.ObjectType = "Corridor"

    out = _run(tmp_path, model)

    expected_counts = {"not_applicable": len(rooms), "insufficient_data": 1}
    expected_counts[status] = expected_counts.get(status, 0) + 1
    assert out.counts.get("KZ-FIRE-015") == expected_counts
    findings = [f for f in out.findings if f.rule_id == "KZ-FIRE-015" and f.global_id == corridor.GlobalId]
    if key is None:
        assert findings == []
        return
    (finding,) = findings
    assert finding.issue_key == key
    assert finding.evidence["required_width_m"] == minimum
    if key == "corridor:occupancy_unknown":
        assert "1.2 m case was not evaluated" in finding.message


@pytest.mark.parametrize("quantity", ["FinishCeilingHeight", "Height"])
def test_corridor_height_prefers_space_quantities(tmp_path: Path, quantity: str) -> None:
    model = _model()
    corridor = _size_corridor(model, 1500.0, 2700.0)
    qto = ifcopenshell.api.run("pset.add_qto", model, product=corridor, name="Qto_SpaceBaseQuantities")
    low = model.createIfcQuantityLength(quantity, None, None, 1900.0)
    quantities = [low]
    if quantity == "FinishCeilingHeight":
        quantities.append(model.createIfcQuantityLength("Height", None, None, 2500.0))
    qto.Quantities = quantities

    (finding,) = [f for f in _run(tmp_path, model).findings if f.rule_id == "KZ-FIRE-015"]
    assert finding.issue_key == "corridor:height"
    assert finding.evidence["height_m"] == pytest.approx(1.9)
    assert finding.evidence["height_source"] == f"Qto_SpaceBaseQuantities.{quantity}"


@pytest.mark.parametrize(
    ("xy", "expected"),
    [
        ((), "corridor:geometry_unknown"),
        (((0, 0), (20_000, 0), (20_000, 1500), (0, 1500)), "corridor:height_unknown"),
        (
            ((0, 0), (20_000, 0), (20_000, 1200), (1200, 1200), (1200, 20_000), (0, 20_000)),
            "corridor:height_unknown",
        ),
        (
            (
                (0, 0),
                (20_000, 0),
                (20_000, 1200),
                (1500, 1200),
                (1500, 20_000),
                (300, 20_000),
                (300, 1200),
                (0, 1200),
            ),
            "corridor:height_unknown",
        ),
    ],
)
def test_corridor_size_with_plan_only(tmp_path: Path, xy: tuple[tuple[int, int], ...], expected: str) -> None:
    model = _model()
    corridor = _spacing_room(model, footprint=False)
    corridor.Name = "Corridor"
    if xy:
        context = ifcopenshell.api.run("context.add_context", model, context_type="Plan")
        points = [model.createIfcCartesianPoint((float(x), float(y))) for x, y in (*xy, xy[0])]
        curve = model.createIfcPolyline(points)
        rep = model.createIfcShapeRepresentation(
            context, "FootPrint", "GeometricCurveSet", [model.createIfcGeometricCurveSet([curve])]
        )
        ifcopenshell.api.run("geometry.assign_representation", model, product=corridor, representation=rep)

    (finding,) = [f for f in _run(tmp_path, model).findings if f.rule_id == "KZ-FIRE-015"]
    assert (finding.status, finding.issue_key) == ("insufficient_data", expected)
    if len(xy) > 4:
        assert 1.195 <= finding.evidence["width_m"] <= 1.205


def _railing_stair(model: ifcopenshell.file, rise: float | None, link: str) -> ifcopenshell.entity_instance:
    stair = _element(model, "IfcStair")
    flight = _flight(model, 1100, 3000, 10, 300)
    body = flight.Representation
    parts = [flight]
    if rise is None:
        flight.Representation = None
    elif link == "body":
        body.Representations[0].Items[0].Depth = rise * 1000
        stair.Representation, stair.ObjectPlacement = body, flight.ObjectPlacement
        flight.Representation = None
    else:
        body.Representations[0].Items[0].Depth = rise * 500
        upper = _element(model, "IfcStairFlight")
        upper.Representation = body
        _place_stair_part(flight, (0.0, 0.0, 5000.0), (1.0, 0.0, 0.0))
        _place_stair_part(upper, (0.0, 3000.0, 5000.0 + rise * 500), (1.0, 0.0, 0.0))
        parts.append(upper)

    if link in {"aggregate", "handrail", "property", "alternate_property", "connection", "assignment"}:
        railing = _element(model, "IfcRailing")
        railing.PredefinedType = "HANDRAIL" if link == "handrail" else "GUARDRAIL"
        if link == "connection":
            model.createIfcRelConnectsElements(
                ifcopenshell.guid.new(), None, None, None, None, railing, flight
            )
        elif link == "assignment":
            model.createIfcRelAssignsToProduct(
                ifcopenshell.guid.new(), None, None, None, [railing], None, stair
            )
        else:
            parts.append(railing)
            if link in {"property", "alternate_property"}:
                prop = "HasHandrail" if link == "property" else "Handrail"
                _pset(railing, "Pset_RailingCommon", **{prop: True})
    if link in {"nearby", "far", "other_storey"}:
        railing = _element(model, "IfcRailing")
        railing.Representation = body
        _place_stair_part(railing, (3100.0 if link == "far" else 1200.0, 0.0, 5000.0), (1.0, 0.0, 0.0))
        storey = _element(model, "IfcBuildingStorey")
        if link == "other_storey":
            other = _element(model, "IfcBuildingStorey")
            model.createIfcRelContainedInSpatialStructure(
                ifcopenshell.guid.new(), None, None, None, [stair], other
            )
        model.createIfcRelContainedInSpatialStructure(
            ifcopenshell.guid.new(),
            None,
            None,
            None,
            [railing] if link == "other_storey" else [stair, railing],
            storey,
        )
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, stair, parts)
    return stair


@pytest.mark.parametrize(
    ("rise", "link", "status", "key"),
    [
        (3.0, "aggregate", "pass", None),
        (3.0, "handrail", "pass", None),
        (3.0, "property", "pass", None),
        (3.0, "alternate_property", "pass", None),
        (3.0, "connection", "pass", None),
        (3.0, "assignment", "pass", None),
        (3.0, "none", "fail", "stair:guard"),
        (3.0, "body", "fail", "stair:guard"),
        (0.3, "none", "not_applicable", None),
        (0.455, "none", "not_applicable", None),
        (0.456, "none", "fail", "stair:guard"),
        (3.0, "nearby", "pass", None),
        (3.0, "far", "fail", "stair:guard"),
        (3.0, "other_storey", "fail", "stair:guard"),
        (None, "none", "insufficient_data", "stair:rise_unknown"),
    ],
)
def test_stair_guard(tmp_path: Path, rise: float | None, link: str, status: str, key: str | None) -> None:
    model = _model()
    stair = _railing_stair(model, rise, link)
    out = _run(tmp_path, model)

    rule_id = "KZ-FIRE-016"
    assert out.counts.get(rule_id) == {status: 1}
    assert _keys(out, rule_id) == ({stair.GlobalId: key} if key else {})
    (rule,) = [rule for rule in FIRE_RULES if rule.meta.id == rule_id]
    assert rule.meta.source.clause == "5.3.7"
    if key == "stair:guard":
        (finding,) = [finding for finding in out.findings if finding.rule_id == rule_id]
        assert finding.actual == "no IfcRailing"
        assert all(text in finding.message for text in ("§5.3.7", "5.3.8", "linked model"))
    if status == "pass":
        result = rule.fn(stair)
        assert result.evidence["rise_m"] == pytest.approx(rise)
        if link in {"handrail", "property", "alternate_property"}:
            assert result.evidence["handrail"] == "indicated"
        else:
            assert result.evidence["handrail"] == "not stated"
            assert "not stated" in result.message


def _apartment_door(
    storey: ifcopenshell.entity_instance, *, corridor: bool = True, x_mm: float | None = 0.0
) -> ifcopenshell.entity_instance:
    model = storey.file
    outer_space = _element(model, "IfcSpace")
    outer_space.Name = "Corridor" if corridor else "Room"
    apartment = _element(model, "IfcSpace")
    door = _spacing_exit(apartment, x_mm, fire_exit=False)
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, outer_space, door, None, "PHYSICAL", "INTERNAL"
    )
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, storey, [outer_space, apartment])
    model.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [door], storey)
    return door


@pytest.mark.parametrize(
    ("occupancy_type", "stair_distance", "stair_base", "external", "status", "key", "distance"),
    [
        ("Ф1.3", 45, 0, False, "fail", "travel:distance", 45),
        ("Ф1.3", 18, 0, False, "not_evaluated", "travel:path_not_measured", 18),
        ("Ф1.3", 45, 0, True, "not_evaluated", "travel:path_not_measured", 12),
        ("Ф1.2", 18, -1.5, False, "not_evaluated", "travel:path_not_measured", 18),
        ("Ф1.3", 18, -0.5, False, "not_evaluated", "travel:path_not_measured", 18),
        ("Ф1.3", 40.01, 0, False, "not_evaluated", "travel:path_not_measured", 40.01),
        ("Ф1.3", 40.011, 0, False, "fail", "travel:distance", 40.011),
    ],
)
def test_apartment_travel_measures_to_the_nearest_target(
    tmp_path: Path,
    *,
    occupancy_type: str,
    stair_distance: float,
    stair_base: float,
    external: bool,
    status: str,
    key: str,
    distance: float,
) -> None:
    model = _model()
    storey = _building_storey(model, occupancy_type, (0.0,))
    door_x = 5000.0
    door = _apartment_door(storey, x_mm=door_x)
    stair = _element(model, "IfcStair")
    flight = _flight(model, 3000, 1100, 10, 300)
    _place_stair_part(
        flight, (door_x + stair_distance * 1000 + 1500, 0.0, stair_base * 1000), (1.0, 0.0, 0.0)
    )
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, stair, [flight])
    targets = [stair]
    if external:
        exterior = _element(model, "IfcDoor")
        _place_stair_part(exterior, (door_x + 12_000.0, 0.0, 0.0), (1.0, 0.0, 0.0))
        _pset(exterior, "Pset_DoorCommon", IsExternal=True)
        targets.append(exterior)
    model.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, targets, storey)

    out = _run(tmp_path, model)

    assert out.counts[APARTMENT_TRAVEL] == ({status: 1, "not_applicable": 1} if external else {status: 1})
    assert _keys(out, APARTMENT_TRAVEL) == {door.GlobalId: key}
    (finding,) = [f for f in out.findings if f.rule_id == APARTMENT_TRAVEL]
    assert finding.evidence["clause"] == "Д.6"
    assert finding.evidence["distance_m"] == pytest.approx(distance)
    assert finding.actual == f"{distance:g} m"
    if status == "not_evaluated":
        for part in (
            finding.actual,
            "walking path",
            "fire resistance",
            "construction class",
            "dead-end",
            "10–40 m",
        ):
            assert part in finding.message


@pytest.mark.parametrize(("occupancy_type", "corridor"), [("Ф4.1", True), (None, True), ("Ф1.3", False)])
def test_apartment_travel_requires_a_residential_door_serving_a_corridor(
    tmp_path: Path, occupancy_type: str | None, corridor: bool
) -> None:
    model = _model()
    storey = _building_storey(model, occupancy_type, (0.0,))
    _apartment_door(storey, corridor=corridor)

    out = _run(tmp_path, model)

    assert out.counts[APARTMENT_TRAVEL] == {"not_applicable": 1}
    assert _keys(out, APARTMENT_TRAVEL) == {}


@pytest.mark.parametrize(
    ("placed", "target", "key"),
    [
        (False, "none", "travel:position_unknown"),
        (True, "none", "travel:target_unknown"),
        (True, "other_storey", "travel:target_unknown"),
        (True, "mid_flight", "travel:target_unknown"),
    ],
)
def test_apartment_travel_requires_position_and_a_target_on_the_same_level(
    tmp_path: Path, placed: bool, target: str, key: str
) -> None:
    model = _model()
    storey = _building_storey(model, "Ф1.3", (0.0, 3000.0))
    door = _apartment_door(storey, x_mm=0.0 if placed else None)
    if target != "none":
        flight = _flight(model, 3000, 1100, 10, 300)
        if target == "other_storey":
            storey = model.by_type("IfcBuildingStorey")[1]
        else:
            flight.Representation.Representations[0].Items[0].Depth = 2000.0
            _place_stair_part(flight, (0.0, 0.0, -1000.0), (1.0, 0.0, 0.0))
        model.createIfcRelContainedInSpatialStructure(
            ifcopenshell.guid.new(), None, None, None, [flight], storey
        )

    out = _run(tmp_path, model)

    assert out.counts[APARTMENT_TRAVEL] == {"insufficient_data": 1}
    assert _keys(out, APARTMENT_TRAVEL) == {door.GlobalId: key}


@pytest.mark.parametrize(
    ("occupancy_type", "elevation", "occupancy", "count", "status", "threshold", "case"),
    [
        (None, 0.0, 60, 1, "fail", 50, "Rooms"),
        (None, 0.0, 60, 2, "pass", 50, "Rooms"),
        (None, 0.0, 50, 1, "insufficient_data", 50, "Rooms"),
        ("Ф4.3", 0.0, 50, 1, "not_applicable", 50, "Rooms"),
        (None, 0.0, 10, 1, "not_applicable", 50, "Rooms"),
        ("Ф1.1", 0.0, 12, 1, "fail", 10, "Ф1.1"),
        ("Ф1.1", 0.0, 9, 1, "not_applicable", 10, "Ф1.1"),
        ("Ф1.1 / Ф1.3", -3000.0, 12, 1, "fail", 10, "Ф1.1"),
        (None, -3000.0, 20, 1, "fail", 15, "Basement"),
        (None, -3000.0, 15, 1, "insufficient_data", 15, "Basement"),
        (None, -3000.0, None, 1, "insufficient_data", 15, "Basement"),
        (None, None, 20, 1, "insufficient_data", 50, "Rooms"),
    ],
)
def test_evacuation_exit_count_by_occupancy(
    tmp_path: Path,
    *,
    occupancy_type: str | None,
    elevation: float | None,
    occupancy: int | None,
    count: int,
    status: str,
    threshold: int,
    case: str,
) -> None:
    model = _model()
    storey = _building_storey(model, occupancy_type, (elevation,))
    door = _exit(model, 1000, 2100)
    space = _space_boundary(door, occupancy)
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, storey, [space])
    model.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(), None, None, None, space, door, None, "PHYSICAL", "EXTERNAL"
    )
    _spacing_exit(space, None, fire_exit=False)
    if count == 2:
        _spacing_exit(space, None)

    out = _run(tmp_path, model)

    assert out.counts.get("KZ-FIRE-014") == {status: 1}
    keys = _keys(out, "KZ-FIRE-014")
    if status == "insufficient_data":
        assert keys == {
            space.GlobalId: "exit:occupancy_unknown" if occupancy is None else "exit:class_unknown"
        }
    else:
        assert keys == ({space.GlobalId: "exit:count"} if status == "fail" else {})
    evidence = {"clause": "5.2.4", "occupancy": occupancy, "threshold": threshold, "exits": count}
    if status == "fail":
        (finding,) = [f for f in out.findings if f.rule_id == "KZ-FIRE-014"]
        assert finding.actual == "1 exit(s)"
        assert case in finding.message and f"more than {threshold}" in finding.message
        assert finding.evidence == evidence
    elif status == "pass":
        from axiom.rules.kz_fire.exit_count import _exit_count  # noqa: PLC0415 - keep test additions together

        result = _exit_count(
            space, read_buildings=lambda: common._building_fire_data(model), has_fire_exit_data=lambda: True
        )
        assert result.evidence == evidence


@pytest.mark.parametrize(
    ("elsewhere", "status", "key"),
    [
        (None, "insufficient_data", "exit:fire_exit_unknown"),
        (False, "fail", "exit:count"),
        (True, "fail", "exit:count"),
    ],
)
def test_evacuation_exit_count_requires_fire_exit_data_in_model(
    tmp_path: Path, elsewhere: bool | None, status: str, key: str
) -> None:
    model = _model()
    space = _space_boundary(_element(model, "IfcDoor"), 60)
    if elsewhere is not None:
        _exit(model, 1000, 2100, fire_exit=elsewhere)

    out = _run(tmp_path, model)

    assert out.counts.get("KZ-FIRE-014") == {status: 1}
    assert _keys(out, "KZ-FIRE-014") == {space.GlobalId: key}
    (finding,) = [f for f in out.findings if f.rule_id == "KZ-FIRE-014"]
    assert finding.actual == ("0 exit(s)" if status == "fail" else None)


def test_corridor_without_served_rooms_has_unknown_occupancy(tmp_path: Path) -> None:
    model = _model()
    corridor = _size_corridor(model, 1100.0, 2700.0)
    corridor.Name = "Corridor"

    out = _run(tmp_path, model)

    assert _keys(out, "KZ-FIRE-015") == {corridor.GlobalId: "corridor:occupancy_unknown"}


@pytest.mark.parametrize("known", [10, 40, 50])
def test_exit_width_with_an_unknown_served_space_is_insufficient(tmp_path: Path, known: int) -> None:
    model = _model()
    door = _exit(model, 1300, 2100, clear=1100)
    _space_boundary(door, known)
    _space_boundary(door, None)

    out = _run(tmp_path, model)

    assert _keys(out, OCCUPANCY_WIDTH) == {door.GlobalId: "exit:occupancy_unknown"}


def test_exit_count_room_without_boundaries_is_insufficient(tmp_path: Path) -> None:
    model = _model()
    space = _element(model, "IfcSpace")
    pset = ifcopenshell.api.run("pset.add_pset", model, product=space, name=common.SPACE_OCCUPANCY_PSET)
    ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties={"OccupancyNumber": 60})
    _exit(model, 1000, 2100)

    out = _run(tmp_path, model)

    assert _keys(out, "KZ-FIRE-014") == {space.GlobalId: "exit:boundaries_unknown"}
