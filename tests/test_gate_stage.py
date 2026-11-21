"""P20/C2: exporter where-rule findings report but do not block at concept/design (owner decision L2)."""

import ifcopenshell
import ifcopenshell.api
import pytest

from axiom.score.gate import GatePolicy, decide, is_report_only_schema, schema_blocks

POLICY = GatePolicy(min_score=80.0, block_severity="high", require_ids=True)
COMPLETE = {"complete": True, "unresolved_rule_ids": []}
WHERE = {"layer": "express_rules"}


def _decide(findings, report_only=frozenset()):
    return decide(100.0, findings, waived=set(), ids_checked=True, coverage=100.0, policy=POLICY,
                  completeness=COMPLETE, report_only=set(report_only))  # fmt: skip


def test_report_only_fail_does_not_block_but_stays_a_comment():
    g = _decide([("critical", "fail", "k1")], report_only={"k1"})
    assert g["decision"] == "accepted_with_comments"
    assert {"code": "schema_report_only", "n": 1} in g["reasons"]
    assert {"code": "open_findings", "n": 1} in g["reasons"]
    assert not any(r["code"] == "blocking_findings" for r in g["reasons"])


def test_other_blocking_findings_still_reject_next_to_report_only_ones():
    g = _decide([("critical", "fail", "k1"), ("high", "fail", "k2")], report_only={"k1"})
    assert g["decision"] == "rejected" and g["reasons"][0] == {"code": "blocking_findings", "n": 1}


@pytest.mark.parametrize(("stage", "blocks"), [("concept", False), ("design", False), ("working", True),
                                               ("as_built", True), (None, True)])  # fmt: skip
def test_schema_blocks_by_stage(stage, blocks):
    assert schema_blocks(stage) is blocks


@pytest.mark.parametrize(
    ("rule_id", "issue_key", "evidence", "expected"),
    [
        ("IFC-SCHEMA", "schema:IfcElementQuantity.UniqueQuantityNames", WHERE, True),
        ("IFC-SCHEMA", "schema:IfcRoot.UR1", WHERE, False),  # duplicate GlobalIds always block
        ("IFC-SCHEMA", "schema:Name", {"layer": "schema"}, False),  # types and cardinality block
        ("IFC-SCHEMA", "schema:error", {"error": "boom"}, False),  # validator failure is never relaxed
        ("SPA-001", "x", WHERE, False),
    ],
)
def test_only_exporter_where_rules_are_report_only(rule_id, issue_key, evidence, expected):
    assert is_report_only_schema(rule_id, issue_key, evidence) is expected


def _audit(tmp_path, f, stage):
    from axiom.repo.db import get_engine, migrate  # noqa: PLC0415
    from axiom.services import audits, gate, projects, revisions  # noqa: PLC0415

    path = tmp_path / "m.ifc"
    f.write(str(path))
    engine = get_engine(f"sqlite:///{tmp_path / 'a.db'}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    files = tmp_path / "files"
    rev = revisions.ingest(engine, model_id, path, files_dir=files).revision_id
    if stage:
        gate.set_stage(engine, rev, stage)
    run = audits.run_audit(engine, rev, files_dir=files)
    return gate.audit_gate(engine, run.audit_run_id)


def _blocking(g):
    return next((r["n"] for r in g["reasons"] if r["code"] == "blocking_findings"), 0)


@pytest.mark.parametrize(("stage", "relaxed"), [("concept", True), ("design", True), ("working", False),
                                                (None, False)])  # fmt: skip
def test_where_rule_violation_blocks_by_stage_end_to_end(tmp_path, ifc_path, stage, relaxed):
    f = ifcopenshell.open(str(ifc_path("clean")))
    q = ifcopenshell.api.run("pset.add_qto", f, product=f.by_type("IfcWall")[0], name="Qto_Test")
    q.Quantities = [
        f.createIfcQuantityLength("L", None, None, 1.0),
        f.createIfcQuantityLength("L", None, None, 2.0),
    ]
    g = _audit(tmp_path, f, stage)
    assert g["schema_blocks"] is not relaxed
    assert ({"code": "schema_report_only", "n": 1} in g["reasons"]) is relaxed
    assert (_blocking(g) == 0) is relaxed


def test_duplicate_globalid_still_rejects_at_concept(tmp_path, ifc_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    f.by_type("IfcWall")[0].GlobalId = f.by_type("IfcBuildingStorey")[0].GlobalId
    g = _audit(tmp_path, f, "concept")
    assert g["decision"] == "rejected" and _blocking(g) >= 1


@pytest.mark.parametrize("unresolved", [["IFC-SCHEMA"], ["IFC-SCHEMA", "X"]])
def test_validator_error_or_missing_input_is_never_accepted(unresolved):
    incomplete = {"complete": False, "unresolved_rule_ids": unresolved}
    g = decide(100.0, [("critical", "fail", "k1")], waived=set(), ids_checked=True, coverage=100.0,
               policy=POLICY, completeness=incomplete, report_only={"k1"})  # fmt: skip
    assert g["decision"] == "undecided"


def test_report_only_never_counts_a_check_without_a_verdict():
    g = _decide([("critical", "error", "k1"), ("critical", "not_evaluated", "k2")], report_only={"k1", "k2"})
    assert not any(r["code"] == "schema_report_only" for r in g["reasons"])


@pytest.mark.parametrize(("exc", "layer"), [(AssertionError, "express_rules"), (TypeError, "express_error")])
def test_crashed_express_rule_is_never_report_only(monkeypatch, exc, layer):
    from ifcopenshell.express import rule_executor  # noqa: PLC0415

    from axiom import conformance  # noqa: PLC0415

    monkeypatch.setattr(rule_executor, "error", rule_executor.error)
    conformance._tag_rule_crashes()
    try:
        raise exc("boom")
    except exc:
        message = str(rule_executor.error("IfcWall.WR1", "a > 0", "boom"))
    found = conformance._assertion({"type": "entity_rule", "message": message})
    assert found["layer"] == layer
    assert is_report_only_schema("IFC-SCHEMA", "schema:IfcWall.WR1", {"layer": found["layer"]}) is (
        layer == "express_rules"
    )
