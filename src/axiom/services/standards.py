"""Project standards selection and pack evaluation (P23/T6). Packs run as IDS; draft packs stay labelled."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from sqlalchemy import Engine

from axiom.ids import run_ids
from axiom.repo import browse as browse_repo
from axiom.repo import projects as repo
from axiom.rules.engine import AuditOutput
from axiom.standards import Pack, list_packs, resolve


def _pack_out(p: Pack) -> dict:
    return {
        "id": p.id,
        "version": p.version,
        "jurisdiction": p.jurisdiction,
        "object_types": list(p.object_types),
        "stages": list(p.stages),
        "status": p.status,
        "draft": p.draft,
        "sha256": p.hash,
    }


def catalog() -> list[dict]:
    """Every pack that can be resolved: what the picker offers."""
    return [_pack_out(p) for p in list_packs() if p.status in ("draft", "verified")]


def get_selection(engine: Engine, project_id: int) -> dict:
    with engine.connect() as conn:
        if browse_repo.get_project(conn, project_id) is None:
            raise LookupError(f"project {project_id} not found")
        jurisdiction, object_type = repo.standards_selection(conn, project_id)
    return {
        "jurisdiction": jurisdiction,
        "object_type": object_type,
        "packs": [_pack_out(p) for p in resolve(jurisdiction, object_type)],
    }


def set_selection(engine: Engine, project_id: int, jurisdiction: str | None, object_type: str | None) -> dict:
    if (jurisdiction is None) != (object_type is None):
        raise ValueError("jurisdiction and object_type are set together or cleared together")
    if jurisdiction is not None and not resolve(jurisdiction, object_type):
        raise ValueError(f"no pack for jurisdiction {jurisdiction!r} and object type {object_type!r}")
    with engine.begin() as conn:
        if browse_repo.get_project(conn, project_id) is None:
            raise LookupError(f"project {project_id} not found")
        repo.set_standards(conn, project_id, jurisdiction, object_type)
    return get_selection(engine, project_id)


def packs_for_revision(engine: Engine, revision_id: int) -> list[Pack]:
    """Packs the revision's project selected, filtered by the revision's own stage."""
    with engine.connect() as conn:
        project_id, stage = repo.project_and_stage_for_revision(conn, revision_id)
        jurisdiction, object_type = repo.standards_selection(conn, project_id)
    return resolve(jurisdiction, object_type, stage)


def run_packs(packs: list[Pack], ifc_path: Path, model_id: int) -> list[AuditOutput]:
    """One IDS run per pack file; each rule's source names the pack and its status."""
    outs = []
    for pack in packs:
        for ids_path in pack.ids_files:
            out = run_ids(ifc_path, ids_path, model_id)
            rules = tuple(
                replace(
                    m, source=replace(m.source, reference=f"{pack.ref} [{pack.status}] {m.source.reference}")
                )
                for m in out.rules
            )
            outs.append(replace(out, rules=rules))
    return outs
