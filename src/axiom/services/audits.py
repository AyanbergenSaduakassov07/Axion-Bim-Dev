"""Audit a stored revision: rules -> findings + per-rule counts, persisted with a reproducibility block."""

from __future__ import annotations

import logging
from base64 import b64encode
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import ifcopenshell
from sqlalchemy import Engine

from axiom import __version__
from axiom.audit_evidence import build_manifest, runtime_identity
from axiom.extract import file_sha256
from axiom.findings import Finding, identity_key
from axiom.ids import ids_version_mismatch, run_ids
from axiom.passport import read_passport
from axiom.quantities import run_qto_002
from axiom.repo import audits as repo
from axiom.repo import browse as browse_repo
from axiom.repo import projects as projects_repo
from axiom.rules import run_rules
from axiom.rules.bsi import run_bsi
from axiom.rules.classification_codes import run_classification_codes
from axiom.rules.engine import AuditOutput
from axiom.rules.kz_fire import run_fire
from axiom.rules.kz_mgn import MGN_PACK_ID, run_mgn
from axiom.rules.kz_norms import run_norms
from axiom.rules.kz_norms.needs_input import run_needs_input
from axiom.rules.kz_norms.reference import run_reference
from axiom.rules.lod_stage import run_lod_stage
from axiom.rules.mvd import run_mvd
from axiom.rules.openings import run_openings
from axiom.rules.passport import run_passport_review
from axiom.rules.space_boundaries import run_space_boundaries
from axiom.schema_check import not_evaluated, run_schema_check
from axiom.score import MhiResult, ScoringConfig, compute_mhi, load_config
from axiom.score.completeness import rule_completeness
from axiom.score.mhi import class_scoped_rules
from axiom.services import gate
from axiom.services.quantities import volumes_for
from axiom.services.revisions import load_snapshot, store_file
from axiom.services.standards import (
    packs_for_revision,
    run_naming,
    run_packs,
    run_property_consistency_packs,
    run_status,
)
from axiom.standards import Pack, PackRef
from axiom.standards.resolver import pack_digest
from axiom.tep import PENDING_SOURCE, measure_tep

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuditResult:
    audit_run_id: int
    revision_id: int
    findings: tuple[Finding, ...]
    counts: dict[str, dict[str, int]]
    reproducibility: dict
    mhi: MhiResult
    completeness: dict


