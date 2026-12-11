"""Check the service's clash detectors against independently labelled IFC geometry."""

import pytest

from axiom.clash import Clash
from axiom.clash.insulation import insulation_of
from axiom.clash.zones import ZoneHit
from tests.fixtures.clash_corpus import DIAGONAL, Box, Case, _case, build_cases, evaluate, score

CASES = build_cases()


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_known_answer_pairs(case: Case) -> None:
    assert set(evaluate(case)) == case.expected


@pytest.mark.parametrize(
    ("name", "depth_m"),
    [
        ("hard-duplicate", 1.0),
        ("hard-duplicate-shifted", 0.998),
        ("hard-duplicate-l-extrusion-tessellation", 0.016),
        ("hard-duplicate-l-shifted", 0.016),
    ],
)
def test_duplicate_hit_reports_overlap_depth_and_reason(name: str, depth_m: float) -> None:
    case = next(case for case in CASES if case.name == name)
    (hit,) = evaluate(case).values()
    assert isinstance(hit, Clash)
    assert hit.depth_m == pytest.approx(depth_m)
    assert hit.reason == "coincident duplicate"


@pytest.mark.parametrize(
    "name",
    [
        "hard-distinct-l-mirror",
        "hard-distinct-l-tee",
        "hard-distinct-l-rotated",
        "hard-round-16-vs-64",
        "hard-round-nested-caps",
        "hard-square-in-round",
    ],
)
def test_distinct_overlapping_solids_are_not_reported_as_duplicates(name: str) -> None:
    case = next(case for case in CASES if case.name == name)
    (hit,) = evaluate(case).values()
    assert isinstance(hit, Clash)
    assert hit.reason != "coincident duplicate"


def test_shifted_thin_solids_with_overlapping_bounds_can_be_disjoint() -> None:
    offset = 0.002 * DIAGONAL[0]
    left = Box(size=(0.001, 1.0, 1.0), x_axis=DIAGONAL)
    right = Box(origin=(offset, offset, 0.0), size=left.size, x_axis=DIAGONAL)
    case = _case("hard-thin-diagonal-gap", left, right, hit=False)
    assert not evaluate(case)


def test_coincident_boxes_can_have_different_face_triangulations() -> None:
    case = _case("hard-duplicate-rotated-cube", Box(), Box(x_axis=(0.0, 1.0, 0.0)), hit=True)
    assert set(evaluate(case)) == case.expected


@pytest.mark.parametrize("case", [case for case in CASES if case.zone_kind], ids=lambda case: case.name)
def test_zone_hit_kind(case: Case) -> None:
    (hit,) = evaluate(case).values()
    assert isinstance(hit, ZoneHit)
    assert hit.kind == case.zone_kind


@pytest.mark.parametrize("case", [case for case in CASES if case.insulation], ids=lambda case: case.name)
def test_insulation_hit_metadata(case: Case) -> None:
    (hit,) = evaluate(case).values()
    assert isinstance(hit, Clash)
    assert (hit.insulation, hit.inflated_by_m) == case.insulation


def test_missing_insulation_is_unknown_even_without_a_hit() -> None:
    case = next(case for case in CASES if case.name == "insulation-unknown-gap")
    (pipe,) = case.b.by_type("IfcPipeSegment")
    assert insulation_of(case.b) == ({}, {pipe.GlobalId})
    assert not evaluate(case)


def test_corpus_precision_and_recall() -> None:
    overall = score((case.expected, set(evaluate(case))) for case in CASES)
    assert overall.cases == 38
    assert overall.precision == overall.recall == 1.0


def test_score_counts_wrong_pairs_and_preserves_model_side() -> None:
    known = {("a1", "b1"), ("a2", "b2")}
    detected = {("a1", "b1"), ("b2", "a2"), ("a3", "b3")}
    measured = score([(known, detected), (set(), set())])
    assert (measured.cases, measured.tp, measured.fp, measured.fn) == (2, 1, 2, 1)
    assert (measured.precision, measured.recall) == (1 / 3, 1 / 2)
