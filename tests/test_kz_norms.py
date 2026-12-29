"""Known-answer IFC4 cases for the draft Kazakhstan norm checks."""

import re
from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, accessibility, healthcare, preschool, public, run_norms, school
from axiom.services.gate import delivery_findings
from tests.fixtures.factory import CLEAN, build
from tests.test_kz_mgn import _element, _model, _pset

REGISTER = Path(__file__).resolve().parents[1] / "standards/kz/norm-register.yaml"


def _fixture(kind: str | None) -> tuple[ifcopenshell.file, entity_instance]:
    model = _model()
    (project,) = model.by_type("IfcProject")
    project.UnitsInContext.Units += (model.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE"),)
    building = _element(model, "IfcBuilding")
    if kind is not None:
        _pset(building, "Pset_BuildingCommon", OccupancyType=kind)
    return model, building


def _part(parent: entity_instance, ifc_class: str, name: str = "") -> entity_instance:
    element = _element(parent.file, ifc_class)
    element.Name = name or None
    api = ifcopenshell.api
    if ifc_class == "IfcDoor":
        api.run("spatial.assign_container", parent.file, products=[element], relating_structure=parent)
    else:
        api.run("aggregate.assign_object", parent.file, products=[element], relating_object=parent)
    return element


def _quantity(element: entity_instance, set_name: str, key: str, value: float) -> None:
    model = element.file
    qto = ifcopenshell.api.run("pset.add_qto", model, product=element, name=set_name)
    ifcopenshell.api.run("pset.edit_qto", model, qto=qto, properties={key: value})


def _boundary(space: entity_instance, element: entity_instance, external: bool = False) -> None:
    space.file.createIfcRelSpaceBoundary(
        ifcopenshell.guid.new(),
        None,
        None,
        None,
        space,
        element,
        None,
        "PHYSICAL",
        "EXTERNAL" if external else "INTERNAL",
    )


def _exit(building: entity_instance, room_tag: str, count: int | None, width: float) -> entity_instance:
    room = _part(building, "IfcSpace", room_tag)
    if count is not None:
        _pset(room, "Pset_SpaceOccupancyRequirements", OccupancyNumber=count)
    door = _part(building, "IfcDoor")
    _pset(door, "Pset_DoorCommon", FireExit=True, ClearWidth=door.file.createIfcLengthMeasure(width))
    _boundary(room, door)
    return door


def _run_result(model: ifcopenshell.file, rule_id: str, element: entity_instance, passes: bool) -> None:
    out = run_norms(model, 42)
    assert out.counts[rule_id].get("pass" if passes else "fail") == 1
    hits = [f for f in out.findings if f.rule_id == rule_id and f.global_id == element.GlobalId]
    if passes:
        assert hits == []
    else:
        (finding,) = hits
        assert finding.status == "fail"
        meta = next(r for r in out.rules if r.id == rule_id)
        assert finding.evidence["register_row_id"] == f"{meta.source.reference} {meta.source.clause}"
        assert finding.evidence["edition"] == meta.source.edition
        assert "черновик" in finding.message
    assert not delivery_findings(out.findings)


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(
    ("kind", "tag", "count", "rule", "passing", "failing"),
    [
        ("мектеп", "Classroom", 16, "3.02-107-2014-4.2.2.29", 900, 899),
        ("kindergarten", "Групповая ячейка", 15, "3.02-110-2012-4.3.5", 900, 899),
        ("детский сад", "Топтық ұяшық", 16, "3.02-110-2012-4.3.5", 1200, 1199),
    ],
)
def test_exit_width(  # noqa: PLR0917
    passes: bool, kind: str, tag: str, count: int, rule: str, passing: float, failing: float
) -> None:
    model, building = _fixture(kind)
    door = _exit(building, tag, count, passing if passes else failing)
    _run_result(model, f"KZ-NORM-{rule}", door, passes)


@pytest.mark.parametrize(
    ("name", "field", "label", "minimum"),
    [
        ("101 ОДНОМЕСТНАЯ–ПАЛАТА №3", "LongName", None, 2.9),
        ("101", "LongName", "Бір орынды палата", 2.9),
        ("101", "ObjectType", "single-occupancy ward", 2.9),
        ("Коридор", "ObjectType", "single-occupancy ward", None),
        ("101", "Category", "КАБИНЕТ ПРИЁМА ВРАЧА", 2.4),
        ("101 Палата №3", "LongName", None, None),
        ("Коридор", "LongName", None, None),
        ("101", "LongName", "Процедурная", None),
        ("101", "ObjectType", "Палатная секция", None),
    ],
)
def test_healthcare_room_width_uses_register_room_types(  # noqa: PLR0917
    name: str, field: str, label: str | None, minimum: float | None
) -> None:
    _, building = _fixture("healthcare")
    room = _part(building, "IfcSpace", name)
    if field == "Category":
        _pset(room, "Pset_SpaceCommon", Category=label)
    else:
        setattr(room, field, label)
    _pset(room, "Pset_SpaceCommon", ClearWidth=room.file.createIfcLengthMeasure(1000))

    result = healthcare.RULES[0].check(room)
    if minimum is None:
        assert result.status == "not_evaluated"
        assert result.issue_key == "room_use:unknown"
    else:
        assert result.status == "fail"
        assert result.expected == f"≥ {minimum:g} м"


@pytest.mark.parametrize("label", ["101 УЧЕБНОЕ–ПОМЕЩЕНИЕ №3", "Оқу бөлмесі", "Teaching room"])
def test_school_exit_uses_room_object_type(label: str) -> None:
    model, building = _fixture("school")
    door = _exit(building, "101", 16, 899)
    (room,) = model.by_type("IfcSpace")
    room.ObjectType = label
    _run_result(model, "KZ-NORM-3.02-107-2014-4.2.2.29", door, False)


@pytest.mark.parametrize(
    ("kind", "label", "slug", "quantity", "passing", "failing"),
    [
        ("детский сад", "Эвакуационный коридор, зона МГН", "3.02-110-2012-4.3.6", "ClearWidth", 1600, 1599),
        ("preschool", "Egress corridor", "3.02-110-2012-4.3.6", "ClearWidth", 1400, 1399),
        ("балабақша", "Негізгі дәліз", "3.02-110-2012-4.4.1.21", "ClearWidth", 2450, 2451),
        ("балабақша", "Негізгі дәліз", "3.02-110-2012-4.4.1.21", "ClearWidth", 2000, 1999),
        ("preschool", "Group room", "3.02-110-2012-4.1.4", "FinishCeilingHeight", 3000, 2999),
        ("preschool", "Физкультурный зал", "3.02-110-2012-4.1.4", "FinishCeilingHeight", 6000, 5999),
        ("preschool", "Ас үй", "3.02-110-2012-4.4.3.9", "NetFloorArea", 15, 14.9),
        ("clinic", "Однокоечная палата", "3.02-113-2014-table-1", "ClearWidth", 2900, 2899),
        ("аурухана", "Коридор палатного отделения", "3.02-113-2014-table-2", "ClearWidth", 2400, 2399),
        ("поликлиника", "Outpatient corridor", "3.02-113-2014-table-2", "ClearWidth", 2000, 1999),
        ("аурухана", "Коридор палатной секции", "3.02-113-2014-table-2", "ClearWidth", 2400, 2399),
        (
            "healthcare",
            "Комната персонала инфекционного отделения",
            "3.02-113-2014-4.3.6.17.2",
            "NetFloorArea",
            14,
            13.9,
        ),
        ("healthcare", "Staff room", "3.02-113-2014-4.3.6.17.2", "NetFloorArea", 12, 11.9),
        ("healthcare", "Комната для персонала", "3.02-113-2014-4.3.6.17.2", "NetFloorArea", 12, 11.9),
        ("public building", "Accessible corridor", "3.06-101-2012-4.3.2.38", "ClearWidth", 1500, 1499),
        (
            "public building",
            "Доступный коридор на две коляски",
            "3.06-101-2012-4.3.2.38",
            "ClearWidth",
            1800,
            1799,
        ),
        ("school", "Учебный кабинет", "3.02-107-2014-4.1.6", "FinishCeilingHeight", 3000, 2999),
        (
            "public building",
            "Laundry production room",
            "3.02-107-2014-4.1.6",
            "FinishCeilingHeight",
            3600,
            3599,
        ),
    ],
)
@pytest.mark.parametrize("passes", [True, False])
def test_space_dimensions(  # noqa: PLR0917
    passes: bool, kind: str, label: str, slug: str, quantity: str, passing: float, failing: float
) -> None:
    model, building = _fixture(kind)
    space = _part(building, "IfcSpace", "Room 123")
    space.LongName = label
    if quantity == "ClearWidth":
        _pset(
            space, "Pset_SpaceCommon", ClearWidth=model.createIfcLengthMeasure(passing if passes else failing)
        )
    else:
        _quantity(space, "Qto_SpaceBaseQuantities", quantity, passing if passes else failing)
    rule_id = f"KZ-NORM-{slug}"
    if passes and slug == "3.02-113-2014-4.3.6.17.2":
        # Register quote is truncated at "оборудованная": area alone cannot pass.
        out = run_norms(model, 42)
        assert out.counts[rule_id] == {"insufficient_data": 1}
        assert not delivery_findings(out.findings)
        return
    _run_result(model, rule_id, space, passes)


@pytest.mark.parametrize("passes", [True, False])
def test_threshold(passes: bool) -> None:
    model, building = _fixture("қоғамдық ғимарат")
    door = _part(building, "IfcDoor")
    _pset(
        door,
        "Pset_DoorCommon",
        IsExternal=True,
        HandicapAccessible=True,
        ThresholdHeight=model.createIfcLengthMeasure(14 if passes else 15),
    )
    _run_result(model, "KZ-NORM-3.06-101-2012-4.3.2.5", door, passes)


@pytest.mark.parametrize("passes", [True, False])
def test_preschool_daylight_opening_ratio(passes: bool) -> None:
    model, building = _fixture("preschool")
    room = _part(building, "IfcSpace", "Игровая")
    window = _part(building, "IfcWindow")
    for _ in range(2):
        _boundary(room, window, external=True)  # duplicate links must not double the glass area
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", 15)
    _quantity(window, "Qto_WindowBaseQuantities", "GlazedArea", 3.0 if passes else 2.99)
    if passes:  # the световой коэффициент is met, the КЕО part of the clause stays undecided
        assert run_norms(model, 42).counts["KZ-NORM-3.02-110-2012-4.4.4.18"] == {"insufficient_data": 1}
    else:
        _run_result(model, "KZ-NORM-3.02-110-2012-4.4.4.18", room, passes)


@pytest.mark.parametrize("passes", [True, False])
def test_landing_width(passes: bool) -> None:
    model, building = _fixture("общественное здание")
    stair = _part(building, "IfcStair")
    landing = _part(stair, "IfcSlab")
    landing.PredefinedType = "LANDING"
    flight = _part(stair, "IfcStairFlight")
    model.createIfcRelConnectsElements(ifcopenshell.guid.new(), None, None, None, None, landing, flight)
    for obj, width in ((flight, 1200), (landing, 1200 if passes else 1199)):
        _pset(obj, f"Pset_{obj.is_a()[3:]}Common", ClearWidth=model.createIfcLengthMeasure(width))
    _run_result(model, "KZ-NORM-3.02-107-2014-4.2.2.20", landing, passes)


def test_unknown_building_type_is_reported_once_per_rule() -> None:
    model, building = _fixture(None)
    building.Name = "School"  # an IFC Name is not a declaration of use
    for _ in range(3):
        _part(building, "IfcSpace", "Classroom")
    out = run_norms(model, 42)
    assert len(out.findings) == len(out.rules) == len(NORM_RULES)
    assert {f.issue_key for f in out.findings} == {"object_type:unknown"}
    assert {f.status for f in out.findings} == {"insufficient_data"}
    assert all(f.evidence["missing_inputs"] == ["IfcBuilding usage"] for f in out.findings)
    assert all("needs input: object type" in f.message for f in out.findings)
    assert all(sum(c.values()) == 1 for c in out.counts.values())


def test_fallback_building_type_and_unknown_room_or_occupancy() -> None:
    model, building = _fixture("Ф4.1")
    building.Description = "Secondary school"
    door = _exit(building, "Учебный кабинет", None, 800)
    _exit(building, "Office", 20, 800)
    _exit(building, "123", 20, 800)
    _exit(building, "Classroom", 15, 800)
    out = run_norms(model, 42)
    rule = "KZ-NORM-3.02-107-2014-4.2.2.29"
    assert out.counts[rule].get("fail", 0) == 0
    assert out.counts[rule]["not_applicable"] == 1  # the known 15-pupil classroom
    assert any(f.global_id == door.GlobalId and f.issue_key == "occupancy:unknown" for f in out.findings)
    assert any(f.rule_id == rule and f.issue_key == "room_use:unknown" for f in out.findings)


@pytest.mark.parametrize(
    ("topology", "fire_exit", "width_status", "closing_status"),
    [
        pytest.param("single", None, "insufficient_data", "insufficient_data", id="one-space"),
        pytest.param("external", None, "pass", "insufficient_data", id="external-boundary"),
        pytest.param("IfcStair", None, "pass", "pass", id="stair"),
        pytest.param("IfcStairFlight", None, "pass", "pass", id="stair-flight"),
        pytest.param("stair-label", None, "pass", "pass", id="stair-label"),
        pytest.param("internal", None, "insufficient_data", "insufficient_data", id="internal"),
        pytest.param("none", None, "not_evaluated", "insufficient_data", id="no-boundaries"),
        pytest.param("internal", True, "pass", "pass", id="explicit-true"),
        pytest.param("external", False, "not_applicable", "not_applicable", id="explicit-false"),
    ],
)
def test_door_exit_role_from_space_boundaries(
    topology: str, fire_exit: bool | None, width_status: str, closing_status: str
) -> None:
    model = build(CLEAN)
    (building,) = model.by_type("IfcBuilding")
    _pset(building, "Pset_BuildingCommon", OccupancyType="school")
    classroom = _part(building, "IfcSpace", "Classroom")
    _pset(classroom, "Pset_SpaceOccupancyRequirements", OccupancyNumber=20)
    door = _part(building, "IfcDoor")
    properties = {"ClearWidth": model.createIfcLengthMeasure(1.0), "SelfClosing": True}
    if fire_exit is not None:
        properties.update(FireExit=fire_exit, IsExternal=False)
    _pset(door, "Pset_DoorCommon", **properties)
    if topology != "none":
        _boundary(classroom, door, external=topology == "external")
    if topology not in {"none", "single"}:
        other = _part(
            building, "IfcSpace", "Лестничная клетка 1" if topology == "stair-label" else "Adjacent space"
        )
        _boundary(other, door)
        if topology in {"IfcStair", "IfcStairFlight"}:
            stair = _element(model, topology)
            ifcopenshell.api.spatial.assign_container(model, products=[stair], relating_structure=other)

    out = run_norms(model, 42)

    assert out.counts["KZ-NORM-3.02-107-2014-4.2.2.29"] == {width_status: 1}
    closing_rule = "KZ-NORM-2.02-01-2023-5.3.46"
    assert out.counts[closing_rule] == {closing_status: 1}
    if closing_status == "insufficient_data":
        (finding,) = (finding for finding in out.findings if finding.rule_id == closing_rule)
        assert finding.issue_key in {"discharge:unknown", "exit_role:unknown"}


def test_rule_sources_and_thresholds_match_register() -> None:
    rows = {
        c["id"]: (d["edition"], c)
        for d in yaml.safe_load(REGISTER.read_text())["documents"]
        for c in d.get("clauses", [])
        if "implemented" in c
    }
    constants = dict(
        accessibility.LIMITS + healthcare.LIMITS + preschool.LIMITS + public.LIMITS + school.LIMITS
    )
    wave1 = school.RULES + preschool.RULES + healthcare.RULES + public.RULES + accessibility.RULES
    wave1_ids = {entry.meta.id for entry in wave1}
    assert len(wave1_ids) == len(constants) == 14
    assert {entry.meta.id for entry in NORM_RULES if entry in wave1} == wave1_ids
    assert sum(row["implemented"] in wave1_ids for _, row in rows.values()) == 14
    for meta, _, _ in wave1:
        row_id = f"{meta.source.reference} {meta.source.clause}"
        edition, row = rows[row_id]
        assert row["implemented"] == meta.id and re.fullmatch(r"KZ-NORM-[a-z0-9.-]+", meta.id)
        assert meta.source.edition == edition and meta.source.review == "draft"
        assert row["txt_line"] > 0 and row["quote"]
        threshold = row["threshold"].replace("rows 1–5", "")
        values = tuple(float(v.replace(",", ".")) for v in re.findall(r"\d+(?:,\d+)?", threshold))
        if meta.source.clause == "4.4.4.18":
            values = (values[0] / values[1],)
        if meta.source.clause == "4.2.2.20":
            assert threshold == "Landing width ≥ flight width"
        assert constants[row_id] == values, row_id