def run_audit(  # noqa: PLR0915 - keep the audit pipeline order visible
    engine: Engine,
    revision_id: int,
    *,
    ids_path: Path | None = None,
    files_dir: Path | None = None,
    scoring_config: ScoringConfig | None = None,
    geometry: bool = False,
    packs: list[Pack] | None = None,
    delivery_stage: gate.DeliveryStage | None = None,
) -> AuditResult:
    """Built-in rules and IFC schema validation, plus IDS checks when `ids_path` is given and QTO-002
    when `geometry` is set. Schema, IDS and QTO-002 read the IFC in `files_dir`; without it the schema
    layer is not_evaluated. `packs` None = the packs the project's standards selection resolves for the
    revision's stage, including project property consistency rules. The KZ building pack enables
    advisory accessibility checks and working-stage LOD checks."""
    snap = load_snapshot(engine, revision_id)
    with engine.connect() as conn:
        model_id = repo.model_id_for_revision(conn, revision_id)
        building_use = projects_repo.building_use_for_revision(conn, revision_id)
        revision = browse_repo.get_revision(conn, revision_id)
    stage = revision.stage if delivery_stage is None else gate.stored_stage(delivery_stage)
    out, ids_hash = _with_ids(run_rules(snap, model_id), snap.meta.file_sha256, model_id, ids_path, files_dir)
    ifc = files_dir / f"{snap.meta.file_sha256}.ifc" if files_dir else None
    packs = (packs_for_revision(engine, revision_id, stage) if packs is None else packs) if ifc else []
    consistency = run_property_consistency_packs(packs, ifc, model_id) if ifc else []
    for pack_out in run_packs(packs, ifc, model_id) if packs else []:
        out = _merge(out, pack_out)
    kz_building = any(p.id == MGN_PACK_ID for p in packs)
    status_out = None
    with engine.connect() as conn:
        naming_out = run_naming(packs, projects_repo.model_name(conn, model_id), model_id)
        if naming_out and revision:
            status_out = run_status(packs, revision.suitability, revision.revision_code, model_id)
    out = _merge(out, naming_out) if naming_out else out
    schema_out, conformance = run_schema_check(snap, ifc, model_id) if ifc else (not_evaluated(), None)
    out = _merge(out, schema_out)
    if ifc and ifc.exists():
        out = _merge(out, run_bsi(ifc, model_id))
    if geometry:
        out = _merge(out, run_qto_002(snap, volumes_for(snap.meta.file_sha256, files_dir), model_id))
    scored = out
    completeness = rule_completeness(out.counts, [m.id for m in out.rules])
    if status_out:
        out = _merge(out, status_out)  # optional revision metadata is advisory
    # Pair comparisons, МГН and fire dimensions and LOD checks are advisory, so their verdicts are outside
    # scoring and required-rule completeness.
    for pair_out in consistency:
        out = _merge(out, pair_out)
    if ifc and ifc.exists() and kz_building:
        out = _merge(out, run_mgn(ifc, model_id))
        out = _merge(out, run_fire(ifc, model_id))  # G-19, advisory like МГН
        out = _merge(out, run_norms(ifc, model_id, building_use=building_use))
        out = _merge(out, run_reference(model_id))
        out = _merge(out, run_needs_input(model_id))
        if stage == "working":
            out = _merge(out, run_lod_stage(ifc, model_id))
    if files_dir and ifc and ifc.exists():  # G-33: these checks are outside scoring
        out = _merge(out, run_openings(ifc, model_id))
        # Settings.files_dir is under the configured data directory alongside the offline bSDD cache.
        out = _merge(out, run_classification_codes(ifc, model_id, cache_dir=files_dir.parent / "bsdd"))
        out = _merge(out, run_space_boundaries(ifc, model_id))  # G-33, advisory
        out = _merge(out, run_mvd(ifc, model_id))  # G-17, advisory
    out, model_review = _with_model_review(out, ifc, model_id, building_use)
    cfg = scoring_config or load_config()
    with engine.connect() as conn:
        policy, waived = gate.finding_policy(conn, revision, stage)
    mhi = compute_mhi(
        scored.counts,
        gate.delivery_findings(out.findings),
        cfg,
        len(snap.elements),
        class_scoped_rules(scored.rules),
        rule_kinds={m.id: m.source.kind for m in out.rules},
        rule_obligations={m.id: m.source.obligation for m in scored.rules if m.source.obligation},
        stage=stage,
        policy=policy,
        waived=waived,
    )
    pack_refs, pack_files = _pack_evidence(packs)
    repro = {
        "file_sha256": snap.meta.file_sha256,
        "ruleset_version": out.ruleset_version,
        "ids_hash": ids_hash,
        "packs": pack_refs,
        "geometry": geometry,
        "engine_version": __version__,
        "scoring_config": cfg.version,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        **({"building_use": building_use} if building_use is not None else {}),
    }
    summary = {
        "counts": out.counts,
        "rules": [asdict(m) for m in out.rules],
        "evidence_manifest": build_manifest(
            snap.meta, out, cfg, runtime_identity(), ids_hash=ids_hash, conformance=conformance
        ),
        "reproducibility": repro,
        "mhi": asdict(mhi),
        "completeness": completeness,
        "conformance": conformance,
        "ids_version_mismatch": ids_version_mismatch(ifc, ids_path) if ifc and ids_path else None,
        "pack_files": pack_files,
        "model_review": model_review,
    }
    row = {
        "ruleset_version": out.ruleset_version,
        "ids_hash": ids_hash,
        "engine_version": __version__,
        "status": "completed",
        "summary_json": summary,
        "scoring_config_json": cfg.model_dump(),
    }
    with engine.begin() as conn:
        if delivery_stage is not None:
            projects_repo.set_revision_stage(conn, revision_id, stage)
        run = repo.insert_audit_run(conn, revision_id, row, out.findings)
    log.info("audit %s: %d findings on revision %s", run.id, len(out.findings), revision_id)
    return AuditResult(run.id, revision_id, out.findings, out.counts, repro, mhi, completeness)


