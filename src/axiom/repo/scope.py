"""Resolve API resource IDs to their owning project."""

from typing import Literal

from sqlalchemy import Connection, Engine, select

from axiom.repo import jobs
from axiom.repo.tables import (
    analysis_runs,
    audit_runs,
    clash_runs,
    comparisons,
    edit_actions,
    models,
    project_ids,
    projects,
    revisions,
)

ScopeKind = Literal[
    "project",
    "model",
    "revision",
    "audit",
    "comparison",
    "edit",
    "job",
    "ids_entry",
    "clash_run",
    "analysis_run",
]

_REVISION_MODEL = revisions.join(models)
_MODEL_PROJECT = select(models.c.project_id)
_PROJECT_SELECTORS = {
    "project": (projects, select(projects.c.id)),
    "model": (models, _MODEL_PROJECT),
    "revision": (revisions, _MODEL_PROJECT.select_from(_REVISION_MODEL)),
    "audit": (audit_runs, _MODEL_PROJECT.select_from(audit_runs.join(_REVISION_MODEL))),
    "comparison": (
        comparisons,
        _MODEL_PROJECT.select_from(
            comparisons.join(_REVISION_MODEL, comparisons.c.head_revision_id == revisions.c.id)
        ),
    ),
    "edit": (edit_actions, _MODEL_PROJECT.select_from(edit_actions.join(models))),
    "ids_entry": (project_ids, select(project_ids.c.project_id)),
    "clash_run": (clash_runs, select(clash_runs.c.project_id)),
    "analysis_run": (analysis_runs, _MODEL_PROJECT.select_from(analysis_runs.join(_REVISION_MODEL))),
}


def project_of(engine: Engine, kind: ScopeKind, resource_id: int) -> int:
    with engine.connect() as conn:
        return _project_of(conn, kind, resource_id)


def _project_of(conn: Connection, kind: ScopeKind, resource_id: int | None) -> int:
    if type(resource_id) is not int or not 0 < resource_id < 2**63:
        raise LookupError("resource not found")
    if kind == "job":
        return _job_project(conn, resource_id)
    table, query = _PROJECT_SELECTORS[kind]
    project_id = conn.execute(query.where(table.c.id == resource_id)).scalar_one_or_none()
    if project_id is None:
        raise LookupError("resource not found")
    return project_id


def _job_project(conn: Connection, resource_id: int) -> int:
    job = jobs.get_job(conn, resource_id)
    if job is not None and isinstance(job.payload_json, dict):
        payload = job.payload_json
        if job.kind == "pipeline":
            return _project_of(conn, "model", payload.get("model_id"))
        if job.kind == "analysis":
            return _project_of(conn, "revision", payload.get("revision_id"))
        if job.kind == "clash":
            return _project_of(conn, "project", payload.get("project_id"))
        if job.kind == "compare":
            head = _project_of(conn, "revision", payload.get("head_revision_id"))
            if head == _project_of(conn, "revision", payload.get("base_revision_id")):
                return head
    raise LookupError("resource not found")
