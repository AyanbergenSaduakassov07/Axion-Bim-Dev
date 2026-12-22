"""Job kinds executed inside the job child process (see services.jobs.KINDS)."""

from __future__ import annotations

import logging
from pathlib import Path

from axiom.config import Settings
from axiom.conformance import validate_file
from axiom.jobs import progress
from axiom.jobs.runner import JobFailed, _unknown_failure
from axiom.repo.db import get_engine
from axiom.schema_check import TIMEOUT_S, conformance_record
from axiom.services import analysis, audits, clash, comparisons, gate, revisions

log = logging.getLogger(__name__)


def pipeline(payload: dict, settings: Settings) -> dict:
    """Uploaded IFC -> ingest -> audit (built-ins + optional IDS/geometry) -> compare with previous."""
    engine = get_engine(settings.db_url)
    files = settings.files_dir
    ids_hash = payload.get("ids_hash")
    ingested = _ingest(
        engine, payload["model_id"], files / f"{payload['file_sha256']}.ifc", files, payload.get("orig_name")
    )
    if stage := payload.get("stage"):  # generated concepts and older queued jobs have no stage choice
        gate.set_delivery_stage(
            engine,
            ingested.revision_id,
            stage,
            suitability=payload.get("suitability"),
            revision_code=payload.get("revision_code"),
        )
    audit = audits.run_audit(
        engine,
        ingested.revision_id,
        ids_path=files / f"{ids_hash}.ids" if ids_hash else None,
        files_dir=files,
        geometry=bool(payload.get("geometry")),
    )
    cmp = comparisons.compare_with_previous(engine, ingested.revision_id)
    return {
        "revision_id": ingested.revision_id,
        "seq": ingested.seq,
        "created": ingested.created,
        "audit_run_id": audit.audit_run_id,
        "comparison_id": cmp.comparison_id if cmp else None,
    }


def _ingest(
    engine, model_id: int, src: Path, files: Path, display_name: str | None = None
) -> revisions.IngestResult:
    """No revision when the file cannot be read; the conformance evidence stays on the job (P15 Task 4)."""
    try:
        return revisions.ingest(engine, model_id, src, files_dir=files)
    except MemoryError:
        raise
    except Exception as e:
        log.exception("ingest failed for %s", src.name)
        conformance = conformance_record(validate_file(src, timeout_s=TIMEOUT_S))
        message, _, code = _unknown_failure(e)
        if isinstance(e, ValueError):
            message = str(e).replace(src.name, display_name or "the uploaded file")  # not the sha store name
        if code == "internal_error" and (isinstance(e, ValueError) or conformance["status"] != "completed"):
            code = "unsupported_schema" if conformance["status"] == "unsupported" else "unreadable_ifc"
        raise JobFailed(message, {"conformance": conformance}, code) from e


def compare(payload: dict, settings: Settings) -> dict:
    engine = get_engine(settings.db_url)
    r = comparisons.compare(engine, payload["base_revision_id"], payload["head_revision_id"])
    return {"comparison_id": r.comparison_id}


def clash_check(payload: dict, settings: Settings) -> dict:
    engine = get_engine(settings.db_url)
    run_id = clash.run(
        engine,
        payload["project_id"],
        settings.files_dir,
        payload["tolerance_m"],
        mode=payload.get("mode", "hard"),
        clearance_m=payload.get("clearance_m"),
        model_pairs=payload.get("model_pairs"),
        pair_settings=payload.get("pair_settings"),
        ignore_rules=payload.get("ignore_rules"),
        a_classes=payload.get("a_classes"),
        b_classes=payload.get("b_classes"),
        zone_names=payload.get("zone_names"),
        on_progress=progress.report,
    )
    return {"clash_run_id": run_id}


def beam_analysis(payload: dict, settings: Settings) -> dict:
    return {"analysis_run_id": analysis.run(get_engine(settings.db_url), settings.files_dir, payload)}
