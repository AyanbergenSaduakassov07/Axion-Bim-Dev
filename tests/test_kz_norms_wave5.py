"""Known-answer IFC4 cases for the fifth wave of geometry checks."""

import pytest

from axiom.rules.kz_norms import run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity

RESIDENTIAL = "3.02-101-2012"
PUBLIC = "3.02-107-2014"
ADMIN = "3.02-108-2013"
ACCESS = "3.06-101-2012"
INPUTS = "Axiom_KzNorm"
DOOR = "Pset_DoorCommon"
type Property = tuple[str, str, bool | int]
type Case = tuple[str, str, str, str, tuple[Property, ...], str, str, float, float, str]

CASES: tuple[Case, ...] = (
    (
        RESIDENTIAL,
        "4.2.20",
        "residential",
        "IfcSpace",
        ((INPUTS, "OnEgressRoute", True),),
        INPUTS,
        "Headroom",
        2.0,
        1.999,
        "≥ 2 м",
    ),
    (
        RESIDENTIAL,
        "4.6.6",
        "residential",
        "IfcDoor",
        (),
        DOOR,
        "ThresholdHeight",
        0.014,
        0.015,
        "≤ 0.014 м",
    ),
    (
        ADMIN,
        "4.4.1.2",
        "administrative",
        "IfcSpace",
        ((INPUTS, "OfficeSpace", True),),
        "Qto_SpaceBaseQuantities",
        "FinishCeilingHeight",
        3.0,
        2.999,
        "≥ 3 м",
    ),
    (
        ACCESS,
        "4.3.2.41",
        "public",
        "IfcSpace",
        ((INPUTS, "InterbuildingPassage", True),),
        "Pset_SpaceCommon",
        "ClearWidth",
        2.0,
        1.999,
        "≥ 2 м",
    ),
    (
        ACCESS,
        "4.3.6.9",
        "public",
        "IfcSpace",
        ((INPUTS, "AccessibleVisitorReception", True), (INPUTS, "WorkstationCount", 1)),
        "Qto_SpaceBaseQuantities",
        "NetFloorArea",
        12.0,
        11.99,
        "≥ 12 м²",
    ),
    (
        ACCESS,
        "4.3.6.9",
        "public",
        "IfcSpace",
        ((INPUTS, "AccessibleVisitorReception", True), (INPUTS, "WorkstationCount", 2)),
        "Qto_SpaceBaseQuantities",
        "NetFloorArea",
        18.0,
        17.99,
        "≥ 18 м²",
    ),
)


@pytest.mark.parametrize("unit_prefix", [None, "MILLI"], ids=["m", "mm"])
@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}-{c[7]:g}" for c in CASES])
@pytest.mark.parametrize("status", ["pass", "fail", "insufficient_data", "not_applicable"])
def test_geometry_rule(case: Case, status: str, unit_prefix: str | None) -> None:
    doc, clause, kind, ifc_class, scope, pset, key, passing, failing, expected = case
    rule_id = f"KZ-NORM-{doc}-{clause}"
    wrong_building = status == "not_applicable" and not scope
    model, building = _fixture("public" if wrong_building else kind)
    (length_unit,) = (unit for unit in model.by_type("IfcSIUnit") if unit.UnitType == "LENGTHUNIT")
    length_unit.Prefix = unit_prefix
    element = _part(building, ifc_class)
    for index, (scope_set, prop, declared) in enumerate(scope):
        value = declared
        if index == 0 and status == "not_applicable":
            assert type(value) is bool
            value = not value
        _pset(element, scope_set, **{prop: value})
    value = passing if status == "pass" else failing
    if status != "insufficient_data":
        if key == "NetFloorArea":
            _quantity(element, pset, key, value)
        elif key == "FinishCeilingHeight":
            _quantity(element, pset, key, value * (1000 if unit_prefix else 1))
        else:
            length = model.createIfcLengthMeasure(value * (1000 if unit_prefix else 1))
            _pset(element, pset, **{key: length})

    output = run_norms(model, 42)
    assert output.counts[rule_id] == {status: 1}
    findings = [finding for finding in output.findings if finding.rule_id == rule_id]
    if status in {"pass", "not_applicable"}:
        assert findings == []
        return
    (finding,) = findings
    assert finding.global_id == element.GlobalId
    assert finding.evidence["clause"] == clause
    assert finding.evidence["review"] == "draft"
    if status == "fail":
        assert finding.expected == expected
        assert finding.evidence["measured"] == pytest.approx(failing)
    else:
        assert finding.issue_key == "measurement:unknown"


