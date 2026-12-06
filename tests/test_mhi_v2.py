"""MHI v2 (credibility plan §2, M1): per-requirement scoring, obligation weights, interval, advisory floor."""

from dataclasses import replace

import pytest

from axiom.score import load_config
from axiom.score.gate import GatePolicy, decide
from axiom.score.mhi import compute_mhi
from axiom.services.standards import spec_obligation
from axiom.standards import resolve

CFG = load_config()


def _mhi(counts, kinds=None):
    return compute_mhi(counts, (), CFG, rule_kinds=kinds or {})


def test_each_requirement_counts_once_whatever_its_element_count() -> None:
    r = _mhi({"MAT-001": {"fail": 5000}, "MAT-002": {"pass": 1}})
    assert r.dimensions["material_completeness"].score == pytest.approx(50.0)


def test_obligation_class_weights_requirements_inside_a_dimension() -> None:
    # all three are normative (3): GEO-002 by its ifc_spec kind, IFC-SCHEMA and bSI-* by prefix
    r = _mhi(
        {"GEO-002": {"fail": 1}, "IFC-SCHEMA": {"pass": 1}, "bSI-PJS001": {"pass": 1}},
        {"GEO-002": "ifc_spec"},
    )
    assert r.dimensions["model_consistency"].score == pytest.approx(100 * 6 / 9)
    p = _mhi(
        {"QTO-001": {"pass": 1}, "MET-001": {"fail": 1}, "IDS:spec": {"pass": 1}},
        {"QTO-001": "project_rule", "MET-001": "project_rule"},
    )
    assert p.dimensions["property_completeness"].score == pytest.approx(50.0)


def test_model_level_rule_is_all_or_nothing() -> None:
    r = _mhi({"IFC-SCHEMA": {"pass": 1, "fail": 3}})
    assert r.dimensions["model_consistency"].score == 0.0


def test_unevaluated_checks_widen_the_interval_instead_of_hiding() -> None:
    r = _mhi({"MAT-001": {"pass": 1, "fail": 1, "not_evaluated": 2}})
    assert r.score == pytest.approx(50.0)
    assert (r.score_low, r.score_high) == (pytest.approx(25.0), pytest.approx(75.0))


def test_dimension_with_only_unevaluated_checks_counts_in_the_bounds() -> None:
    r = _mhi({"MAT-001": {"pass": 2}, "CLS-001": {"error": 4}})
    assert r.score == pytest.approx(100.0)  # nothing evaluated in classification: weight redistributed
    assert r.score_high == pytest.approx(100.0)
    assert r.score_low == pytest.approx(100 * 0.15 / 0.20)  # classification (0.05) counts as 0


def test_score_below_floor_is_a_comment_not_a_rejection() -> None:
    complete = {"unresolved_rule_ids": []}
    out = decide(
        40.0, [], waived=set(), ids_checked=True, coverage=100.0, policy=GatePolicy(), completeness=complete
    )
    assert out["decision"] == "accepted_with_comments"
    assert {"code": "score_below_minimum", "score": 40.0, "minimum": 80.0} in out["reasons"]


def test_a_failed_normative_rule_outweighs_a_passed_guidance_rule() -> None:
    r = _mhi(
        {"GEO-002": {"fail": 1}, "ISO19650-NAME": {"pass": 1}},
        {"GEO-002": "ifc_spec", "ISO19650-NAME": "project_rule"},
    )
    assert r.dimensions["model_consistency"].score == pytest.approx(25.0)


def test_stated_obligation_from_pack_metadata_overrides_the_ids_default() -> None:
    # D-61: two IDS specs, one failed; equal weight -> 50, a stated normative 3 on the failed one -> 25
    counts = {"IDS:A": {"pass": 1}, "IDS:B": {"fail": 1}}
    assert _mhi(counts).dimensions["ids_compliance"].score == pytest.approx(50.0)
    stated = compute_mhi(counts, (), CFG, rule_obligations={"IDS:B": 3})
    assert stated.dimensions["ids_compliance"].score == pytest.approx(100 * 2 / 5)


def test_pack_obligation_is_normative_only_for_verified_requirement_in_verified_pack() -> None:
    pack = resolve("KZ", "building", "design")[0]
    spec = {"requirement": "verified", "clause": "7.7"}
    assert pack.status == "draft" and spec_obligation(pack, spec) is None  # draft mapping keeps IDS 2
    verified = replace(pack, status="verified")
    assert spec_obligation(verified, spec) == 3
    assert spec_obligation(verified, {"requirement": "customer_choice"}) is None
