"""Known-answer IFC4 cases for the second wave of advisory norm checks."""

import re

import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, doors, lighting, residential, rooms, run_norms, stairs
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _boundary, _fixture, _part, _quantity, _run_result

RES = "3.02-101-2012"
PUB = "3.02-107-2014"
PRE = "3.02-110-2012"
CLINIC = "3.02-113-2014"
FIRE = "2.02-01-2023"
WAVE2 = {
    RES: (
        "4.2.21",
        "4.4.2.5",
        "4.4.2.13",
        "table-6",
        "4.4.3.24",
        "table-7",
        "4.4.4.10",
        "4.4.4.15",
        "4.4.4.25",
        "4.6.5",
    ),
    PUB: ("4.1.7", "4.1.10", "4.1.11", "4.2.2.2", "4.2.2.13", "4.2.2.35"),
    PRE: ("4.4.1.17", "4.4.3.8", "4.4.3.13"),
    CLINIC: ("table-3",),
    FIRE: ("5.3.46",),
}
WAVE2_IDS = {f"KZ-NORM-{doc}-{clause}" for doc, clauses in WAVE2.items() for clause in clauses}
INPUTS = "Axiom_KzNorm"


def _length(element: entity_instance, key: str, value: float, pset: str = INPUTS) -> None:
    _pset(element, pset, **{key: element.file.createIfcLengthMeasure(value)})


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(
    ("kind", "tag", "doc", "clause", "key", "passing", "failing"),
    [
        ("residential", "Общая эвакуационная галерея", RES, "4.2.21", "ClearWidth", 1200, 1199),
        ("residential", "Доступный внеквартирный коридор", RES, "4.2.21", "ClearWidth", 1800, 1799),
        ("residential", "Консьерждің жұмыс бөлмесі", RES, "4.4.2.5", "NetFloorArea", 3.5, 3.49),
        ("residential", "Apartment kitchen", RES, "table-7", "NetFloorArea", 5, 4.99),
        ("residential", "Квартирная прихожая", RES, "table-7", "ClearWidth", 1200, 1199),
        ("residential", "Пәтердің жатын бөлмесі", RES, "4.4.4.10", "ClearWidth", 2400, 2399),
        ("residential", "Apartment living room", RES, "4.4.4.10", "ClearWidth", 3000, 2999),
        ("residential", "Внутриквартирный коридор", RES, "4.4.4.25", "FinishCeilingHeight", 2100, 2099),
        ("residential", "Балкон доступной квартиры", RES, "4.6.5", "ClearWidth", 1400, 1399),
        ("school", "Вспомогательное помещение", PUB, "4.1.7", "FinishCeilingHeight", 2500, 2499),
        ("public", "Technical storey service passage", PUB, "4.1.10", "Headroom", 1800, 1799),
        (
            "healthcare",
            "Техническое подполье только для негорючих сетей",
            PUB,
            "4.1.11",
            "FinishCeilingHeight",
            1600,
            1599,
        ),
        ("preschool", "Тамбур-шлюз детской группы", PRE, "4.4.1.17", "ClearWidth", 1600, 1599),
        ("preschool", "Бір орындық оқшаулағыш палатасы", PRE, "4.4.3.8", "NetFloorArea", 6, 5.99),
        ("preschool", "№101 — Двухкоечная палата изолятора №3", PRE, "4.4.3.8", "NetFloorArea", 6, 5.99),
        (
            "preschool",
            "General preschool main entrance security room",
            PRE,
            "4.4.3.13",
            "NetFloorArea",
            5,
            4.99,
        ),
    ],
)
def test_spaces(  # noqa: PLR0913, PLR0917
    kind: str, tag: str, doc: str, clause: str, key: str, passing: float, failing: float, passes: bool
) -> None:
    model, building = _fixture(kind)
    room = _part(building, "IfcSpace", "120")
    room.LongName = tag
    _pset(room, INPUTS, HousingClass="III", AccessibleDwelling=False)
    if clause == "4.4.2.5":  # the rest of the clause is declared; the area is what varies
        _pset(room, INPUTS, HasWCWithSinkEnteredFromWorkRoom=True, HasSleepingPlace=False)
    value = passing if passes else failing
    if key in ("NetFloorArea", "FinishCeilingHeight"):
        _quantity(room, "Qto_SpaceBaseQuantities", key, value)
    elif key == "ClearWidth":
        _length(room, key, value, "Pset_SpaceCommon")
    else:
        _length(room, key, value)
    if clause == "4.4.1.17":
        _length(room, "RouteDepth", 6000)
        _boundary(room, _part(building, "IfcWindow"), external=True)
    _run_result(model, f"KZ-NORM-{doc}-{clause}", room, passes)


