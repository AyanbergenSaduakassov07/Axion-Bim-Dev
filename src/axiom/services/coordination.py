"""Project-level view over the latest delivery of every model: gate decision + cross-model checks (D-39)."""

from __future__ import annotations

import logging
from pathlib import Path

import ifcopenshell
from sqlalchemy import Connection, Engine, Row

from axiom.coordination import ModelFacts, check, model_sections, worst_decision
from axiom.extract.extractor import has_grid_axes
from axiom.repo import browse as repo
from axiom.repo import comparisons as cmp_repo
from axiom.services import gate

log = logging.getLogger(__name__)


def _legacy_grid_axes(files_dir: Path, sha: str) -> bool | None:
    try:
        return has_grid_axes(ifcopenshell.open(str(files_dir / f"{sha}.ifc")))
    except (OSError, ifcopenshell.Error) as exc:
        log.warning("Unable to read grid axes from stored IFC %s: %s", sha, exc)
        return None


def _latest(
    conn: Connection, model: Row, stage: str | None, files_dir: Path | None
) -> tuple[dict, ModelFacts | None]:
    revs = [r for r in repo.list_revisions(conn, model.id) if stage is None or r.stage == stage]
    row = {"model_id": model.id, "name": model.name, "revision_id": None, "seq": None, "decision": None}
    if not revs:
        return row, None
    rev = revs[-1]
    audit = cmp_repo.latest_audit(conn, rev.id)
    decision = gate.for_audit(conn, audit)["decision"] if audit else None
    meta = repo.get_revision(conn, rev.id).metadata_json
    storeys = tuple((s.name, s.elevation_m) for s in repo.storeys(conn, rev.id))
    grid_axes = meta.get("has_grid_axes")
    if grid_axes is None and files_dir is not None:
        grid_axes = _legacy_grid_axes(files_dir, rev.file_sha256)
    facts = ModelFacts(model.name, meta["units"].get("LENGTHUNIT"), meta.get("georef"), storeys, grid_axes)
    return {**row, "revision_id": rev.id, "seq": rev.seq, "decision": decision}, facts


def project_coordination(
    engine: Engine, project_id: int, stage: str | None = None, *, files_dir: Path | None = None
) -> dict:
    """`stage` filters revision evidence (D-46). Section coverage uses all project model records."""
    with engine.connect() as conn:
        project = repo.get_project(conn, project_id)
        if project is None:
            raise LookupError(f"project {project_id} not found")
        project_models = repo.list_models(conn, project_id)
        pairs = [_latest(conn, m, stage, files_dir) for m in project_models]
    models = [row for row, _ in pairs]
    return {
        "project_id": project_id,
        "stage": stage,
        "decision": worst_decision([m["decision"] for m in models]),
        "models": models,
        "checks": [
            *check(
                [facts for _, facts in pairs if facts is not None],
                undelivered=tuple(row["name"] for row, facts in pairs if facts is None),
            ),
            model_sections(project.required_sections, {m.name: m.section for m in project_models}),
        ],
    }
