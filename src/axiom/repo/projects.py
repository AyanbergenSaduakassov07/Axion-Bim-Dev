"""Project/model rows."""

from sqlalchemy import Connection, Row, delete, insert, select, update
from sqlalchemy.dialects.sqlite import insert as upsert

from axiom.repo.tables import audit_runs, gate_policies, models, project_ids, projects, revisions


def insert_project(conn: Connection, name: str) -> int:
    return conn.execute(insert(projects).returning(projects.c.id), {"name": name}).scalar_one()


def insert_model(
    conn: Connection,
    project_id: int,
    name: str,
    concept_manifest: dict | None = None,
    *,
    section: str | None = None,
) -> int:
    row = {
        "project_id": project_id,
        "name": name,
        "concept_manifest_json": concept_manifest,
        "section": section,
    }
    return conn.execute(insert(models).returning(models.c.id), row).scalar_one()


def set_model_section(conn: Connection, model_id: int, section: str | None) -> Row | None:
    return conn.execute(
        update(models).where(models.c.id == model_id).values(section=section).returning(models)
    ).one_or_none()


def set_required_sections(conn: Connection, project_id: int, sections: list[str]) -> list[str] | None:
    return conn.execute(
        update(projects)
        .where(projects.c.id == project_id)
        .values(required_sections=sections)
        .returning(projects.c.required_sections)
    ).scalar_one_or_none()


def model_by_name(conn: Connection, project_id: int, name: str) -> Row | None:
    return conn.execute(
        select(models).where(models.c.project_id == project_id, models.c.name == name)
    ).first()


def model_name(conn: Connection, model_id: int) -> str:
    return conn.execute(select(models.c.name).where(models.c.id == model_id)).scalar_one()


def is_concept_revision(conn: Connection, revision_id: int) -> bool:
    """A revision is concept when its model is, or when the same file bytes live in a concept model."""
    rev = revisions.alias("rev")
    same_file = revisions.alias("same_file")
    hit = conn.execute(
        select(same_file.c.id)
        .select_from(rev.join(same_file, same_file.c.file_sha256 == rev.c.file_sha256))
        .join(models, models.c.id == same_file.c.model_id)
        .where(rev.c.id == revision_id, models.c.concept_manifest_json.is_not(None))
        .limit(1)
    ).first()
    return hit is not None


def set_concept_manifest(conn: Connection, model_id: int, manifest: dict) -> None:
    conn.execute(update(models).where(models.c.id == model_id).values(concept_manifest_json=manifest))


def find_model(conn: Connection, project_name: str, model_name: str) -> int | None:
    q = (
        select(models.c.id)
        .join(projects, models.c.project_id == projects.c.id)
        .where(projects.c.name == project_name, models.c.name == model_name)
    )
    return conn.execute(q).scalar_one_or_none()


def find_project(conn: Connection, name: str) -> int | None:
    return conn.execute(select(projects.c.id).where(projects.c.name == name)).scalar_one_or_none()


def set_gate_policy(conn: Connection, project_id: int, values: dict) -> None:
    conn.execute(update(projects).where(projects.c.id == project_id).values(**values))


def stage_policy(conn: Connection, project_id: int, stage: str) -> Row | None:
    g = gate_policies.c
    return conn.execute(select(gate_policies).where(g.project_id == project_id, g.stage == stage)).first()


def set_stage_policy(conn: Connection, project_id: int, stage: str, values: dict) -> None:
    stmt = upsert(gate_policies).values(project_id=project_id, stage=stage, **values)
    conn.execute(stmt.on_conflict_do_update(index_elements=["project_id", "stage"], set_=values))


def set_revision_stage(
    conn: Connection,
    revision_id: int,
    stage: str | None,
    *,
    suitability: str | None = None,
    revision_code: str | None = None,
) -> None:
    # Omitted upload metadata leaves previously stored codes alone on a same-file upload.
    codes = {"suitability": suitability, "revision_code": revision_code}
    supplied = {key: value for key, value in codes.items() if value is not None}
    conn.execute(update(revisions).where(revisions.c.id == revision_id).values(stage=stage, **supplied))


def set_standards(conn: Connection, project_id: int, values: dict[str, str | None]) -> None:
    conn.execute(update(projects).where(projects.c.id == project_id).values(**values))


def building_use_for_revision(conn: Connection, revision_id: int) -> str | None:
    query = (
        select(projects.c.building_use)
        .join(models, models.c.project_id == projects.c.id)
        .join(revisions, revisions.c.model_id == models.c.id)
        .where(revisions.c.id == revision_id)
    )
    return conn.execute(query).scalar_one_or_none()


def standards_selection(conn: Connection, project_id: int) -> tuple[str | None, str | None]:
    row = conn.execute(
        select(projects.c.jurisdiction, projects.c.object_type).where(projects.c.id == project_id)
    ).one()
    return row.jurisdiction, row.object_type


def project_and_stage_for_revision(conn: Connection, revision_id: int) -> tuple[int, str | None]:
    q = (
        select(models.c.project_id, revisions.c.stage)
        .join(models, models.c.id == revisions.c.model_id)
        .where(revisions.c.id == revision_id)
    )
    row = conn.execute(q).one()
    return row.project_id, row.stage


def project_file_shas(conn: Connection, project_id: int) -> set[str]:
    rows = conn.execute(
        select(revisions.c.file_sha256)
        .join(models, models.c.id == revisions.c.model_id)
        .where(models.c.project_id == project_id)
    )
    return set(rows.scalars())


def shas_in_use(conn: Connection, shas: set[str]) -> set[str]:
    rows = conn.execute(select(revisions.c.file_sha256).where(revisions.c.file_sha256.in_(shas)))
    return set(rows.scalars())


def delete_project(conn: Connection, project_id: int) -> bool:
    """Models, revisions, audits, findings, clashes, issues and members go with it (ON DELETE CASCADE)."""
    return conn.execute(delete(projects).where(projects.c.id == project_id)).rowcount > 0


def scope_ids(conn: Connection, project_id: int) -> tuple[set[int], set[int]]:
    """(model ids, revision ids) of the project, for finding the jobs that refer to it."""
    model_ids = set(conn.execute(select(models.c.id).where(models.c.project_id == project_id)).scalars())
    rev_ids = set(
        conn.execute(select(revisions.c.id).where(revisions.c.model_id.in_(model_ids or {-1}))).scalars()
    )
    return model_ids, rev_ids


def ids_hashes(conn: Connection, project_id: int) -> set[str]:
    """IDS files the project's library and audits refer to."""
    lib = select(project_ids.c.ids_hash).where(project_ids.c.project_id == project_id)
    used = (
        select(audit_runs.c.ids_hash)
        .join(revisions, revisions.c.id == audit_runs.c.revision_id)
        .join(models, models.c.id == revisions.c.model_id)
        .where(models.c.project_id == project_id)
    )
    return {h for h in (*conn.execute(lib).scalars(), *conn.execute(used).scalars()) if h}


def ids_hashes_in_use(conn: Connection, hashes: set[str]) -> set[str]:
    lib = conn.execute(select(project_ids.c.ids_hash).where(project_ids.c.ids_hash.in_(hashes))).scalars()
    used = conn.execute(select(audit_runs.c.ids_hash).where(audit_runs.c.ids_hash.in_(hashes))).scalars()
    return {*lib, *used}
