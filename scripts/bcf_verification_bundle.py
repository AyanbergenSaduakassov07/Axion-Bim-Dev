"""Create synthetic IFC/BCF handoff evidence: uv run python -m scripts.bcf_verification_bundle OUT."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import Engine

from axiom import __version__
from axiom.repo.db import get_engine, migrate
from axiom.report.bcf import topic_guid
from axiom.rules.passport import REVIEW_PREFIXES
from axiom.services import audits, issues, projects, reports, revisions
from tests.fixtures.factory import CLEAN, build

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "r1": {("MAT-001", "C2", "fail"), ("MAT-001", "C3", "fail"), ("CLS-001", "W1", "warning")},
    "r2": {("MAT-001", "C2", "fail"), ("CLS-001", "W1", "warning")},
}
CHECKS = (
    "topic_count",
    "element_selection",
    "camera",
    "authoring_id",
    "triage",
    "history",
    "repeat_import",
    "revision_import",
)


def _json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n")


def _model(name: str, output: Path) -> Path:
    missing = frozenset({"C2", "C3"} if name == "r1" else {"C2"})
    model = build(replace(CLEAN, name=f"bcf-{name}", no_material=missing))
    for element in model.by_type("IfcElement"):
        element.Tag = f"AXIOM-TEST-{element.Name}"
    wall = next(element for element in model.by_type("IfcWall") if element.Name == "W1")
    for relationship in model.by_type("IfcRelAssociatesClassification"):
        if wall not in relationship.RelatedObjects:
            continue
        remaining = tuple(element for element in relationship.RelatedObjects if element != wall)
        if remaining:
            relationship.RelatedObjects = remaining
        else:
            model.remove(relationship)
    path = output / f"{name}.ifc"
    model.write(str(path))
    return path


def _topics(report: dict, name: str) -> list[dict]:
    opened = [finding for finding in report["findings"] if finding["status"] in ("fail", "warning")]
    observed = {(f["rule_id"], f["element_name"], f["status"]) for f in opened}
    if observed != EXPECTED[name]:
        raise ValueError(f"fixture outcomes changed for {name}: expected {EXPECTED[name]}, got {observed}")
    return [
        {
            key: finding.get(key)
            for key in ("rule_id", "element_name", "status", "global_id", "authoring_tool_id", "origin_m")
        }
        | {"topic_guid": topic_guid(finding["identity_key"])}
        for finding in opened
    ]


def _revision(engine: Engine, model_id: int, name: str, output: Path, work: Path) -> dict:
    path = _model(name, output)
    files = work / "files"
    revision = revisions.ingest(engine, model_id, path, files_dir=files)
    audit = audits.run_audit(engine, revision.revision_id, files_dir=files)
    selected = next(f for f in audit.findings if f.rule_id == "MAT-001" and f.element_name == "C2")
    issues.update(
        engine,
        model_id,
        [selected.identity_key],
        {
            "state": "in_progress",
            "assignee": "Synthetic reviewer",
            "due_date": date(2030, 1, 1),
            "note": f"Synthetic handoff note {name}",
        },
        author="Synthetic reviewer",
    )
    report = reports.build(engine, audit.audit_run_id)
    # The interoperability fixture exercises topics with element selections and camera positions.
    report["findings"] = [f for f in report["findings"] if not f["rule_id"].startswith(REVIEW_PREFIXES)]
    topics = _topics(report, name)
    _json(output / f"{name}-report.json", report)
    for fmt, suffix in (("bcf21", "21"), ("bcf", "30")):
        (output / f"{name}-bcf{suffix}.bcf").write_bytes(reports.render(report, fmt))
    manifest = audits.load_audit_summary(engine, audit.audit_run_id)["evidence_manifest"]
    return {"topics": topics, "audit_manifest_sha256": manifest["sha256"]}


def build_bundle(destination: Path) -> Path:
    destination = Path(destination).resolve()
    if destination.is_relative_to(ROOT):
        raise ValueError("verification output must be outside the repository")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="axiom-bcf-", dir=destination.parent) as temp:
        work = Path(temp)
        output = work / "bundle"
        output.mkdir()
        engine = get_engine(f"sqlite:///{work / 'audit.db'}")
        try:
            migrate(engine)
            model = projects.ensure_model(engine, "Synthetic BCF verification", "IFC4 test frame")
            runs = {name: _revision(engine, model, name, output, work) for name in ("r1", "r2")}
        finally:
            engine.dispose()
        _json(
            output / "manifest.json",
            {
                "format": "axiom-bcf-verification-v1",
                "axiom_version": __version__,
                "synthetic_only": True,
                "external_verification": "pending",
                "revisions": runs,
                "sha256": {
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())
                },
            },
        )
        _json(
            output / "observations.json",
            {
                "target_application": None,
                "version": None,
                "bcf_version_tested": None,
                "reviewer_role": None,
                "checked_at": None,
                "checks": dict.fromkeys(CHECKS, "pending"),
                "notes": [],
            },
        )
        output.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new scratch directory outside the repository")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        destination = build_bundle(args.output)
    except (ValueError, FileExistsError) as error:
        parser.error(str(error))
    logging.getLogger(__name__).info("Synthetic verification bundle: %s", destination)


if __name__ == "__main__":
    main()