def _with_model_review(
    out: AuditOutput, ifc: Path | None, model_id: int, building_use: str | None
) -> tuple[AuditOutput, dict | None]:
    if ifc is None or not ifc.exists():
        return out, None
    model = ifcopenshell.open(ifc)
    passport = read_passport(model, building_use=building_use)
    tep = measure_tep(model, building_use=building_use)
    return _merge(out, run_passport_review(model, passport, tep, model_id)), {
        "passport": asdict(passport),
        "tep": [asdict(item) for item in tep],
        "pending_source": PENDING_SOURCE,
    }


def _pack_evidence(packs: list[Pack]) -> tuple[list[dict], dict[str, list[tuple[str, str]]]]:
    refs, snapshots = [], {}
    for pack in packs:
        files = pack.read_files()
        sha256 = pack_digest(files)
        refs.append(PackRef(pack.id, pack.version, pack.status, sha256).as_dict())
        # Preserve the governed files with the run even when the catalog changes.
        # shortcut: ~100 KB base64 per audit row; move to content-addressed files_dir/packs/ at scale.
        snapshots[sha256] = [(name, b64encode(data).decode("ascii")) for name, data in files]
    return refs, snapshots


def _with_ids(
    out: AuditOutput, ifc_sha: str, model_id: int, ids_path: Path | None, files_dir: Path | None
) -> tuple[AuditOutput, str | None]:
    if ids_path is None:
        return out, None
    if files_dir is None:
        raise ValueError("files_dir is required to run IDS checks")
    ids_hash = file_sha256(Path(ids_path))
    checked = _merge(out, run_ids(files_dir / f"{ifc_sha}.ifc", ids_path, model_id))
    store_file(Path(ids_path), files_dir, ids_hash, ".ids")
    return checked, ids_hash


def _merge(rules: AuditOutput, checks: AuditOutput) -> AuditOutput:
    """IDS results join rule results; ruleset_version keeps identifying the built-in rules only."""
    checks = _renamed_duplicates(checks, set(rules.counts))
    return AuditOutput(
        rules.findings + checks.findings,
        {**rules.counts, **checks.counts},
        rules.ruleset_version,
        rules.rules + checks.rules,
    )


def _renamed_duplicates(checks: AuditOutput, taken: set[str]) -> AuditOutput:
    """A later IDS spec reusing an identifier (customer file, then a pack) gets `#2`, never replaces it."""
    names: dict[str, str] = {}
    used = taken | set(checks.counts)
    for rule_id in checks.counts:
        if rule_id in taken:
            n = 2
            while f"{rule_id}#{n}" in used:
                n += 1
            names[rule_id] = f"{rule_id}#{n}"
            used.add(names[rule_id])
    if not names:
        return checks

    def rename(f: Finding) -> Finding:
        if (new := names.get(f.rule_id)) is None:
            return f
        # derived from the old key, so still stable across revisions of one model
        key = identity_key(0, new, f.global_id, f.identity_key)
        return f.model_copy(update={"rule_id": new, "identity_key": key})

    return AuditOutput(
        tuple(map(rename, checks.findings)),
        {names.get(rule_id, rule_id): c for rule_id, c in checks.counts.items()},
        checks.ruleset_version,
        tuple(replace(m, id=names.get(m.id, m.id)) for m in checks.rules),
    )


def load_findings(engine: Engine, audit_run_id: int) -> tuple[Finding, ...]:
    with engine.connect() as conn:
        return repo.load_findings(conn, audit_run_id)


def load_audit_summary(engine: Engine, audit_run_id: int) -> dict:
    """summary_json (counts, rules, reproducibility, mhi, completeness: None before P15) plus the
    scoring config the run used."""
    with engine.connect() as conn:
        return repo.load_audit_summary(conn, audit_run_id)
