"""Concept-model intake (P19/R7 C2): brief → generated IFC → normal upload pipeline."""

from __future__ import annotations

import io
from dataclasses import asdict

from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from axiom.concept import ASSUMPTIONS, GENERATOR_VERSION, ConceptBriefV1, generate_ifc
from axiom.config import Settings
from axiom.repo import projects as repo
from axiom.repo.db import write_transaction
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
    if "pipeline" not in kinds:
        raise ValueError("unknown job kind 'pipeline'")
    browse.list_models(engine, project_id)  # 404 for an unknown project
    data = generate_ifc(brief)  # validates the brief first
    if (replayed := _existing(engine, project_id, brief)) is not None:
        return replayed  # before the quota check: a replay stores nothing new
    sha = uploads.store_ifc(engine, settings, project_id, io.BytesIO(data), "concept.ifc")
    manifest = {"brief": asdict(brief), "assumptions": list(ASSUMPTIONS),
                "generator_version": GENERATOR_VERSION, "actor_id": actor_id}  # fmt: skip
    try:
        with write_transaction(engine) as conn:  # model, job and manifest commit together or not at all
            model_id = repo.insert_model(conn, project_id, brief.name, manifest)
            job_id = jobs.enqueue_in_transaction(
                conn,
                "pipeline",
                uploads.pipeline_payload(model_id, sha),
                kinds=kinds,
                user_id=actor_id,
                max_active=settings.max_user_jobs,
                max_per_hour=settings.max_user_uploads_per_hour,
            )
            repo.set_concept_manifest(conn, model_id, {**manifest, "job_id": job_id})
    except jobs.JobLimitError:
        uploads.discard_unused_blob(engine, settings, sha)
        raise
    except IntegrityError:  # a concurrent request took the name first: replay against its row
        if (replayed := _existing(engine, project_id, brief)) is None:
            raise
        return replayed
    return {"model_id": model_id, "job_id": job_id}


def _existing(engine: Engine, project_id: int, brief: ConceptBriefV1) -> dict | None:
    with engine.connect() as conn:
        row = repo.model_by_name(conn, project_id, brief.name)
    return None if row is None else _replay(row, brief)


def _replay(row, brief: ConceptBriefV1) -> dict:
    manifest = row.concept_manifest_json
    if manifest is None:
        raise ConceptConflict(f"model {brief.name!r} already exists and is not a concept model")
    if manifest["brief"] != asdict(brief):
        raise ConceptConflict(f"concept model {brief.name!r} already exists with a different brief")
    return {"model_id": row.id, "job_id": manifest["job_id"]}