def test_wave2_ids_are_registered() -> None:
    rows = {
        row["implemented"]: (doc["edition"], row)
        for doc in yaml.safe_load(REGISTER.read_text())["documents"]
        for row in doc.get("clauses", ())
        if "implemented" in row
    }
    rules = {rule.meta.id: rule.meta for rule in NORM_RULES if rule.meta.id in WAVE2_IDS}
    assert rules.keys() == WAVE2_IDS
    for rule_id, meta in rules.items():
        edition, row = rows[rule_id]
        assert (row["id"], edition, "draft") == (
            f"{meta.source.reference} {meta.source.clause}",
            meta.source.edition,
            meta.source.review,
        )
        assert set(next(rule.object_types for rule in NORM_RULES if rule.meta.id == rule_id)) <= set(
            row["object_types"]
        )


def test_wave2_unknown_object_type() -> None:
    model, building = _fixture(None)
    building.Name = "Residential"
    _part(building, "IfcSpace", "Apartment kitchen")
    out = run_norms(model, 42)
    assert all(out.counts[rule_id] == {"insufficient_data": 1} for rule_id in WAVE2_IDS)
    assert {f.rule_id for f in out.findings if f.issue_key == "object_type:unknown"} >= WAVE2_IDS


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(("route", "minimum"), [(40000, 1400), (40001, 1600)])
def test_corridor_type_route_band(passes: bool, route: float, minimum: float) -> None:
    model, building = _fixture("residential")
    room = _part(building, "IfcSpace", "Corridor-block egress segment")
    _length(room, "RouteLength", route)
    _length(room, "ClearWidth", minimum if passes else minimum - 1)
    _run_result(model, f"KZ-NORM-{RES}-4.2.21", room, passes)


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(("depth", "minimum"), [(2099, 1800), (2100, 2500)])
def test_opposed_lifts(passes: bool, depth: float, minimum: float) -> None:
    model, building = _fixture("residential")
    room = _part(building, "IfcSpace", "Opposed lift bank lobby")
    _length(room, "MaxCabinDepth", depth)
    _length(room, "ClearWidth", minimum if passes else minimum - 1)
    _run_result(model, f"KZ-NORM-{RES}-4.4.3.24", room, passes)


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(("rooms", "multilevel", "minimum"), [(1, False, 26.6), (4, True, 68.4)])
def test_apartment_total_area(passes: bool, rooms: int, multilevel: bool, minimum: float) -> None:
    model, building = _fixture("residential")
    space = _part(building, "IfcSpace", "Apartment total")
    _pset(
        space,
        INPUTS,
        HousingClass="IV",
        HabitableRooms=rooms,
        Multilevel=multilevel,
        AccessibleDwelling=False,
    )
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", minimum if passes else minimum - 0.01)
    _run_result(model, f"KZ-NORM-{RES}-table-7", space, passes)


@pytest.mark.parametrize(
    ("sloped", "area", "passes"),
    [
        (False, 5.5, True),
        (False, 5.49, False),
        (False, 8, True),
        (False, 8.01, False),
        (True, 4.4, True),
        (True, 4.39, False),
    ],
)
def test_residential_daylight(sloped: bool, area: float, passes: bool) -> None:
    model, building = _fixture("residential")
    room = _part(building, "IfcSpace", "Пәтердің ас үйі")
    window = _part(building, "IfcWindow")
    for _ in range(2):
        _boundary(room, window, external=True)
    _pset(room, INPUTS, SlopedUpperStoreyOpenings=sloped)
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", 44)
    _quantity(window, "Qto_WindowBaseQuantities", "LightOpeningArea", float(area))
    _run_result(model, f"KZ-NORM-{RES}-4.4.4.15", room, passes)


