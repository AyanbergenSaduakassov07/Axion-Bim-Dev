"""Review regressions: bounded validators and incomplete evidence cannot imply resolution."""

import time
from types import SimpleNamespace

from axiom.conformance import Assertion, ConformanceResult, validate_file
from axiom.extract import extract
from axiom.findings import CheckStatus
from axiom.quantities.plausibility import VOLUME_NAMES, run_qto_002
from axiom.revision import classify
from axiom.rules.engine import CheckResult, Rule, builtin_rules, run_rules
from axiom.schema_check import META, _results
from axiom.score.completeness import rule_completeness
from axiom.services.comparisons import _evaluated


def test_daemonic_validator_honors_its_own_timeout(ifc_path, monkeypatch):
    monkeypatch.setattr(
        "axiom.conformance.multiprocessing.current_process", lambda: SimpleNamespace(daemon=True)
    )
    started = time.perf_counter()
    result = validate_file(ifc_path("clean"), timeout_s=0.001)
    assert result.status == "error"
    assert "time limit" in result.error
    assert time.perf_counter() - started < 2
    assert result.layers_checked == ()


def test_truncated_schema_evidence_prevents_false_resolution(ifc_path):
    snap = extract(ifc_path("clean"))
    visible, hidden = snap.elements[:2]
    result = ConformanceResult(
        "validator",
        "v",
        "sha",
        "IFC4",
        "completed",
        (Assertion("R", "schema", visible.step_id, visible.global_id, "bad"),),
        2,
        {},
        ("schema",),
        (),
    )
    base_result = ConformanceResult(
        "validator",
        "v",
        "sha",
        "IFC4",
        "completed",
        (Assertion("R", "schema", hidden.step_id, hidden.global_id, "bad"),),
        1,
        {},
        ("schema",),
        (),
    )
    base = run_rules(snap, 1, [Rule(META, lambda _: _results(base_result))])
    head = run_rules(snap, 1, [Rule(META, lambda _: _results(result))])
    assert not rule_completeness(head.counts, [META.id])["complete"]
    events = classify(
        head.findings, [base.findings], evaluated=(_evaluated(base.counts), _evaluated(head.counts))
    )
    assert next(e for e in events if e.global_id == hidden.global_id).event == "uncertain"


def test_lost_geometry_is_insufficient_and_cannot_resolve_an_issue(ifc_path):
    snap = extract(ifc_path("clean"))
    elements = [e for e in snap.elements if any(q.name in VOLUME_NAMES for q in e.quantities)][:2]
    snap = snap.model_copy(update={"elements": tuple(elements)})
    volumes = {
        e.step_id: next(q.si_value for n in VOLUME_NAMES for q in e.quantities if q.name == n)
        for e in elements
    }
    target = elements[0]
    base = run_qto_002(snap, {**volumes, target.step_id: volumes[target.step_id] / 20}, 1)  # beyond x10
    head = run_qto_002(snap, {k: v for k, v in volumes.items() if k != target.step_id}, 1)
    assert head.counts["QTO-002"] == {"insufficient_data": 1, "pass": 1}
    assert head.findings[0].evidence["missing_inputs"] == ["geometry volume"]
    events = classify(
        head.findings, [base.findings], evaluated=(_evaluated(base.counts), _evaluated(head.counts))
    )
    assert next(e for e in events if e.global_id == target.global_id).event == "uncertain"


def test_skipped_check_keeps_its_element_and_reason(ifc_path):
    rule = builtin_rules()[0]
    out = run_rules(
        extract(ifc_path("clean")),
        1,
        [
            Rule(
                rule.meta,
                lambda _el, _ctx: CheckResult(
                    CheckStatus.NOT_EVALUATED, "skip", message="explicitly disabled"
                ),
            )
        ],
    )
    assert out.findings
    assert all(f.status == "not_evaluated" and f.message == "explicitly disabled" for f in out.findings)
