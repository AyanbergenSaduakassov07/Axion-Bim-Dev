"""Pilot reproducibility from stored IFC bytes through the rendered audit reports."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest

from axiom.repo.db import get_engine, migrate
from axiom.score.gate import GatePolicy
from axiom.services import audits, browse, gate, projects, reports, revisions


def _audit_snapshot(db_url: str, revision_id: str, files_dir: str) -> dict:
    engine = get_engine(db_url)
    run = audits.run_audit(engine, int(revision_id), files_dir=Path(files_dir))
    report = reports.build(engine, run.audit_run_id)
    # Mask audit.id (the run's database ID) and reproducibility.created_at
    # (the audit timestamp, shown in the HTML header and reproducibility table).
    masked_report = {
        **report,
        "audit": {**report["audit"], "id": "<audit-id>"},
        "reproducibility": {**report["reproducibility"], "created_at": "<created-at>"},
    }
    return {
        "run_id": run.audit_run_id,
        "findings": [finding.model_dump(mode="json") for finding in run.findings],
        "mhi": asdict(run.mhi),
        "gate": gate.audit_gate(engine, run.audit_run_id),
        "json": reports.render(masked_report, "json"),
        "html": reports.render(masked_report, "html"),
    }


@pytest.mark.parametrize(
    ("fixture", "expected_decision", "material_failures"),
    [("clean", "accepted", 0), ("missing_material", "accepted_with_comments", 2)],
)
def test_audit_report_is_reproducible(
    tmp_path: Path,
    ifc_path: Callable[[str], Path],
    fixture: str,
    expected_decision: str,
    material_failures: int,
) -> None:
    db_url = f"sqlite:///{tmp_path / 'axiom.db'}"
    files_dir = tmp_path / "files"
    engine = get_engine(db_url)
    migrate(engine)
    model = projects.ensure_model(engine, "Pilot", "Structure")
    project_id = browse.list_projects(engine)[0]["id"]
    gate.set_policy(engine, project_id, GatePolicy(require_ids=False, min_score=0))
    revision = revisions.ingest(engine, model, ifc_path(fixture), files_dir=files_dir)

    # A fresh interpreter with a different hash seed also reruns schema validation
    # without the pytest suite's memoized validator.
    program = (
        "import json, sys; "
        "from tests.test_report_determinism import _audit_snapshot; "
        "sys.stdout.write(json.dumps(_audit_snapshot(*sys.argv[1:])))"
    )
    first, second = [
        json.loads(
            subprocess.check_output(
                [sys.executable, "-c", program, db_url, str(revision.revision_id), str(files_dir)],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "PYTHONHASHSEED": seed},
            )
        )
        for seed in ("1", "2")
    ]

    assert first["run_id"] != second["run_id"]
    failures = [f for f in first["findings"] if f["rule_id"] == "MAT-001" and f["status"] == "fail"]
    assert len(failures) == material_failures
    assert first["gate"]["decision"] == expected_decision
    assert first["findings"] == second["findings"]
    assert first["mhi"] == second["mhi"]
    assert first["gate"] == second["gate"]
    assert first["json"] == second["json"]
    assert first["html"] == second["html"]
