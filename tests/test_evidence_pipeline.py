"""Known-answer service integration: stored evidence controls gate and comparison conclusions."""

from collections.abc import Callable
from pathlib import Path

import ifcopenshell
import pytest
from sqlalchemy import Engine, update

from axiom.certificate import verify
from axiom.extract import extract
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import audit_runs
from axiom.score import load_config
from axiom.score.gate import GatePolicy
from axiom.services import audits, browse, certificates, comparisons, gate, projects, reports, revisions

Env = tuple[Engine, int, Path]
IfcPath = Callable[[str], Path]


@pytest.fixture
def env(tmp_path: Path) -> Env:
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    migrate(engine)
    return engine, projects.ensure_model(engine, "P15", "Structure"), tmp_path / "files"


def _ingest(env: Env, source: Path) -> int:
    engine, model, files = env
    return revisions.ingest(engine, model, source, files_dir=files).revision_id


def test_clean_gate_requires_ids_unless_project_policy_disables_them(env: Env, ifc_path: IfcPath) -> None:
    engine, _, files = env
    run = audits.run_audit(engine, _ingest(env, ifc_path("clean")), files_dir=files)
    decision = gate.audit_gate(engine, run.audit_run_id)
    assert decision["decision"] == "undecided"
    assert {"code": "ids_not_evaluated"} in decision["reasons"]
    project = browse.list_projects(engine)[0]
    gate.set_policy(engine, project["id"], GatePolicy(require_ids=False))
    assert gate.audit_gate(engine, run.audit_run_id)["decision"] == "accepted"
    report = reports.build(engine, run.audit_run_id)
    assert report["mhi"]["score"] == 100 and report["completeness"]["complete"]
    assert report["gate"]["decision"] == "accepted"


def test_missing_material_is_an_element_failure_but_a_comment_not_a_rejection(
    env: Env, ifc_path: IfcPath
) -> None:
    engine, _, files = env
    source = ifc_path("missing_material")
    expected_ids = {e.global_id for e in extract(source).elements if e.name in {"C2", "C3"}}
    run = audits.run_audit(engine, _ingest(env, source), files_dir=files)
    failures = [f for f in audits.load_findings(engine, run.audit_run_id) if f.rule_id == "MAT-001"]
    assert {f.global_id for f in failures} == expected_ids and len(failures) == 2
    assert all((f.status, f.expected, f.actual) == ("fail", "material association", "none") for f in failures)
    gate.set_policy(
        engine,
        browse.list_projects(engine)[0]["id"],
        GatePolicy(min_score=0, block_severity="high", require_ids=False),
    )
    decision = gate.audit_gate(engine, run.audit_run_id)["decision"]
    assert decision == "accepted_with_comments"  # MAT-001 is a project_rule


def test_stored_manifest_is_stable_but_detects_changed_config_with_reused_version(
    env: Env, ifc_path: IfcPath
) -> None:
    engine, _, files = env
    revision = _ingest(env, ifc_path("clean"))
    cfg = load_config()
    changed = cfg.model_copy(update={"rules": {**cfg.rules, "TST-*": next(iter(cfg.weights))}})
    runs = [
        audits.run_audit(engine, revision, files_dir=files, scoring_config=c) for c in (cfg, cfg, changed)
    ]
    manifests = [audits.load_audit_summary(engine, r.audit_run_id)["evidence_manifest"] for r in runs]
    assert len({r.audit_run_id for r in runs}) == 3
    assert manifests[0]["sha256"] == manifests[1]["sha256"] != manifests[2]["sha256"]
    assert manifests[0]["scoring_config"]["version"] == manifests[2]["scoring_config"]["version"]
    rule = next(r for r in manifests[0]["rules"] if r["id"] == "GEO-003")
    assert rule["source"]["kind"] == "heuristic" and rule["source"]["clause"] is None
    assert rule["required_inputs"]


