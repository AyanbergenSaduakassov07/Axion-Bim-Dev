"""Known-answer IFCs for the advisory fire-safety checks (СП РК 2.02-101-2022)."""

from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.rules import kz_fire
from axiom.rules.engine import AuditOutput
from axiom.rules.kz_fire import FIRE_RULE_IDS, run_fire
from tests.test_kz_mgn import _element, _model, _pset

OCCUPANCY_WIDTH = "KZ-FIRE-007"
FLIGHT_OCCUPANCY_WIDTH = "KZ-FIRE-008"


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
    assert fine.GlobalId not in _keys(out, "KZ-FIRE-003") | _keys(out, "KZ-FIRE-004")


def test_rule_ids_are_the_advisory_set():
    assert {f"KZ-FIRE-00{i}" for i in range(1, 9)} == FIRE_RULE_IDS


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
) -> None:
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
    assert all(term in finding.message for term in ("Ф1.1", "Ф4.1", "1.80 m", "functional fire class"))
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
    read_occupancies = kz_fire._storey_occupancy
    calls = 0

    def count_reads(model: ifcopenshell.file) -> kz_fire._StoreyOccupancy | None:
        nonlocal calls
        calls += 1
        return read_occupancies(model)

    monkeypatch.setattr(kz_fire, "_storey_occupancy", count_reads)

    assert _run(tmp_path, model).counts.get(FLIGHT_OCCUPANCY_WIDTH) == {"not_applicable": 2}
    assert calls == 1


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
