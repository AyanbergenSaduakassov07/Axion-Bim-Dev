"""Project and model management."""

import logging
from pathlib import Path

from sqlalchemy import Engine

from axiom.repo import browse as browse_repo
from axiom.repo import calculations as calculations_repo
from axiom.repo import jobs as jobs_repo
from axiom.repo import projects as repo
from axiom.repo.db import write_transaction
from axiom.services.browse import model_out

log = logging.getLogger(__name__)


def create_project(engine: Engine, name: str) -> int:
    with engine.begin() as conn:
        return repo.insert_project(conn, name)


def create_model(engine: Engine, project_id: int, name: str, *, section: str | None = None) -> int:
    with engine.begin() as conn:
        return repo.insert_model(conn, project_id, name, section=section)


def set_model_section(engine: Engine, model_id: int, section: str | None) -> dict:
    with engine.begin() as conn:
        model = repo.set_model_section(conn, model_id, section)
        if model is None:
            raise LookupError(f"model {model_id} not found")
        return model_out(model)


def required_sections(engine: Engine, project_id: int) -> list[str]:
    with engine.connect() as conn:
        project = browse_repo.get_project(conn, project_id)
        if project is None:
            raise LookupError(f"project {project_id} not found")
        return project.required_sections


def set_required_sections(engine: Engine, project_id: int, sections: list[str]) -> list[str]:
    with engine.begin() as conn:
        updated = repo.set_required_sections(conn, project_id, list(dict.fromkeys(sections)))
        if updated is None:
            raise LookupError(f"project {project_id} not found")
        return updated


def ensure_model(engine: Engine, project_name: str, model_name: str) -> int:
    """Get-or-create, for CLI use where projects are implicit."""
    with engine.begin() as conn:
        if (model_id := repo.find_model(conn, project_name, model_name)) is not None:
            return model_id
        project_id = repo.find_project(conn, project_name) or repo.insert_project(conn, project_name)
        return repo.insert_model(conn, project_id, model_name)


def _project_jobs(conn, project_id: int) -> tuple[list[int], set[str]]:
    """Ids of the jobs (any state but running) whose payload points into the project."""
    models_, revs = repo.scope_ids(conn, project_id)
    found, shas = [], set()
    for job in jobs_repo.all_jobs(conn):
        p = job.payload_json if isinstance(job.payload_json, dict) else {}
        if (
            p.get("model_id") in models_
            or p.get("project_id") == project_id
            or {p.get("revision_id"), p.get("head_revision_id"), p.get("base_revision_id")} & revs
        ):
            found.append(job.id)
            if p.get("file_sha256"):
                shas.add(p["file_sha256"])
    return found, shas


def delete_project(engine: Engine, files_dir: Path, project_id: int) -> None:
    """Delete the project, then the stored files (IFC, IDS, attachments, sidecars) no other project uses."""
    # Take the writer lock first so uploads, attaches and job enqueues cannot race with the delete.
    with write_transaction(engine) as conn:
        shas = repo.project_file_shas(conn, project_id)
        ids = repo.ids_hashes(conn, project_id)
        attachments = {f.sha256 for f in calculations_repo.list_files(conn, project_id)}
        stale_jobs, queued_shas = _project_jobs(conn, project_id)
        shas |= queued_shas
        if not repo.delete_project(conn, project_id):
            raise LookupError(f"project {project_id} not found")
        jobs_repo.delete_where(conn, stale_jobs)
        waiting = jobs_repo.active_pipeline_payloads(
            conn
        )  # other projects' queued uploads still need their files
        orphans = shas - repo.shas_in_use(conn, shas) - {p.get("file_sha256") for p in waiting}
        orphans |= ids - repo.ids_hashes_in_use(conn, ids) - {p.get("ids_hash") for p in waiting}
        for sha in orphans:
            for path in files_dir.glob(f"{sha}.*"):
                try:
                    path.unlink()
                except OSError as e:  # the rows are gone; a leftover file only costs disk
                    log.warning("could not remove %s: %s", path, e)
        for sha in attachments - calculations_repo.file_hashes_in_use(conn, attachments):
            path = files_dir / "calculations" / sha
            try:
                path.unlink(missing_ok=True)
            except OSError as e:
                log.warning("could not remove %s: %s", path, e)
