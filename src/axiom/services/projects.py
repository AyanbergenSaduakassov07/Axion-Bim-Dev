"""Project and model management."""

import logging
from pathlib import Path

from sqlalchemy import Engine

from axiom.repo import browse as browse_repo
from axiom.repo import projects as repo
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


def delete_project(engine: Engine, files_dir: Path, project_id: int) -> None:
    """Delete the project, then the stored files (IFC and sidecars) no other project's revision uses."""
    with engine.begin() as conn:
        shas = repo.project_file_shas(conn, project_id)
        if not repo.delete_project(conn, project_id):
            raise LookupError(f"project {project_id} not found")
        orphans = shas - repo.shas_in_use(conn, shas)
    for sha in orphans:
        for path in files_dir.glob(f"{sha}.*"):
            try:
                path.unlink()
            except OSError as e:  # the rows are gone; a leftover file only costs disk
                log.warning("could not remove %s: %s", path, e)