@pytest.mark.parametrize(
    ("width", "depth", "flight_width", "passes"),
    [
        (1200, 1200, 1000, True),
        (1199, 1200, 1000, False),
        (1200, 1199, 1000, False),
        (1200, 1200, 999, False),
    ],
)
def test_entrance_porch(width: float, depth: float, flight_width: float, passes: bool) -> None:
    model, building = _fixture("residential")
    stair = _part(building, "IfcStair", "Лестница входного крыльца")
    flight = _part(stair, "IfcStairFlight")
    landing = _part(stair, "IfcSlab")
    landing.PredefinedType = "LANDING"
    _length(landing, "ClearWidth", width)
    _length(landing, "ClearDepth", depth)
    _length(flight, "ClearWidth", flight_width)
    _pset(stair, INPUTS, HasCanopyOverSteps=True)
    _run_result(model, f"KZ-NORM-{RES}-4.4.2.13", stair, passes)


@pytest.mark.parametrize(
    ("tag", "width", "rise", "going"),
    [
        ("Two storey sectional residential flight", 1050, 160, 240),
        ("Sectional residential flight 3 or more storeys", 1050, 160, 280),
        ("Corridor block residential flight", 1200, 160, 280),
        ("Пәтер ішіндегі саты маршы", 900, 160, 200),
    ],
)
@pytest.mark.parametrize("deficiency", [None, "width", "slope"])
def test_residential_flight(
    tag: str, width: float, rise: float, going: float, deficiency: str | None
) -> None:
    model, building = _fixture("residential")
    flight = _part(building, "IfcStairFlight", tag)
    flight.PredefinedType = "STRAIGHT"
    flight.RiserHeight = rise
    flight.TreadLength = going - (deficiency == "slope")
    _length(flight, "ClearWidth", width - (deficiency == "width"))
    _run_result(model, f"KZ-NORM-{RES}-table-6", flight, deficiency is None)


@pytest.mark.parametrize(
    ("tag", "count", "passes"),
    [
        ("Ordinary straight flight between landings", 3, True),
        ("Ordinary straight flight between landings", 2, False),
        ("Ordinary straight flight between landings", 16, True),
        ("Ordinary straight flight between landings", 17, False),
        ("Бір маршты баспалдақ", 18, True),
        ("Бір маршты баспалдақ", 19, False),
    ],
)
def test_public_riser_counts(tag: str, count: int, passes: bool) -> None:
    model, building = _fixture("school")
    flight = _part(building, "IfcStairFlight", tag)
    flight.PredefinedType = "STRAIGHT"
    flight.NumberOfRisers = count
    _run_result(model, f"KZ-NORM-{PUB}-4.2.2.2", flight, passes)


@pytest.mark.parametrize("passes", [True, False])
def test_public_egress_slope(passes: bool) -> None:
    model, building = _fixture("public")
    flight = _part(building, "IfcStairFlight", "Эвакуационный марш")
    flight.PredefinedType = "STRAIGHT"
    flight.RiserHeight = 160
    flight.TreadLength = 320 if passes else 319
    _pset(flight, INPUTS, SportsStandFlight=False)
    _run_result(model, f"KZ-NORM-{PUB}-4.2.2.13", flight, passes)


@pytest.mark.parametrize("passes", [True, False])
@pytest.mark.parametrize(("area", "minimum"), [(100, 1400), (150, 1600), (400, 2000), (400.01, 2500)])
def test_retail_aisle(passes: bool, area: float, minimum: float) -> None:
    model, building = _fixture("public")
    room = _part(building, "IfcSpace", "Сауда залы")
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", area)
    _length(room, "MinEgressAisleWidth", minimum if passes else minimum - 1)
    _run_result(model, f"KZ-NORM-{PUB}-4.2.2.35", room, passes)


