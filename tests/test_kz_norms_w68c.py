"""W68c: properties9 numbers use the shared domain check (storey count: whole number >= 1)."""

import pytest

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULES
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_audit1222 import mixed


def _stairwell(storeys):
    _, building = _fixture("residential")
    space = _part(building, "IfcSpace")
    mixed(space, Stairwell=True, BuildingStoreyCount=storeys, StairwellTypeNumber=1)
    check = next(r for r in NORM_RULES if r.meta.id.endswith("3.02-101-2012-4.2.27")).check
    return check(space)


def test_valid_storey_count_passes() -> None:
    result = _stairwell(12)
    assert result.status == CheckStatus.PASS


@pytest.mark.parametrize("bad", [8.5, 0, -3])
def test_invalid_storey_count_is_insufficient(bad) -> None:
    result = _stairwell(bad)
    assert result.status == CheckStatus.INSUFFICIENT_DATA
    assert "invalid" in result.message and "BuildingStoreyCount" in result.message
    assert "BuildingStoreyCount" not in result.evidence.get("declared_inputs", [])