def test_certificate_freezes_stored_evidence_and_detects_payload_mutation(
    env: Env, ifc_path: IfcPath
) -> None:
    engine, _, files = env
    run = audits.run_audit(engine, _ingest(env, ifc_path("clean")), files_dir=files)
    summary = audits.load_audit_summary(engine, run.audit_run_id)
    gate.set_policy(engine, 1, GatePolicy(require_ids=False))  # an undecided gate cannot be certified
    cert = certificates.issue(engine, run.audit_run_id, issued_by="reviewer")
    assert cert["payload"]["completeness"] == summary["completeness"]
    assert cert["payload"]["evidence_manifest_sha256"] == summary["evidence_manifest"]["sha256"]
    assert cert["valid"] and verify(cert["payload"], cert["sha256"])
    assert not verify({**cert["payload"], "completeness": None}, cert["sha256"])
    assert certificates.list_for_audit(engine, run.audit_run_id)[0]["payload"] == cert["payload"]


def test_service_comparison_cannot_resolve_a_schema_defect_when_evaluation_is_lost(
    env: Env,
    ifc_path: IfcPath,
    tmp_path: Path,
) -> None:
    engine, _, files = env
    model = ifcopenshell.open(str(ifc_path("clean")))
    wall = model.by_type("IfcWall")[0]
    wall.GlobalId = model.by_type("IfcBuildingStorey")[0].GlobalId
    source = tmp_path / "schema-defect.ifc"
    model.write(str(source))
    base = _ingest(env, source)
    first = audits.run_audit(engine, base, files_dir=files)
    assert any(f.rule_id == "IFC-SCHEMA" and f.status == "fail" for f in first.findings)
    wall.Name = "Changed name; same schema defect"
    model.write(str(source))
    head = _ingest(env, source)
    assert head != base
    second = audits.run_audit(engine, head)
    assert second.counts["IFC-SCHEMA"] == {"not_evaluated": 1}
    events = [e for e in comparisons.compare(engine, base, head).events if e.rule_id == "IFC-SCHEMA"]
    assert events and all(e.event == "uncertain" for e in events)
    assert all(e.note == "rule_not_evaluated_in_head" for e in events)


def test_legacy_summary_requires_rerun_without_rewriting_its_certificate(env: Env, ifc_path: IfcPath) -> None:
    engine, _, files = env
    run = audits.run_audit(engine, _ingest(env, ifc_path("clean")), files_dir=files)
    gate.set_policy(engine, 1, GatePolicy(require_ids=False))  # an undecided gate cannot be certified
    cert = certificates.issue(engine, run.audit_run_id, issued_by="reviewer")
    summary = audits.load_audit_summary(engine, run.audit_run_id)
    legacy = {k: v for k, v in summary.items() if k not in {"completeness", "scoring_config"}}
    with engine.begin() as conn:
        conn.execute(
            update(audit_runs).where(audit_runs.c.id == run.audit_run_id).values(summary_json=legacy)
        )
    assert audits.load_audit_summary(engine, run.audit_run_id)["completeness"] is None
    decision = gate.audit_gate(engine, run.audit_run_id)
    assert decision["decision"] == "undecided" and {"code": "rerun_required"} in decision["reasons"]
    reread = certificates.list_for_audit(engine, run.audit_run_id)[0]
    assert reread["valid"] and (reread["payload"], reread["sha256"]) == (cert["payload"], cert["sha256"])


def test_absent_storey_prerequisite_is_retained_as_insufficient_data(
    env: Env,
    ifc_path: IfcPath,
    tmp_path: Path,
) -> None:
    engine, _, _ = env
    model = ifcopenshell.open(str(ifc_path("clean")))
    for storey in model.by_type("IfcBuildingStorey"):
        model.remove(storey)
    source = tmp_path / "no-storeys.ifc"
    model.write(str(source))
    run = audits.run_audit(engine, _ingest(env, source))
    findings = [f for f in audits.load_findings(engine, run.audit_run_id) if f.rule_id == "SPA-001"]
    assert findings and all(f.status == "insufficient_data" for f in findings)
    assert all(f.evidence["missing_inputs"] == ["IfcBuildingStorey or IfcFacility"] for f in findings)
    assert "SPA-001" in run.completeness["unresolved_rule_ids"]


def test_duplicate_globalid_is_a_stored_failure_and_rejects_delivery(env: Env, ifc_path: IfcPath) -> None:
    engine, _, files = env
    run = audits.run_audit(engine, _ingest(env, ifc_path("duplicate_guid")), files_dir=files)
    findings = [f for f in audits.load_findings(engine, run.audit_run_id) if f.rule_id == "GEO-002"]
    assert findings and all(f.status == "fail" and f.global_id for f in findings)
    assert gate.audit_gate(engine, run.audit_run_id)["decision"] == "rejected"