@pytest.mark.parametrize(
    ("label", "width", "operation", "unequal"),
    [
        ("Пациентская палата", 1200, "DOUBLE_DOOR_SINGLE_SWING", True),
        ("Дәрігер кабинеті", 1000, "SINGLE_SWING_LEFT", False),
        ("Radiology procedure room", 1200, "DOUBLE_DOOR_SINGLE_SWING", False),
        ("Барозал", 1500, "DOUBLE_DOOR_SINGLE_SWING", False),
        ("Ward patient toilet", 900, "SINGLE_SWING_LEFT", False),
    ],
)
@pytest.mark.parametrize("passes", [True, False])
def test_clinical_door(label: str, width: float, operation: str, unequal: bool, passes: bool) -> None:
    model, building = _fixture("healthcare")
    room = _part(building, "IfcSpace", label)
    door = _part(building, "IfcDoor")
    door.OperationType = operation
    _boundary(room, door)
    _length(door, "ClearWidth", width if passes else width - 1, "Pset_DoorCommon")
    _pset(door, INPUTS, UnequalLeaves=unequal)
    _run_result(model, f"KZ-NORM-{CLINIC}-table-3", door, passes)


@pytest.mark.parametrize(("unequal", "passes"), [(True, True), (False, False)])
def test_ward_requires_unequal_leaves(unequal: bool, passes: bool) -> None:
    model, building = _fixture("healthcare")
    room = _part(building, "IfcSpace", "Operating room")
    door = _part(building, "IfcDoor")
    door.OperationType = "DOUBLE_DOOR_SINGLE_SWING"
    _boundary(room, door)
    _length(door, "ClearWidth", 1200, "Pset_DoorCommon")
    _pset(door, INPUTS, UnequalLeaves=unequal)
    _run_result(model, f"KZ-NORM-{CLINIC}-table-3", door, passes)


@pytest.mark.parametrize(
    ("name", "object_type", "status"),
    [
        ("101", "101 Палата №3", "pass"),
        ("101", "101 ПЕРЕВЯЗОЧНАЯ", "pass"),
        ("101", "Кабинет приёма врача", "pass"),
        ("101", "Бір орынды палата", "pass"),
        ("101", "Коридор", "not_evaluated"),
        ("Коридор", "Палата", "not_evaluated"),
        ("Коридор перед палатой", "Палата", "not_evaluated"),
        ("101", "Коридор перед палатой", "not_evaluated"),
        ("101", "Процедурная", "not_evaluated"),
    ],
)
def test_clinical_door_room_type_keeps_exact_matching(name: str, object_type: str, status: str) -> None:
    model, building = _fixture("healthcare")
    room = _part(building, "IfcSpace", name)
    room.ObjectType = object_type
    door = _part(building, "IfcDoor")
    door.OperationType = "DOUBLE_DOOR_SINGLE_SWING"
    _boundary(room, door)
    _length(door, "ClearWidth", 1200, "Pset_DoorCommon")
    _pset(door, INPUTS, UnequalLeaves=True)

    assert run_norms(model, 42).counts[f"KZ-NORM-{CLINIC}-table-3"] == {status: 1}


@pytest.mark.parametrize("passes", [True, False])
def test_self_closing_internal_exit(passes: bool) -> None:
    model, building = _fixture("school")
    door = _part(building, "IfcDoor")
    _pset(door, "Pset_DoorCommon", FireExit=True, IsExternal=False, SelfClosing=passes)
    _run_result(model, f"KZ-NORM-{FIRE}-5.3.46", door, passes)


def test_incomplete_tags_or_evidence_do_not_guess() -> None:
    model, building = _fixture("residential")
    room = _part(building, "IfcSpace", "Apartment living room")
    room.LongName = "Apartment bedroom"
    _length(room, "ClearWidth", 1000)
    door = _part(building, "IfcDoor")
    _pset(door, "Pset_DoorCommon", FireExit=True, IsExternal=True, SelfClosing=False)
    out = run_norms(model, 42)
    assert out.counts[f"KZ-NORM-{RES}-4.4.4.10"] == {"not_evaluated": 1}
    assert out.counts[f"KZ-NORM-{FIRE}-5.3.46"] == {"insufficient_data": 1}


def _numbers(text: str) -> tuple[float, ...]:
    return tuple(float(value.replace(",", ".")) for value in re.findall(r"\d+(?:[.,]\d+)?", text))