@pytest.mark.parametrize("case", [case for case in CASES if case[4]], ids=lambda c: f"{c[1]}-{c[7]:g}")
def test_unflagged_scope_is_never_a_fail(case: Case) -> None:
    doc, clause, kind, ifc_class, _, pset, key, _, failing, _ = case
    model, building = _fixture(kind)
    element = _part(building, ifc_class)
    if key in {"NetFloorArea", "FinishCeilingHeight"}:
        _quantity(element, pset, key, failing if key == "NetFloorArea" else failing * 1000)
    else:
        _pset(element, pset, **{key: model.createIfcLengthMeasure(failing * 1000)})

    assert run_norms(model, 42).counts[f"KZ-NORM-{doc}-{clause}"] == {"not_evaluated": 1}


@pytest.mark.parametrize(("height", "status"), [(0, "pass"), (-1, "insufficient_data")])
def test_threshold_height_accepts_zero_but_rejects_negative(height: int, status: str) -> None:
    model, building = _fixture("residential")
    door = _part(building, "IfcDoor")
    _pset(door, DOOR, ThresholdHeight=model.createIfcLengthMeasure(height))

    assert run_norms(model, 42).counts[f"KZ-NORM-{RESIDENTIAL}-4.6.6"] == {status: 1}


def test_egress_ceiling_height_does_not_establish_sprinkler_clearance() -> None:
    model, building = _fixture("residential")
    corridor = _part(building, "IfcSpace", "Egress corridor")
    _quantity(corridor, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2500)

    assert run_norms(model, 42).counts[f"KZ-NORM-{RESIDENTIAL}-4.2.20"] == {"insufficient_data": 1}


@pytest.mark.parametrize(("count", "status"), [(None, "insufficient_data"), (3, "not_applicable")])
def test_reception_area_requires_a_workstation_count(count: int | None, status: str) -> None:
    model, building = _fixture("public")
    room = _part(building, "IfcSpace")
    _pset(room, INPUTS, AccessibleVisitorReception=True)
    if count is not None:
        _pset(room, INPUTS, WorkstationCount=count)
    _quantity(room, "Qto_SpaceBaseQuantities", "NetFloorArea", 10.0)

    assert run_norms(model, 42).counts[f"KZ-NORM-{ACCESS}-4.3.6.9"] == {status: 1}


@pytest.mark.parametrize(
    ("doc", "clause", "kind", "ifc_class", "extra"),
    [
        (RESIDENTIAL, "4.2.20", "residential", "IfcSpace", {}),
        (ADMIN, "4.4.1.2", "administrative", "IfcSpace", {}),
        (ACCESS, "4.3.2.41", "public", "IfcSpace", {}),
        (ACCESS, "4.3.6.9", "public", "IfcSpace", {}),
    ],
)
def test_unflagged_rooms_fold_into_one_unevaluated_finding(
    doc: str, clause: str, kind: str, ifc_class: str, extra: dict
) -> None:
    model, building = _fixture(kind)
    for index in range(3):
        _part(building, ifc_class, f"Room {index}")

    output = run_norms(model, 42)
    rule_id = f"KZ-NORM-{doc}-{clause}"
    assert output.counts[rule_id] == {"not_evaluated": 3}
    assert len([f for f in output.findings if f.rule_id == rule_id]) == 1
