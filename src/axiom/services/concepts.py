"""Concept-model intake (P19/R7 C2): brief → generated IFC → normal upload pipeline."""

from __future__ import annotations

import io
from dataclasses import asdict

from sqlalchemy import Engine

from axiom.concept import ASSUMPTIONS, GENERATOR_VERSION, ConceptBriefV1, generate_ifc
from axiom.config import Settings
from axiom.repo import projects as repo
from axiom.services import browse, jobs, uploads


class ConceptConflict(Exception):
    """409: the model name is taken by a different brief or by an uploaded model."""


def create(
    engine: Engine,
    settings: Settings,
    project_id: int,
    brief: ConceptBriefV1,
    actor_id: int | None,
    *,
    kinds: dict[str, str] = jobs.KINDS,
) -> dict:
    """Create the concept model and enqueue its pipeline job. Replaying the same brief is a no-op."""
    browse.list_models(engine, project_id)  # 404 for an unknown project
    data = generate_ifc(brief)  # validates the brief first
    with engine.begin() as conn:
        existing = repo.model_by_name(conn, project_id, brief.name)
        if existing is not None:
            return _replay(existing, brief)
        manifest = {"brief": asdict(brief), "assumptions": list(ASSUMPTIONS),
                    "generator_version": GENERATOR_VERSION, "actor_id": actor_id}  # fmt: skip
        model_id = repo.insert_model(conn, project_id, brief.name, manifest)
    # shortcut: model row and job are two transactions; a crash between them leaves a concept model
    # with no revision, and a replay then 409s on the missing job_id. Upgrade if intake gets retried.
    job_id = uploads.accept_revision(engine, settings, model_id, io.BytesIO(data), "concept.ifc", kinds=kinds)
    with engine.begin() as conn:
        repo.set_concept_manifest(conn, model_id, {**manifest, "job_id": job_id})
    return {"model_id": model_id, "job_id": job_id}


def _replay(row, brief: ConceptBriefV1) -> dict:
    manifest = row.concept_manifest_json
    if manifest is None:
        raise ConceptConflict(f"model {brief.name!r} already exists and is not a concept model")
    if manifest["brief"] != asdict(brief) or "job_id" not in manifest:
        raise ConceptConflict(f"concept model {brief.name!r} already exists with a different brief")
    return {"model_id": row.id, "job_id": manifest["job_id"]}
