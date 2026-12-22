"""P15 Task 3: the gate, certificates and comparisons respect completeness, not only the score."""

from sqlalchemy import update

from axiom.certificate import verify
from axiom.findings import Finding
from axiom.repo import browse as repo
from axiom.repo.tables import audit_runs
from axiom.revision import classify
from axiom.score.gate import GatePolicy, decide
from axiom.services import audits, certificates, gate
from tests.test_missing_inputs import audit_env  # noqa: F401 - fixture

POLICY = GatePolicy(min_score=80.0, block_severity="high", require_ids=True)
COMPLETE = {"complete": True, "unresolved_rule_ids": []}


def _incomplete(*rule_ids: str) -> dict:
    return {"complete": False, "unresolved_rule_ids": sorted(rule_ids)}


def _decide(findings=(), *, waived=frozenset(), completeness=COMPLETE, ids_checked=True, score=100.0):
    return decide(score, list(findings), waived=set(waived), ids_checked=ids_checked, coverage=100.0,
                  policy=POLICY, completeness=completeness)  # fmt: skip


# --- gate --------------------------------------------------------------------------------------------


def test_complete_clean_audit_is_accepted():
    assert _decide()["decision"] == "accepted"


def test_perfect_score_with_an_unresolved_required_check_is_undecided():
    g = _decide(completeness=_incomplete("IFC-SCHEMA", "SPA-002"))
    assert g["decision"] == "undecided"
    assert {"code": "required_checks_incomplete", "n": 2, "rule_ids": ["IFC-SCHEMA", "SPA-002"]} in g[
        "reasons"
    ]


def test_legacy_audit_without_completeness_needs_a_rerun():
    g = _decide(completeness=None)
    assert g["decision"] == "undecided" and {"code": "rerun_required"} in g["reasons"]


def test_a_waiver_cannot_waive_an_absent_evaluation():
    g = _decide([("high", "insufficient_data", "k1")], waived={"k1"}, completeness=_incomplete("SPA-002"))
    assert g["decision"] == "undecided"


def test_a_blocking_fail_still_rejects_alongside_incomplete_peers():
    g = _decide([("high", "fail", "k1")], completeness=_incomplete("SPA-002"))
    assert g["decision"] == "rejected"
    assert {r["code"] for r in g["reasons"]} >= {"blocking_findings", "required_checks_incomplete"}


def test_an_ids_hash_alone_is_not_evidence_of_checked_requirements():
    assert _decide(ids_checked=False)["decision"] == "undecided"


# --- services ----------------------------------------------------------------------------------------


def _gate(engine, audit_run_id):
    return gate.audit_gate(engine, audit_run_id)


def test_service_gate_reads_frozen_completeness(audit_env):  # noqa: F811
    engine, rev, files = audit_env
    complete = audits.run_audit(engine, rev, files_dir=files).audit_run_id
    missing = audits.run_audit(engine, rev).audit_run_id  # no IFC file: IFC-SCHEMA not evaluated
    with engine.connect() as conn:
        pid = repo.get_model(conn, repo.get_revision(conn, rev).model_id).project_id
    gate.set_policy(engine, pid, GatePolicy(min_score=0.0, block_severity="critical", require_ids=False))
    assert _gate(engine, complete)["decision"].startswith("accepted")
    g = _gate(engine, missing)
    assert g["decision"] == "undecided"
    assert next(r for r in g["reasons"] if r["code"] == "required_checks_incomplete")["rule_ids"] == [
        "IFC-SCHEMA"
    ]


def test_service_gate_on_a_legacy_audit_requires_a_rerun(audit_env):  # noqa: F811
    engine, rev, files = audit_env
    aid = audits.run_audit(engine, rev, files_dir=files).audit_run_id
    summary = audits.load_audit_summary(engine, aid)
    with engine.begin() as conn:
        legacy = {k: v for k, v in summary.items() if k != "completeness"}
        conn.execute(update(audit_runs).where(audit_runs.c.id == aid).values(summary_json=legacy))
    assert {"code": "rerun_required"} in _gate(engine, aid)["reasons"]


def test_certificate_freezes_completeness_and_the_manifest_hash(audit_env):  # noqa: F811
    engine, rev, files = audit_env
    aid = audits.run_audit(engine, rev, files_dir=files).audit_run_id
    gate.set_policy(engine, 1, GatePolicy(require_ids=False))  # an undecided gate cannot be certified
    cert = certificates.issue(engine, aid, "tester")
    p = cert["payload"]
    summary = audits.load_audit_summary(engine, aid)
    assert p["completeness"] == summary["completeness"]
    assert p["evidence_manifest_sha256"] == summary["evidence_manifest"]["sha256"]
    assert cert["valid"] and not verify({**p, "completeness": None}, cert["sha256"])


