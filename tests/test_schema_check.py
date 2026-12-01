"""IFC-SCHEMA: local IfcOpenShell schema validation as one bounded layer (P15)."""

from pathlib import Path
from unittest.mock import Mock

import ifcopenshell
import ifcopenshell.util.element
import pytest

from axiom.conformance import _failed, validate_file
from axiom.extract import extract
from axiom.extract.snapshot import Snapshot
from axiom.findings import CheckStatus
from axiom.schema_check import META, run_schema_check


def _write(f, tmp_path, name="m.ifc"):
    path = tmp_path / name
    f.write(str(path))
    return path


def _check(path):
    return run_schema_check(extract(path), path, model_id=1)[0]


def _snapshot_with_size(path: Path, size_mib: int) -> Snapshot:
    snap = extract(path)
    return snap.model_copy(update={"meta": snap.meta.model_copy(update={"file_size": size_mib * 1024**2})})


@pytest.mark.parametrize(
    ("size_mib", "job_timeout_s", "expected_timeout_s"),
    [(40, "120", 120), (201, "900", 301.5), (200, "300", 180), (500, "900", 600), (40, "60", 60)],
    ids=["floor", "scaling", "reserve-cap", "reserve-scales-with-size", "job-shorter-than-floor"],
)
def test_schema_timeout_scales_within_job_budget(
    ifc_path, monkeypatch: pytest.MonkeyPatch, size_mib: int, job_timeout_s: str, expected_timeout_s: float
) -> None:
    path = ifc_path("clean")
    monkeypatch.setenv("AXIOM_JOB_TIMEOUT_S", job_timeout_s)
    validator = Mock(wraps=validate_file)
    monkeypatch.setattr("axiom.schema_check.validate_file", validator)

    out, record = run_schema_check(_snapshot_with_size(path, size_mib), path, model_id=1)

    validator.assert_called_once_with(path, timeout_s=expected_timeout_s)
    assert out.counts == {"IFC-SCHEMA": {"pass": 1}}
    assert record["status"] == "completed"


@pytest.mark.parametrize(
    ("job_timeout_s", "error", "expected_status"),
    [
        ("300", "exceeded the time limit of 180 s", CheckStatus.NOT_EVALUATED),
        ("300", "validator broke", CheckStatus.ERROR),
        ("900", "exceeded the time limit of 300 s", CheckStatus.ERROR),
    ],
    ids=["capped-timeout", "capped-validator-error", "uncapped-timeout"],
)
def test_schema_reports_when_configured_budget_prevents_evaluation(
    ifc_path, monkeypatch: pytest.MonkeyPatch, job_timeout_s: str, error: str, expected_status: CheckStatus
) -> None:
    path = ifc_path("clean")
    monkeypatch.setenv("AXIOM_JOB_TIMEOUT_S", job_timeout_s)
    result = _failed("sha", None, "error", error, ("schema", "express_rules"))
    monkeypatch.setattr("axiom.schema_check.validate_file", Mock(return_value=result))

    out, record = run_schema_check(_snapshot_with_size(path, 200), path, model_id=1)

    [finding] = out.findings
    assert out.counts == {"IFC-SCHEMA": {expected_status.value: 1}}
    assert finding.status == expected_status
    assert finding.evidence["error"] == record["error"]
    if expected_status == CheckStatus.NOT_EVALUATED:
        assert "too large for the configured job time limit" in finding.message
        assert "AXIOM_JOB_TIMEOUT_S" in finding.message
    else:
        assert record["error"] == error


def test_a_valid_file_passes_once(ifc_path):
    out = _check(ifc_path("clean"))
    assert out.counts == {"IFC-SCHEMA": {"pass": 1}}
    assert out.findings == ()
    assert out.rules[0].version == f"{ifcopenshell.version}+express_rules"
    assert (META.severity, META.source.kind) == ("critical", "ifc_spec")


