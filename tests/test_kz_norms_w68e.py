"""W68e: СП РК 3.02-113 4.3.2.11 ward bed clearances (declared lengths, register-quote thresholds)."""

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULES
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_audit1222 import mixed

RULE = "KZ-NORM-3.02-113-2014-4.3.2.11"
OK = {"WindowWallBedDistanceM": 0.9, "BedEndDistanceM": 1.2}
IN_SCOPE = {"WardBedClearanceScope": True}


def _run(lengths, **flags):
    _, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    mixed(space, lengths, **flags)
    return next(r for r in NORM_RULES if r.meta.id == RULE).check(space)


def test_other_ward_passes_at_limits() -> None:
    result = _run(OK, **IN_SCOPE, RehabilitationWard=False)
    assert result.status == CheckStatus.PASS
    assert {"WindowWallBedDistanceM", "BedEndDistanceM"} <= set(result.evidence["declared_inputs"])


def test_rehab_ward_needs_1_6() -> None:
    assert _run(OK, **IN_SCOPE, RehabilitationWard=True).status == CheckStatus.FAIL
    good = {**OK, "BedEndDistanceM": 1.6}
    assert _run(good, **IN_SCOPE, RehabilitationWard=True).status == CheckStatus.PASS


def test_window_wall_distance_fails_below_0_9() -> None:
    low = {**OK, "WindowWallBedDistanceM": 0.8}
    assert _run(low, **IN_SCOPE, RehabilitationWard=False).status == CheckStatus.FAIL


def test_missing_input_is_insufficient() -> None:
    result = _run({"WindowWallBedDistanceM": 0.9}, **IN_SCOPE, RehabilitationWard=False)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    # 1.4 m meets the 1.2 m limit but not 1.6 m, so the undeclared ward kind decides
    undecided = _run({**OK, "BedEndDistanceM": 1.4}, **IN_SCOPE)
    assert undecided.status == CheckStatus.INSUFFICIENT_DATA


def test_invalid_length_is_insufficient() -> None:
    result = _run({**OK, "BedEndDistanceM": -1.0}, **IN_SCOPE, RehabilitationWard=False)
    assert result.status == CheckStatus.INSUFFICIENT_DATA


def test_out_of_scope_ward_is_not_applicable() -> None:
    assert _run(OK, WardBedClearanceScope=False).status == CheckStatus.NOT_APPLICABLE
