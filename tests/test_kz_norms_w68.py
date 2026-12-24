"""W68 norm items: egress door scope and operations, declared-basis label, register basis wiring."""

import pytest

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS
from axiom.rules.kz_norms import NORM_RULES, common, geometry11, geometry15
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import _exit_door, counts, mixed


def test_exit_door_blocked_operations() -> None:
    assert _exit_door("DOUBLE_DOOR_SLIDING", True) == {"fail": 1}


@pytest.mark.parametrize(
    "operation", ["DOUBLE_DOOR_SLIDING", "LIFTING_VERTICAL_LEFT", "LIFTING_HORIZONTAL", "REVOLVING_VERTICAL"]
)
def test_blocked_operation_names_cover_ifc4_spellings(operation: str) -> None:
    # the IFC2X3 test fixture cannot hold IFC4-only enum values, so check the prefix table directly
    assert operation.startswith(geometry15.BLOCKED_OPERATIONS)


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
    assert len(declared) == 188 and all(hasattr(r.check, "__wrapped__") for r in declared)


def test_declared_pass_carries_basis_label_for_geometry_rules() -> None:
    model, building = _fixture("multifunctional")
    space = _part(building, "IfcSpace", "Офис")
    _quantity(space, "Qto_SpaceBaseQuantities", "FinishCeilingHeight", 2700)
    check = next(r for r in geometry15.RULES if r.meta.id.endswith("-4.4.1.9")).check
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert result.evidence["basis"] == common.DECLARED_BASIS
    mixed(space, MultiUseOfficeScope=False)
    assert "basis" not in check(space).evidence  # only a PASS is labelled


def test_wrapper_labels_only_declared_pass() -> None:
    fail = CheckResult(CheckStatus.FAIL, "x")
    assert common.label_declared(lambda _: PASS, "declared")(None).evidence["basis"] == common.DECLARED_BASIS
    assert common.label_declared(lambda _: PASS, "derived")(None) is PASS
    assert common.label_declared(lambda _: fail, "declared")(None) is fail


def test_l1_window_groups_are_built_once_per_model() -> None:
    model, building = _fixture("residential")
    for _ in range(5):
        mixed(_part(building, "IfcWindow"), StairL1Window=True, OpenableSashArea=0.5)
    geometry11._l1_groups.cache_clear()
    counts(model, "home", "4.4.3.3")
    info = geometry11._l1_groups.cache_info()
    assert info.misses == 1 and info.hits == 4
