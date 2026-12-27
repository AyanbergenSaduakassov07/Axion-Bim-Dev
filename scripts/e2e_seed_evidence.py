"""Seed synthetic incomplete and historical audits for the browser evidence walkthrough."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import ifcopenshell
from sqlalchemy import select, update

from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import audit_runs
from axiom.score.gate import GatePolicy
from axiom.services import audits, gate, projects, revisions

sys.path.insert(0, str(Path(__file__).parent.parent / "tests" / "fixtures"))
from factory import build_fixture  # noqa: E402


def seed(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    models = root / "models"
    models.mkdir(exist_ok=True)
    engine = get_engine(f"sqlite:///{root / 'data' / 'axiom.db'}")
    migrate(engine)
    files = root / "data" / "files"
    project = projects.create_project(engine, "P15 engineering evidence cases")
    gate.set_policy(engine, project, GatePolicy(min_score=0, require_ids=False, block_severity="critical"))
    model = projects.create_model(engine, project, "Missing computational prerequisites")
    source = build_fixture("clean", models)
    f = ifcopenshell.open(source)
    building = f.by_type("IfcBuilding")[0]
    for relation in f.by_type("IfcRelContainedInSpatialStructure"):
        relation.RelatingStructure = building
    for storey in f.by_type("IfcBuildingStorey"):
        for relation in list(f.get_inverse(storey)):
            if relation.is_a("IfcRelAggregates"):
                f.remove(relation)
        f.remove(storey)
    no_storeys = models / "no-storeys.ifc"
    f.write(no_storeys)
    incomplete = revisions.ingest(engine, model, no_storeys, files_dir=files).revision_id
    result = audits.run_audit(engine, incomplete)
    summary = audits.load_audit_summary(engine, result.audit_run_id)
    assert result.mhi.score == 100 and not result.completeness["complete"]
    assert gate.audit_gate(engine, result.audit_run_id)["decision"] == "undecided"
    assert any(row.status == "insufficient_data" for row in result.findings)
    model = projects.create_model(engine, project, "Historical provenance unavailable")
    legacy = revisions.ingest(engine, model, build_fixture("rev1", models), files_dir=files).revision_id
    old = audits.run_audit(engine, legacy)
    with engine.begin() as conn:
        value = conn.execute(
            select(audit_runs.c.summary_json).where(audit_runs.c.id == old.audit_run_id)
        ).scalar_one()
        value = {key: val for key, val in value.items() if key not in ("completeness", "evidence_manifest")}
        value["rules"] = [
            {key: val for key, val in rule.items() if key not in ("source", "required_inputs")}
            for rule in value["rules"]
        ]
        conn.execute(update(audit_runs).where(audit_runs.c.id == old.audit_run_id).values(summary_json=value))
    (root / "evidence-cases.json").write_text(
        json.dumps(
            {
                "incomplete": incomplete,
                "legacy": legacy,
                "manifest": summary["evidence_manifest"]["sha256"],
            }
        )
    )
    engine.dispose()


if __name__ == "__main__":
    seed(Path(sys.argv[1]))
