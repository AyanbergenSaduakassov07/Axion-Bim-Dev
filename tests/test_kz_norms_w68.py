"""W68 norm items: egress door scope and operations, declared-basis label, register basis wiring."""

from types import SimpleNamespace

import ifcopenshell
import ifcopenshell.api
import pytest
from ifcopenshell.util.element import get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS
from axiom.rules.kz_norms import NORM_RULES, _fold, common, geometry10, geometry11, geometry15, run_norms
from axiom.rules.kz_norms.measure import declared_bool
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import INPUTS, _exit_door, counts, mixed


def test_exit_door_blocked_operations() -> None:
    assert _exit_door("DOUBLE_DOOR_SLIDING", True) == {"fail": 1}


def test_door_without_fire_exit_flag_is_not_evaluated_not_insufficient() -> None:
    assert _exit_door("SINGLE_SWING_LEFT", None) == {"not_evaluated": 1}
    assert _exit_door(None, None) == {"not_evaluated": 1}
    # a blocked operation on a door of unknown role could be a violation, so the flag is still asked for
    assert _exit_door("DOUBLE_DOOR_SLIDING", None) == {"insufficient_data": 1}
    assert _exit_door("SINGLE_SWING_LEFT", None, Turnstile=True) == {"insufficient_data": 1}


def test_register_basis_is_read_by_src() -> None:
    assert common.register_basis("KZ-NORM-3.02-109-2012-4.4.1.9") == "declared"
    assert common.register_basis("KZ-NORM-nope") is None
    declared = [r for r in NORM_RULES if common.register_basis(r.meta.id) == "declared"]
    assert len(declared) == 189 and all(hasattr(r.check, "__wrapped__") for r in declared)


def test_declared_pass_carries_basis_label_for_geometry_rules() -> None:
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700)
    check = next(r for r in geometry15.RULES if r.meta.id.endswith("-4.4.1.9")).check
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert "basis" not in result.evidence  # room name and height decided it, no Axiom_KzNorm flag was used
    mixed(space, MultiUseOfficeScope=True)
    result = check(space)
    assert result.evidence["basis"] == common.DECLARED_BASIS
    assert result.evidence["declared_inputs"] == ["MultiUseOfficeScope"]


def test_wrapper_labels_only_declared_pass() -> None:
    fail = CheckResult(CheckStatus.FAIL, "x")
    model, building = _fixture("multifunctional")
    mixed(building, FireLiftCount=1)

    def reads(element):
        declared_bool(element, "FireLiftCount")  # not a bool: read but invalid, so not a used input
        return PASS

    def reads_flag(element):
        declared_bool(element, "Flag")
        return PASS

    mixed(building, Flag=True)
    labelled = common.label_declared(reads_flag, "declared", ("Flag",))(building)
    assert labelled.evidence == {"basis": common.DECLARED_BASIS, "declared_inputs": ["Flag"]}
    assert common.label_declared(reads, "declared", ("FireLiftCount",))(building) is PASS
    assert common.label_declared(reads_flag, "derived", ("Flag",))(building) is PASS
    assert common.label_declared(lambda _: fail, "declared", ("Flag",))(building) is fail


def test_office_label_ignores_unread_key_and_invalid_value() -> None:
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700)
    check = next(r for r in geometry15.RULES if r.meta.id.endswith("-4.4.1.9")).check
    mixed(space, FinishCeilingHeight=2700.0)  # the rule reads Qto_SpaceBaseQuantities, not this key
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert "basis" not in result.evidence
    mixed(space, MultiUseOfficeScope="yes")  # not a bool: rule ignores it
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert "basis" not in result.evidence
    assert "declared_inputs" not in result.evidence


def test_pass_rows_are_counted_but_not_reported_as_findings() -> None:
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700)
    mixed(space, MultiUseOfficeScope=True)
    out = run_norms(model, 42)
    rule_id = "KZ-NORM-3.02-109-2012-4.4.1.9"
    assert out.counts[rule_id] == {"pass": 1}
    assert not [
        f for f in out.findings if f.rule_id == rule_id
    ]  # so the basis label lives on the check result
    entry = next(r for r in NORM_RULES if r.meta.id == rule_id)
    assert entry.check(space).evidence["basis"] == common.DECLARED_BASIS


def _l1_pair(tag_a: str | None, tag_b: str | None, *, storey: bool) -> tuple[object, list[object]]:
    model, building = _fixture("residential")
    parent = _part(building, "IfcBuildingStorey") if storey else building
    windows = []
    for tag in (tag_a, tag_b):
        window = _part(building, "IfcWindow")
        if storey:
            ifcopenshell.api.run("aggregate.unassign_object", model, products=[window])
            ifcopenshell.api.run(
                "spatial.assign_container", model, products=[window], relating_structure=parent
            )
        extra = {"StairwellTag": tag} if tag else {}
        _pset(window, INPUTS, StairL1Window=True, OpenableSashArea=model.createIfcReal(0.65), **extra)
        windows.append(window)
    return model, windows


