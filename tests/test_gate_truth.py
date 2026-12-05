"""Owner decision 2026-11-30: a project_rule / heuristic fail comments, never rejects."""

from axiom.findings import Finding
from axiom.score.gate import GatePolicy, advisory_keys, decide

POLICY = GatePolicy()
COMPLETE = {"unresolved_rule_ids": []}


def _decide(findings, *, advisory=frozenset(), score=100.0, ids_checked=True):
    return decide(score, findings, waived=set(), ids_checked=ids_checked, coverage=100.0, policy=POLICY,
                  completeness=COMPLETE, advisory=set(advisory))  # fmt: skip


def _fail(rule_id: str, key: str, status: str = "fail") -> Finding:
    return Finding(
        identity_key=key, rule_id=rule_id, rule_version="1", status=status, severity="critical",
        category="metadata", dimension="d", issue_key="i", global_id="g", step_id=None, ifc_class=None,
        element_name=None, expected=None, actual=None, message="m", evidence={},
    )  # fmt: skip


def test_advisory_critical_fail_is_a_comment_not_a_rejection():
    g = _decide([("critical", "fail", "k1")], advisory={"k1"})
    assert g["decision"] == "accepted_with_comments"
    assert not any(r["code"] == "blocking_findings" for r in g["reasons"])
    assert {"code": "open_findings", "n": 1} in g["reasons"]


def test_blocking_fail_still_rejects_next_to_an_advisory_one():
    g = _decide([("critical", "fail", "k1"), ("critical", "fail", "k2")], advisory={"k1"})
    assert g["decision"] == "rejected"
    assert {"code": "blocking_findings", "n": 1} in g["reasons"]


def test_score_floor_never_rejects_with_only_advisory_findings():  # D-60
    g = _decide([("critical", "fail", "k1")], advisory={"k1"}, score=79.9)
    assert g["decision"] == "accepted_with_comments"
    assert any(r["code"] == "score_below_minimum" for r in g["reasons"])


def test_advisory_keys_picks_only_project_rule_and_heuristic_fails():
    kinds = {"MET-001": "project_rule", "QTO-003": "heuristic", "GEO-002": "ifc_spec",
             "IDS:a": "ids", "X-1": "unknown"}  # fmt: skip
    found = [_fail("MET-001", "a"), _fail("QTO-003", "b"), _fail("GEO-002", "c"), _fail("IDS:a", "d"),
             _fail("X-1", "e"), _fail("NOPE", "f"), _fail("MET-001", "g", status="warning")]  # fmt: skip
    assert advisory_keys(found, kinds) == {"a", "b"}