def test_a_globalid_shared_with_a_storey_fails_with_the_violated_rule(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    storey = f.by_type("IfcBuildingStorey")[0]
    f.by_type("IfcWall")[0].GlobalId = storey.GlobalId
    out = _check(_write(f, tmp_path))
    [finding] = out.findings
    assert (finding.rule_id, finding.status, finding.issue_key) == (
        "IFC-SCHEMA",
        CheckStatus.FAIL,
        "schema:IfcRoot.UR1",
    )
    assert finding.global_id == storey.GlobalId
    assert finding.evidence["instances"] == 1 and finding.evidence["examples"]
    assert finding.evidence["layer"] == "schema" and finding.severity == "critical"
    assert out.counts == {"IFC-SCHEMA": {"fail": 1}}


def test_express_rules_layer_runs_and_reports_its_rule(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    qset = next(q for q in f.by_type("IfcElementQuantity") if q.Quantities)
    q = qset.Quantities[0]
    copy = ifcopenshell.util.element.copy(f, q)
    qset.Quantities = (*qset.Quantities, copy)
    out = _check(_write(f, tmp_path))
    assert {(x.issue_key, x.evidence["layer"]) for x in out.findings} == {
        ("schema:IfcElementQuantity.UniqueQuantityNames", "express_rules")
    }


@pytest.mark.parametrize(("status", "counted"), [("error", "error"), ("unsupported", "not_evaluated")])
def test_checker_error_or_unsupported_schema_is_never_a_pass(ifc_path, monkeypatch, status, counted):
    failed = _failed("sha", "IFC5", status, "validator broke", ("schema", "express_rules"))
    monkeypatch.setattr("axiom.schema_check.validate_file", lambda *_a, **_k: failed)
    out = _check(ifc_path("clean"))
    assert out.counts == {"IFC-SCHEMA": {counted: 1}}
    [finding] = out.findings
    assert finding.evidence["layers_not_checked"] == ["schema", "express_rules"]
    assert finding.evidence["error"] == "validator broke"


@pytest.mark.parametrize("with_files", [True, False])
def test_audit_includes_the_schema_layer_or_marks_it_not_evaluated(tmp_path, ifc_path, with_files):
    from axiom.repo.db import get_engine, migrate  # noqa: PLC0415
    from axiom.services import audits, projects, revisions  # noqa: PLC0415

    engine = get_engine(f"sqlite:///{tmp_path / 'a.db'}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    files = tmp_path / "files"
    rev = revisions.ingest(engine, model_id, ifc_path("clean"), files_dir=files).revision_id
    run = audits.run_audit(engine, rev, files_dir=files if with_files else None)
    assert run.counts["IFC-SCHEMA"] == ({"pass": 1} if with_files else {"not_evaluated": 1})
    if with_files:
        c = audits.load_audit_summary(engine, run.audit_run_id)
        assert c["conformance"]["status"] == "completed"
        assert c["conformance"]["layers_checked"] == ["schema", "express_rules"]
        assert c["evidence_manifest"]["conformance"] == {
            k: v for k, v in c["conformance"].items() if k != "resources"
        }


def test_a_conformance_failure_rejects_the_delivery_under_the_default_policy(tmp_path, ifc_path):
    from axiom.repo.db import get_engine, migrate  # noqa: PLC0415
    from axiom.services import audits, gate, projects, revisions  # noqa: PLC0415

    f = ifcopenshell.open(str(ifc_path("clean")))
    f.by_type("IfcWall")[0].GlobalId = f.by_type("IfcBuildingStorey")[0].GlobalId
    engine = get_engine(f"sqlite:///{tmp_path / 'a.db'}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    files = tmp_path / "files"
    rev = revisions.ingest(engine, model_id, _write(f, tmp_path), files_dir=files).revision_id
    run = audits.run_audit(engine, rev, files_dir=files)
    g = gate.audit_gate(engine, run.audit_run_id)
    assert g["decision"] == "rejected" and g["reasons"][0]["code"] == "blocking_findings"


def test_truncated_assertions_finding_states_expected_and_actual():
    from types import SimpleNamespace  # noqa: PLC0415

    from axiom.schema_check import _results  # noqa: PLC0415

    r = SimpleNamespace(status="completed", assertions=(), assertions_total=3, error=None)
    rows = [cr for _, cr in _results(r) if cr.issue_key == "schema:assertions_truncated"]
    assert [(cr.expected, cr.actual) for cr in rows] == [("all 3 assertions retained", "0 retained")]