def test_l1_windows_without_known_storey_are_not_combined() -> None:
    model, _ = _l1_pair("A", "A", storey=False)
    assert counts(model, "home", "4.4.3.3") == {"insufficient_data": 2}  # was one pass, one not_applicable


def test_l1_group_follows_edits_of_the_same_model() -> None:
    model, (first, second) = _l1_pair("A", "A", storey=True)
    check = next(r for r in geometry11.RULES if r.meta.id == "KZ-NORM-3.02-101-2012-4.4.3.3").check
    assert check(first).status == CheckStatus.PASS  # 0.65 + 0.65 on one stairwell
    pset = model.by_id(get_pset(second, INPUTS)["id"])
    ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties={"StairwellTag": "B"})
    assert check(first).status == CheckStatus.FAIL


def _ifc43_door(operation: str, fire_exit: bool | None) -> tuple[object, dict[str, int]]:
    model = ifcopenshell.api.run("project.create_file", version="IFC4X3")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject")
    project.UnitsInContext = model.createIfcUnitAssignment(
        [model.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE")]
    )
    building = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcBuilding")
    _pset(building, "Pset_BuildingCommon", OccupancyType="public")
    door = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcDoor")
    ifcopenshell.api.run("spatial.assign_container", model, products=[door], relating_structure=building)
    door.OperationType = operation
    if fire_exit is not None:
        _pset(door, "Pset_DoorCommon", FireExit=fire_exit)
    return model, counts(model, "evac", "5.2.2")


@pytest.mark.parametrize(
    "operation",
    ["DOUBLE_DOOR_LIFTING_VERTICAL", "LIFTING_HORIZONTAL", "LIFTING_VERTICAL_LEFT", "LIFTING_VERTICAL_RIGHT"],
)
def test_ifc43_lifting_doors_are_blocked(operation: str) -> None:
    assert _ifc43_door(operation, True)[1] == {"fail": 1}
    assert _ifc43_door(operation, None)[1] == {"insufficient_data": 1}
    assert _ifc43_door("SINGLE_SWING_LEFT", True)[1] == {"insufficient_data": 1}


def test_unset_fire_exit_finding_names_the_door_not_room_tags() -> None:
    model, _ = _ifc43_door("SINGLE_SWING_LEFT", None)
    findings = [f for f in run_norms(model, 42).findings if f.rule_id == "KZ-NORM-2.02-01-2023-5.2.2"]
    assert len(findings) == 1
    (finding,) = findings
    assert finding.issue_key == "door:fire_exit_unknown"
    assert "Pset_DoorCommon.FireExit" in finding.message
    assert "тега помещения" not in finding.message and "room_use" not in finding.issue_key


def test_fold_takes_worst_status_and_keeps_every_element_id() -> None:
    meta = next(r for r in NORM_RULES if r.meta.id.endswith("-4.4.1.9")).meta
    use = {"building_use": "multifunctional"}
    soft = CheckResult(CheckStatus.NOT_EVALUATED, "door:fire_exit_unknown", message="soft")
    hard = CheckResult(CheckStatus.INSUFFICIENT_DATA, "door:fire_exit_unknown", message="hard")
    rows = [(SimpleNamespace(GlobalId=f"g{i}"), r, use) for i, r in enumerate((soft, hard, soft))]
    for ordered in (rows, rows[::-1]):
        finding = _fold(1, meta, ordered)
        assert finding.status == CheckStatus.INSUFFICIENT_DATA
        assert "hard" in finding.message
        assert sorted(finding.evidence["element_ids"]) == ["g0", "g1", "g2"]


@pytest.mark.parametrize(("value", "listed"), [(-1, False), (1.5, False), (2, True)])
def test_count_input_is_listed_only_after_count_validation(value: object, listed: bool) -> None:
    model, building = _fixture("multifunctional")
    mixed(building, Chairs=value)

    def check(element):
        geometry10._count(element, "Chairs")
        return PASS

    result = common.label_declared(check, "declared", ("Chairs",))(building)
    assert (result.evidence.get("declared_inputs") == ["Chairs"]) is listed


@pytest.mark.parametrize(
    ("universal", "area", "listed"),
    [(3, 34.0, False), (1, 34.0, False), (1, 32.0, True)],  # 3 chairs: out of bound / not needed / decides
)
def test_dental_universal_chairs_listed_only_within_bound_and_when_used(
    universal: int, area: float, listed: bool
) -> None:
    model, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", area)
    mixed(space, DentalTreatmentRoom=True, DentalChairCount=3, UniversalUnitAdditionalChairs=universal)
    check = next(r for r in NORM_RULES if r.meta.id.endswith("-4.3.6.12.15")).check
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert ("UniversalUnitAdditionalChairs" in result.evidence.get("declared_inputs", [])) is listed
