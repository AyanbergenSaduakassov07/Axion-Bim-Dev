"""MHI 2026.11-4: warnings dilute a dimension; applicability and entity coverage are reported."""

from types import SimpleNamespace as R

import pytest

from axiom.score import ScoringConfig, compute_mhi, load_config
from axiom.score.mhi import class_scoped_rules

SCOPED = frozenset({"GEO-001"})
CFG = ScoringConfig(
    version="t",
    weights={"geometry": 0.5, "classification": 0.5},
    rules={"GEO-001": "geometry", "CLS-*": "classification"},
)


def test_config_version_bumped():
    assert load_config().version == "2026.12-12"


def test_warnings_count_in_the_denominator():
    r = compute_mhi(
        {"GEO-001": {"pass": 3, "warning": 1}, "CLS-001": {"pass": 1}},
        (),
        CFG,
        model_elements=4,
        class_scoped=SCOPED,
    )
    assert r.dimensions["geometry"].score == pytest.approx(75.0)


def test_warnings_only_dimension_scores_zero_not_redistributed():
    r = compute_mhi(
        {"GEO-001": {"pass": 2}, "CLS-001": {"warning": 2}}, (), CFG, model_elements=2, class_scoped=SCOPED
    )
    assert r.dimensions["classification"].score == 0.0
    assert r.dimensions["classification"].effective_weight == 0.5
    assert r.score == pytest.approx(50.0)
    assert not any("redistributed" in n for n in r.notes)


def test_applicability_and_entity_coverage_exclude_not_applicable():
    counts = {"GEO-001": {"pass": 6, "not_applicable": 4}, "CLS-001": {"pass": 2, "fail": 1}}
    r = compute_mhi(counts, (), CFG, model_elements=20, class_scoped=SCOPED)
    assert (r.dimensions["geometry"].applicable_elements, r.dimensions["geometry"].model_elements) == (6, 20)
    assert r.dimensions["classification"].applicable_elements == 3
    assert r.entity_coverage == pytest.approx(30.0)  # widest rule: 6 of 20 elements
    assert r.label == "partial"


def test_full_coverage_has_no_partial_label():
    r = compute_mhi(
        {"GEO-001": {"pass": 10}, "CLS-001": {"pass": 5}}, (), CFG, model_elements=10, class_scoped=SCOPED
    )
    assert r.entity_coverage == 100.0 and r.label is None


def test_exactly_half_is_not_partial_and_below_half_is():
    half = compute_mhi({"GEO-001": {"pass": 5}}, (), CFG, model_elements=10, class_scoped=SCOPED)
    assert half.entity_coverage == 50.0 and half.label is None
    low = compute_mhi({"GEO-001": {"pass": 4}}, (), CFG, model_elements=10, class_scoped=SCOPED)
    assert low.label == "partial"


def test_rule_count_above_model_size_is_capped():
    r = compute_mhi({"GEO-001": {"pass": 30}}, (), CFG, model_elements=10, class_scoped=SCOPED)
    assert r.entity_coverage == 100.0


def test_unknown_model_size_gives_no_coverage_and_no_label():
    r = compute_mhi({"GEO-001": {"pass": 3}}, (), CFG)
    assert r.entity_coverage is None and r.label is None


def test_only_class_scoped_rules_count_toward_entity_coverage():
    counts = {"GEO-001": {"pass": 2}, "CLS-001": {"pass": 10}}  # CLS-001 is a catch-all: ignored
    r = compute_mhi(counts, (), CFG, model_elements=10, class_scoped=SCOPED)
    assert r.entity_coverage == 20.0 and r.label == "partial"


def test_no_class_scoped_rule_ran_gives_no_coverage():
    r = compute_mhi({"CLS-001": {"pass": 10}}, (), CFG, model_elements=10, class_scoped=SCOPED)
    assert r.entity_coverage is None and r.label is None


def test_class_scoped_rules_exclude_catch_all_and_model_wide():
    rules = [
        R(id="A", applies_to=("IfcBeam",)),
        R(id="B", applies_to=("IfcElement",)),
        R(id="C", applies_to=()),
    ]
    assert class_scoped_rules(rules) == {"A"}


def test_intentionally_unscored_rule_has_no_note_but_other_unmapped_rule_does():
    r = compute_mhi({"bSI-RFT000": {"pass": 1}, "ZZZ-001": {"pass": 1}}, (), CFG, model_elements=2)
    assert "rule ZZZ-001 is not mapped to a dimension; not scored" in r.notes
    assert not any("bSI-RFT000" in n for n in r.notes)