def test_wave2_thresholds_match_register() -> None:
    rows = {
        row["id"]: row
        for doc in yaml.safe_load(REGISTER.read_text())["documents"]
        for row in doc.get("clauses", ())
        if row.get("implemented") in WAVE2_IDS
    }
    thresholds = {
        **{f"{residential.STANDARD[0]} {clause}": limits for clause, limits in residential.LIMITS.items()},
        f"{residential.STANDARD[0]} {stairs.PORCH}": stairs.PORCH_LIMITS,
        f"{residential.STANDARD[0]} {stairs.FLIGHT}": stairs.FLIGHT_LIMITS,
        f"{residential.STANDARD[0]} {lighting.LIGHT}": lighting.LIGHT_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {stairs.RISERS}": stairs.RISER_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {stairs.SLOPE}": stairs.SLOPE_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {rooms.AUX}": rooms.AUX_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {rooms.SERVICE}": rooms.SERVICE_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {rooms.INTERSPACE}": rooms.INTERSPACE_LIMITS,
        f"{rooms.PUBLIC_STANDARD[0]} {rooms.RETAIL}": rooms.RETAIL_LIMITS,
        f"{rooms.PRESCHOOL_STANDARD[0]} {rooms.VESTIBULE}": rooms.VESTIBULE_LIMITS,
        f"{rooms.PRESCHOOL_STANDARD[0]} {rooms.ISOLATION}": rooms.ISOLATION_LIMITS,
        f"{rooms.PRESCHOOL_STANDARD[0]} {rooms.SECURITY}": rooms.SECURITY_LIMITS,
        f"{doors.HEALTHCARE_STANDARD[0]} {doors.CLINICAL}": doors.CLINICAL_LIMITS,
    }
    closing = rows.pop(f"{doors.FIRE_STANDARD[0]} {doors.CLOSING}")
    assert closing["threshold"] == "Self-closing except exterior discharge doors"
    assert doors.CLOSING_REQUIRED is True and "устройствами для самозакрывания" in closing["quote"]
    assert rows.keys() == thresholds.keys()
    for row_id, row in rows.items():
        clause = row_id.split(" ", 3)[-1]
        threshold = row["threshold"]
        if clause == residential.AREAS:
            notes = row["additional_quotes"][0]["quote"]
            assert (
                _numbers(re.search(r"увеличивается на (\d+) м2", row["quote"])[1])[0],
                _numbers(re.search(r"кухни – (\d+) м²", notes)[1])[0],
                _numbers(re.search(r"прихожей - из расчета ширины не менее ([\d,]+) м", notes)[1])[0],
                _numbers(re.search(r"в пределах (\d+)%", notes)[1])[0],
            ) == residential.AREA_NOTES
            threshold = threshold.replace("1–4 rooms", "")
        elif clause == residential.CORRIDOR:
            repeated = re.search(r"> (\d+) м", threshold)
            assert int(repeated[1]) == residential.CORRIDOR_LIMITS[1]
            threshold = threshold.replace(repeated[0], "")
        elif clause == stairs.FLIGHT:
            threshold = threshold.replace("≥ 3 storeys", "").replace("1:", "")
        elif clause == lighting.LIGHT:
            threshold = threshold.replace("1 : ", "")
        elif clause == doors.CLINICAL and row_id.startswith("СП РК 3.02-113-2014"):
            threshold = threshold.replace("rows 1–5", "")
        assert thresholds[row_id] == _numbers(threshold), row_id


def test_explicit_exceptions_skip_without_reporting_violations() -> None:
    model, building = _fixture("public")
    door = _part(building, "IfcDoor")
    _pset(door, "Pset_DoorCommon", FireExit=True, IsExternal=True, SelfClosing=False)
    _pset(door, INPUTS, ExteriorDischarge=True)
    flight = _part(building, "IfcStairFlight", "Egress flight")
    _pset(flight, INPUTS, SportsStandFlight=True)
    out = run_norms(model, 42)
    ids = {f"KZ-NORM-{FIRE}-5.3.46", f"KZ-NORM-{PUB}-4.2.2.13"}
    assert all(out.counts[rule_id] == {"not_applicable": 1} for rule_id in ids)
    assert not any(finding.rule_id in ids for finding in out.findings)


def test_recommended_apartment_areas_require_accessibility_context() -> None:
    model, building = _fixture("residential")
    room = _part(building, "IfcSpace", "Apartment kitchen")
    _pset(room, INPUTS, HousingClass="III")
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", 4.0)
    out = run_norms(model, 42)
    assert out.counts[f"KZ-NORM-{RES}-table-7"] == {"insufficient_data": 1}
