"""W68e: СП РК 3.02-113 4.3.2.11 bed-to-window-wall distance (declared inputs, register-quote threshold)."""

import pytest

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULES
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_audit1222 import mixed

RULE = "KZ-NORM-3.02-113-2014-4.3.2.11"
FLAGS = {"PatientWard": True, "RadiologyWard": False, "BedRowsParallelToWindowWalls": True}


def _run(lengths=None, **flags):
    _, building = _fixture("healthcare")
    space = _part(building, "IfcSpace")
    mixed(space, lengths, **flags)
    return next(r for r in NORM_RULES if r.meta.id == RULE).check(space)


def test_window_wall_distance_below_limit_fails() -> None:
    assert _run({"WindowWallBedDistanceM": 0.8}, **FLAGS).status == CheckStatus.FAIL


def test_window_wall_pass_is_partial_never_a_clause_pass() -> None:
    result = _run({"WindowWallBedDistanceM": 0.9}, **FLAGS)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert "not_checked" in result.evidence


def test_missing_distance_is_insufficient() -> None:
    assert _run(None, **FLAGS).status == CheckStatus.INSUFFICIENT_DATA


def test_invalid_distance_is_insufficient() -> None:
    assert _run({"WindowWallBedDistanceM": -1.0}, **FLAGS).status == CheckStatus.INSUFFICIENT_DATA


@pytest.mark.parametrize("flag", list(FLAGS))
def test_missing_flag_is_insufficient_with_input_name(flag) -> None:
    flags = {k: v for k, v in FLAGS.items() if k != flag}
    result = _run({"WindowWallBedDistanceM": 0.9}, **flags)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert flag in result.expected


@pytest.mark.parametrize("flag", list(FLAGS))
def test_malformed_flag_is_insufficient(flag) -> None:
    result = _run({"WindowWallBedDistanceM": 0.9}, **{**FLAGS, flag: "yes"})
    assert result.status == CheckStatus.INSUFFICIENT_DATA


@pytest.mark.parametrize(
    "flags",
    [
        {"PatientWard": False},
        {"RadiologyWard": True},
        {"BedRowsParallelToWindowWalls": False},
    ],
)
def test_out_of_scope_is_not_applicable(flags) -> None:
    result = _run({"WindowWallBedDistanceM": 0.1}, **{**FLAGS, **flags})
    assert result.status == CheckStatus.NOT_APPLICABLE
