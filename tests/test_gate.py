"""Acceptance gate (D-36): one accept/reject decision per delivery, from blocking findings and a threshold."""

from axiom.score.gate import MIN_COVERAGE, GatePolicy, decide, ids_evaluated
from tests.test_api import IDS, V1, _model, _upload, _wait, client  # noqa: F401 - client is a fixture

COMPLETE = {"complete": True, "unresolved_rule_ids": []}
POLICY = GatePolicy(min_score=80.0, block_severity="high", require_ids=True)
F = [("high", "fail", "k1"), ("low", "fail", "k2"), ("medium", "warning", "k3"), ("high", "pass", "k4")]


def _codes(g: dict) -> list[str]:
    return [r["code"] for r in g["reasons"]]


def test_blocking_finding_rejects_and_a_waiver_lifts_it():
    g = decide(90.0, F, waived=set(), ids_checked=True, coverage=100.0, policy=POLICY, completeness=COMPLETE)
    assert g["decision"] == "rejected" and g["reasons"][0] == {"code": "blocking_findings", "n": 1}
    g = decide(90.0, F, waived={"k1"}, ids_checked=True, coverage=100.0, policy=POLICY, completeness=COMPLETE)
    assert g["decision"] == "accepted_with_comments"
    assert {"code": "open_findings", "n": 2} in g["reasons"] and {"code": "waived", "n": 1} in g["reasons"]


def test_score_below_minimum_is_an_advisory_comment():  # D-60
    g = decide(79.9, [], waived=set(), ids_checked=True, coverage=100.0, policy=POLICY, completeness=COMPLETE)
    assert g["decision"] == "accepted_with_comments"
    assert g["reasons"] == [{"code": "score_below_minimum", "score": 79.9, "minimum": 80.0}]


def test_never_accepted_when_the_requirements_or_the_score_were_not_evaluated():
    assert (
        decide(
            95.0, [], waived=set(), ids_checked=False, coverage=100.0, policy=POLICY, completeness=COMPLETE
        )["decision"]
        == "undecided"
    )
    assert _codes(
        decide(None, [], waived=set(), ids_checked=True, coverage=100.0, policy=POLICY, completeness=COMPLETE)
    ) == ["score_not_evaluated"]
    relaxed = GatePolicy(min_score=80.0, block_severity="high", require_ids=False)
    assert (
        decide(
            95.0, [], waived=set(), ids_checked=False, coverage=100.0, policy=relaxed, completeness=COMPLETE
        )["decision"]
        == "accepted"
    )


def test_never_accepted_when_too_little_was_evaluated():
    g = decide(100.0, [], waived=set(), ids_checked=True, coverage=5.0, policy=POLICY, completeness=COMPLETE)
    assert g["decision"] == "undecided"
    assert g["reasons"] == [{"code": "coverage_below_minimum", "coverage": 5.0, "minimum": MIN_COVERAGE}]
    assert (
        decide(
            100.0, [], waived=set(), ids_checked=True, coverage=None, policy=POLICY, completeness=COMPLETE
        )["decision"]
        == "undecided"
    )


def test_requirements_count_as_checked_only_when_a_specification_was_evaluated():
    assert not ids_evaluated({"GEO-001": {"pass": 3}})
    assert not ids_evaluated({"IDS:a": {"not_applicable": 1}, "IDS:b": {"not_evaluated": 2}})
    assert ids_evaluated({"IDS:a": {"not_applicable": 1}, "IDS:b": {"fail": 1}})


def test_gate_endpoint_follows_policy_and_waivers(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    pid = c.get(f"{V1}/models/{mid}").json()["project_id"]
    assert c.get(f"{V1}/projects/{pid}/gate-policy").json() == {
        "min_score": 80.0,
        "block_severity": "critical",
        "require_ids": True,
    }
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]  # no IDS: 2 x MAT-001 (high), MHI > 80
    assert c.get(f"{V1}/audits/{aid}/gate").json()["decision"] == "undecided"

    policy = {"min_score": 50, "block_severity": "high", "require_ids": False}
    assert c.put(f"{V1}/projects/{pid}/gate-policy", json=policy).status_code == 200
    g = c.get(f"{V1}/audits/{aid}/gate").json()
    # MAT-001 is a project_rule: guidance, never a rejection (owner decision 2026-11-30)
    assert g["decision"] == "accepted_with_comments" and {"code": "open_findings", "n": 2} in g["reasons"]
    assert not any(r["code"] == "blocking_findings" for r in g["reasons"])

    keys = [f["identity_key"] for f in c.get(f"{V1}/audits/{aid}/findings").json()]
    c.put(f"{V1}/models/{mid}/issues", json={"identity_keys": keys, "state": "accepted"})
    assert c.get(f"{V1}/audits/{aid}/gate").json()["decision"] == "accepted_with_comments"
    assert [r["decision"] for r in c.get(f"{V1}/models/{mid}/revisions").json()] == ["accepted_with_comments"]

    assert c.put(f"{V1}/projects/{pid}/gate-policy", json=policy | {"min_score": 101}).status_code == 422
    assert c.get(f"{V1}/audits/999/gate").status_code == 404
    html = c.post(f"{V1}/audits/{aid}/reports", params={"format": "html"}).text
    assert "Automated information check result" in html and "Findings, none blocking" in html


