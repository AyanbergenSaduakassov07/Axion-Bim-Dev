"""Project-level view over the latest delivery of every model: gate decision + cross-model checks (D-39)."""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from sqlalchemy import Connection, Engine, Row

from axiom.coordination import ModelFacts, check, model_sections, worst_decision
from axiom.jobs import isolated
from axiom.repo import browse as repo
from axiom.repo import comparisons as cmp_repo
from axiom.services import gate

log = logging.getLogger(__name__)


def _legacy_grid_axes(files_dir: Path, sha: str) -> bool | None:
    path = files_dir / f"{sha}.ifc"
    if not path.is_file():  # a cached answer must not outlive the stored file
        log.warning("Stored IFC %s is missing; grid axes unknown", sha)
        return None
    try:
        return isolated.call("axiom.jobs.tasks:grid_axes", path)
    except (OSError, LookupError, ValueError, isolated.IsolatedError) as exc:
        if getattr(exc, "code", None) == "busy":
            raise
        log.warning("Unable to read grid axes from stored IFC %s: %s", sha, exc)
        return None


def _fill_grid_axes(files_dir: Path, pairs: list[tuple]) -> list[tuple[dict, ModelFacts | None]]:
    """Read the legacy grids (slow child processes); once the server is busy the rest stay unknown."""
    filled, busy = [], False
    for row, found, sha in pairs:
        facts = found
        if sha is not None and not busy:
            try:
                facts = replace(facts, has_grid_axes=_legacy_grid_axes(files_dir, sha))
            except isolated.IsolatedError:
                log.warning("Server busy; grid axes unknown for the remaining models")
                busy = True
        filled.append((row, facts))
    return filled


def _latest(conn: Connection, model: Row, stage: str | None) -> tuple[dict, ModelFacts | None, str | None]:
    """(model row, facts, sha of the stored IFC that still has to be read for its grid axes)"""
    revs = [r for r in repo.list_revisions(conn, model.id) if stage is None or r.stage == stage]
    row = {"model_id": model.id, "name": model.name, "revision_id": None, "seq": None, "decision": None}
    if not revs:
        return row, None, None
    rev = revs[-1]
    audit = cmp_repo.latest_audit(conn, rev.id)
    decision = gate.for_audit(conn, audit)["decision"] if audit else None
    meta = repo.get_revision(conn, rev.id).metadata_json
    storeys = tuple((s.name, s.elevation_m) for s in repo.storeys(conn, rev.id))
    grid_axes = meta.get("has_grid_axes")
    facts = ModelFacts(model.name, meta["units"].get("LENGTHUNIT"), meta.get("georef"), storeys, grid_axes)
    sha = rev.file_sha256 if grid_axes is None else None
    return {**row, "revision_id": rev.id, "seq": rev.seq, "decision": decision}, facts, sha


def project_coordination(
    engine: Engine, project_id: int, stage: str | None = None, *, files_dir: Path | None = None
) -> dict:
    """`stage` filters revision evidence (D-46). Section coverage uses all project model records."""
    with engine.connect() as conn:
        project = repo.get_project(conn, project_id)
        if project is None:
            raise LookupError(f"project {project_id} not found")
        project_models = repo.list_models(conn, project_id)
        pairs = [_latest(conn, m, stage) for m in project_models]
    # no connection is held while the child processes run
    pairs = _fill_grid_axes(files_dir, pairs) if files_dir else [(row, facts) for row, facts, _ in pairs]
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
