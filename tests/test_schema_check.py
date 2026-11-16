"""IFC-SCHEMA: local IfcOpenShell schema validation as one bounded layer (P15)."""

import ifcopenshell
import pytest

from axiom.extract import extract
from axiom.findings import CheckStatus
from axiom.schema_check import run_schema_check


def _write(f, tmp_path, name="m.ifc"):
    path = tmp_path / name
    f.write(str(path))
    return path


def _check(path):
    return run_schema_check(extract(path), path, model_id=1)


def test_a_valid_file_passes_once(ifc_path):
    out = _check(ifc_path("clean"))
    assert out.counts == {"IFC-SCHEMA": {"pass": 1}}
    assert out.findings == ()
    assert out.rules[0].version == ifcopenshell.version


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
    assert out.counts == {"IFC-SCHEMA": {"fail": 1}}


def test_validator_crash_is_an_error_not_a_pass(ifc_path, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("validator broke")

    monkeypatch.setattr("ifcopenshell.validate.validate", boom)
    out = _check(ifc_path("clean"))
    assert out.counts == {"IFC-SCHEMA": {"error": 1}}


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
