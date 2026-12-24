"""W68b: an invalid declared number is never a PASS and never listed as a declared input."""

import pytest

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULES, geometry10
from tests.test_kz_norms import _fixture, _part
from tests.test_kz_norms_audit1222 import mixed

# (rule suffix, use, ifc class, valid scope, key, valid value, invalid values)
CASES = (
    (
        "3.02-101-2012-4.2.26",
        "residential",
        "IfcBuildingStorey",
        {"GalleryCorridorStorey": True, "ApartmentAreaOnStorey": 500.0, "Type1StairExitCount": 2},
        "BuildingStoreyCount",
        8,
        (8.5, 0, -3),
    ),
    (
        "3.02-113-2014-4.2.7",
        "healthcare",
        "IfcBuildingStorey",
        {
            "BasementWindowedStorey": True,
            "BasementWindowSizeAsRequired": True,
            "BasementWindowWells": True,
            "BasementWindowCount": 5,
        },
        "BasementArea",
        400.0,
        (-500.0, 0.0),
    ),
    (
        "3.02-110-2012-4.4.4.19",
        "preschool",
        "IfcSpace",
        {"PreschoolMainRoom": True, "GroupRoom": True, "DaylightNonUniformity": 3.0},
        "OpenableWindowPercent",
        60.0,
        (110.0, -5.0),
    ),
)


def _run(case, value):
    suffix, use, ifc_class, scope, key, good, _ = case
    _, building = _fixture(use)
    element = building if ifc_class == "IfcBuilding" else _part(building, ifc_class)
    mixed(element, **scope, **{key: good if value is None else value})
    check = next(r for r in NORM_RULES if r.meta.id == f"KZ-NORM-{suffix}").check
    return check(element)


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_valid_value_passes(case) -> None:
    result = _run(case, None)
    assert result.status == CheckStatus.PASS
    assert case[4] in result.evidence["declared_inputs"]


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_invalid_value_is_insufficient_with_reason(case) -> None:
    for bad in case[6]:
        result = _run(case, bad)
        assert result.status == CheckStatus.INSUFFICIENT_DATA, bad
        assert "invalid" in result.message and case[4] in result.message
        assert case[4] not in result.evidence.get("declared_inputs", [])


def test_invalid_roof_light_not_listed_when_shaft_passes() -> None:
    _, building = _fixture("residential")
    space = _part(building, "IfcSpace")
    mixed(space, StairwellL2=True, RoofLightArea=-1.0, ShaftArea=2.0)
    check = next(r for r in NORM_RULES if r.meta.id.endswith("-4.4.3.7")).check
    result = check(space)
    assert result.status == CheckStatus.PASS
    assert "RoofLightArea" not in result.evidence.get("declared_inputs", [])


def test_integer_valued_real_storey_count_is_valid() -> None:
    assert _run(CASES[0], 8.0).status == CheckStatus.PASS


@pytest.mark.parametrize(
    ("key", "value", "expected"), [("OpenableSashArea", 0.0, 0.0), ("OpenableSashArea", -0.1, None)]
)
def test_zero_area_valid_negative_invalid(key: str, value: float, expected: float | None) -> None:
    _, building = _fixture("residential")
    space = _part(building, "IfcSpace")
    mixed(space, **{key: value})
    assert geometry10._number(space, key)[0] == expected
