"""Check the service's clash detectors against independently labelled IFC geometry."""

import pytest

from axiom.clash import Clash
from axiom.clash.insulation import insulation_of
from axiom.clash.zones import ZoneHit
from tests.fixtures.clash_corpus import Case, build_cases, evaluate, score

CASES = build_cases()
KNOWN_FAILURES = {
    "hard-duplicate": "IfcOpenShell's triangle BVH does not report penetration for coincident solids",
}


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(case, marks=pytest.mark.xfail(reason=KNOWN_FAILURES[case.name], strict=True))
        if case.name in KNOWN_FAILURES
        else case
        for case in CASES
    ],
    ids=lambda case: case.name,
)
def test_known_answer_pairs(case: Case) -> None:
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
    # The report includes the strict xfail in its overall metrics.
    overall = score((case.expected, set(evaluate(case))) for case in CASES if case.name not in KNOWN_FAILURES)
    assert overall.precision == overall.recall == 1.0


def test_score_counts_wrong_pairs_and_preserves_model_side() -> None:
    known = {("a1", "b1"), ("a2", "b2")}
    detected = {("a1", "b1"), ("b2", "a2"), ("a3", "b3")}
    measured = score([(known, detected), (set(), set())])
    assert (measured.cases, measured.tp, measured.fp, measured.fn) == (2, 1, 2, 1)
    assert (measured.precision, measured.recall) == (1 / 3, 1 / 2)