def test_old_certificate_payload_without_completeness_still_verifies():
    from axiom.certificate import digest  # noqa: PLC0415

    old = {"decision": "accepted", "score": 90.0, "issued_by": "x"}
    assert verify(old, digest(old))


# --- comparisons -------------------------------------------------------------------------------------


def _f(key: str, status: str = "fail", gid: str | None = "g1", rule: str = "R", issue: str = "i") -> Finding:
    return Finding(
        identity_key=key, rule_id=rule, rule_version="1", status=status, severity="high",
        category="material", dimension="material", issue_key=issue, global_id=gid, step_id=1,
        ifc_class="IfcWall", element_name="W",
        expected=None, actual="x", message="m", evidence={},
    )  # fmt: skip


def test_fail_that_turns_into_missing_input_is_uncertain_not_resolved():
    (e,) = classify([_f("k2", "insufficient_data", issue="j")], [[_f("k1")]])
    assert (e.event, e.identity_key, e.note) == ("uncertain", "k1", "rule_unresolved_in_head")


def test_model_level_error_makes_every_disappeared_finding_of_that_rule_uncertain():
    (e,) = classify([_f("k9", "error", gid=None, issue="e")], [[_f("k1")]])
    assert (e.event, e.note) == ("uncertain", "rule_unresolved_in_head")


def test_fail_after_missing_input_is_uncertain_not_new():
    (e,) = classify([_f("k1")], [[_f("k2", "not_evaluated", issue="j")]])
    assert (e.event, e.note) == ("uncertain", "rule_unresolved_in_base")


def test_proven_pass_still_resolves():
    (e,) = classify([], [[_f("k1")]], evaluated=({"R"}, {"R"}))
    assert e.event == "resolved"


def test_unresolved_rows_produce_no_events_of_their_own():
    assert classify([_f("k2", "insufficient_data")], [[_f("k2", "insufficient_data")]]) == ()


def test_fail_whose_element_became_not_evaluated_is_uncertain_not_resolved():
    # not_evaluated rows are counted but never stored, so only the head counts reveal them
    (e,) = classify([], [[_f("k1")]], evaluated=({"R"}, {"R"}), partial=(set(), {"R"}))
    assert (e.event, e.note) == ("uncertain", "rule_partially_unresolved_in_head")


def test_new_fail_under_a_rule_partly_not_evaluated_in_base_is_uncertain():
    (e,) = classify([_f("k1")], [[]], evaluated=({"R"}, {"R"}), partial=({"R"}, set()))
    assert (e.event, e.note) == ("uncertain", "rule_partially_unresolved_in_base")


def test_service_passes_not_evaluated_counts_as_partial():
    from axiom.services.comparisons import _partial  # noqa: PLC0415

    assert _partial({"R": {"pass": 3, "not_evaluated": 1}, "S": {"pass": 2}}) == {"R"}


def test_incomplete_reason_explains_what_is_missing_without_changing_the_decision(audit_env):  # noqa: F811
    engine, rev, _ = audit_env
    aid = audits.run_audit(engine, rev).audit_run_id  # no IFC file: IFC-SCHEMA not evaluated
    g = _gate(engine, aid)
    reason = next(r for r in g["reasons"] if r["code"] == "required_checks_incomplete")
    assert reason["missing"] == [{"rule_id": "IFC-SCHEMA", "outcome": "not_evaluated", "elements": 0}]
    assert g["decision"] == "undecided"


def test_missing_hints_count_elements_and_report_truncation():
    def f(rule, gid, evidence=None):
        return Finding(
            identity_key=f"{rule}{gid}", rule_id=rule, rule_version="1", status="insufficient_data",
            severity="medium", category="geometry", dimension="d", issue_key="i", global_id=gid,
            step_id=None, ifc_class=None, element_name=None, expected=None, actual=None,
            message="m", evidence=evidence or {},
        )  # fmt: skip

    stored = [f("QTO-002", "a"), f("QTO-002", "b"),
              f("IFC-SCHEMA", None, {"assertions_total": 900, "assertions_retained": 500})]  # fmt: skip
    completeness = {"reasons": [{"rule_id": "QTO-002", "code": "insufficient_data", "n": 2},
                                {"rule_id": "IFC-SCHEMA", "code": "insufficient_data", "n": 1}]}  # fmt: skip
    assert gate._missing_hints(completeness, stored) == [
        {"rule_id": "QTO-002", "outcome": "insufficient_data", "elements": 2},
        {"rule_id": "IFC-SCHEMA", "outcome": "insufficient_data", "elements": 0, "truncated_at": 500},
    ]