def test_revision_blocked_follows_live_waivers_and_reaudit_snapshots_them(client, ifc_path):  # noqa: F811
    mid = _model(client)
    result = _upload(client, mid, ifc_path("duplicate_guid"))["result"]
    aid, rid = result["audit_run_id"], result["revision_id"]
    timeline = f"{V1}/models/{mid}/revisions"
    [before] = client.get(timeline).json()
    assert before["decision"] == "rejected" and before["blocked"] is True

    blocking = client.get(f"{V1}/audits/{aid}").json()["mhi"]["blocking"]
    assert blocking
    assert (
        client.put(
            f"{V1}/models/{mid}/issues", json={"identity_keys": blocking, "state": "accepted"}
        ).status_code
        == 200
    )
    [after] = client.get(timeline).json()
    assert after["decision"] == client.get(f"{V1}/audits/{aid}/gate").json()["decision"] == "undecided"
    assert after["blocked"] is False

    job = client.post(f"{V1}/revisions/{rid}/audits")
    assert job.status_code == 202
    rerun = _wait(client, job.json()["job_id"])["result"]["audit_run_id"]
    mhi = client.get(f"{V1}/audits/{rerun}").json()["mhi"]
    assert mhi["blocked"] is False and mhi["blocking"] == []


def test_a_delivery_is_judged_by_its_stage_policy_and_falls_back_to_the_project_default(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    pid = c.get(f"{V1}/models/{mid}").json()["project_id"]
    rev = _upload(c, mid, ifc_path("rev1"))["result"]  # 2 x MAT-001 (high)
    aid, rid = rev["audit_run_id"], c.get(f"{V1}/models/{mid}/revisions").json()[0]["id"]
    strict = {"min_score": 50, "block_severity": "high", "require_ids": False}
    loose = strict | {"block_severity": "critical"}
    c.put(f"{V1}/projects/{pid}/gate-policy", json=strict)
    assert (
        c.put(f"{V1}/projects/{pid}/gate-policy", params={"stage": "concept"}, json=loose).status_code == 200
    )
    assert c.get(f"{V1}/projects/{pid}/gate-policy", params={"stage": "design"}).json() == strict  # default
    # no stage yet: project default
    assert c.get(f"{V1}/audits/{aid}/gate").json()["decision"] == "accepted_with_comments"

    r = c.put(f"{V1}/revisions/{rid}/stage", json={"stage": "concept"})
    assert r.status_code == 200 and r.json()["stage"] == "concept"
    g = c.get(f"{V1}/audits/{aid}/gate").json()
    assert (g["decision"], g["stage"], g["policy"]) == ("accepted_with_comments", "concept", loose)
    assert c.get(f"{V1}/models/{mid}/revisions").json()[0]["stage"] == "concept"

    assert c.put(f"{V1}/revisions/{rid}/stage", json={"stage": None}).json()["stage"] is None
    assert c.put(f"{V1}/revisions/{rid}/stage", json={"stage": "tender"}).status_code == 422
    assert c.put(f"{V1}/projects/{pid}/gate-policy", params={"stage": "x"}, json=loose).status_code == 422
    assert c.put(f"{V1}/revisions/999/stage", json={"stage": None}).status_code == 404


def test_report_only_keys_match_open_failed_schema_findings() -> None:
    findings = [
        ("critical", "fail", "schema-z"),
        ("critical", "fail", "blocking"),
        ("critical", "fail", "schema-waived"),
        ("critical", "warning", "schema-warning"),
        ("critical", "pass", "schema-pass"),
        ("critical", "fail", "schema-a"),
    ]
    gate = decide(
        90.0,
        findings,
        waived={"schema-waived"},
        ids_checked=True,
        coverage=100.0,
        policy=POLICY,
        completeness=COMPLETE,
        report_only={"schema-z", "schema-waived", "schema-warning", "schema-pass", "schema-a", "missing"},
    )

    assert gate["report_only_keys"] == ["schema-a", "schema-z"]
    assert {"code": "schema_report_only", "n": len(gate["report_only_keys"])} in gate["reasons"]
