"""Issue and read frozen acceptance certificates (D-42). The live gate stays in services/gate.py."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Connection, Engine

from axiom.certificate import digest, verify
from axiom.repo import audits as audit_repo
from axiom.repo import browse as repo
from axiom.repo import certificates as cert_repo
from axiom.repo import projects as project_repo
from axiom.report.sources import norm_coverage
from axiom.score.gate import VERDICTS
from axiom.services import gate, provenance

SOURCE_KEYS = ("kind", "reference", "edition", "clause")


def _audit(conn: Connection, audit_run_id: int):
    audit = repo.get_audit(conn, audit_run_id)
    if audit is None:
        raise LookupError(f"audit {audit_run_id} not found")
    return audit


def certificate_sources(summary: dict) -> list[dict]:
    """Sorted, unique {kind, reference, edition, clause} of the rules that reached a verdict. A rule with no
    recorded source stays `unknown`."""
    counts = summary["counts"]
    seen = {
        tuple((r.get("source") or {}).get(k) for k in SOURCE_KEYS)
        for r in summary["rules"]
        if any(counts.get(r["id"], {}).get(s) for s in VERDICTS)
    }
    rows = [dict(zip(SOURCE_KEYS, v, strict=True)) for v in seen]
    rows = [r | {"kind": r["kind"] or "unknown"} for r in rows]
    return sorted(rows, key=lambda r: [r[k] or "" for k in SOURCE_KEYS])


def _ids_files(conn: Connection, audit) -> list[dict]:
    if audit.ids_hash is None:
        return []
    return [{"name": provenance.ids_name(conn, audit), "sha256": audit.ids_hash}]


def certificate_packs(repro: dict) -> list[dict]:
    """pack_id@version with status and hash of every pack the audit evaluated, sorted by id."""
    rows = [{"pack": f"{p['id']}@{p['version']}", **p} for p in repro.get("packs") or []]
    return sorted(rows, key=lambda r: r["pack"])


def _payload(conn: Connection, audit, issued_by: str) -> dict:
    rev = repo.get_revision(conn, audit.revision_id)
    model = repo.get_model(conn, rev.model_id)
    summary = audit_repo.load_audit_summary(conn, audit.id)
    repro = summary["reproducibility"]
    return {
        **gate.for_audit(conn, audit),  # decision, reasons, policy
        # advisory KZ norm failures never change the decision, so the certificate lists them
        "coverage": norm_coverage(summary.get("counts") or {}, summary.get("rules") or []),
        "score": summary["mhi"]["score"],
        "project": repo.get_project(conn, model.project_id).name,
        "model": model.name,
        "revision_seq": rev.seq,
        "audit_run_id": audit.id,
        "file_sha256": repro["file_sha256"],
        "ruleset_version": repro["ruleset_version"],
        "ids_hash": repro["ids_hash"],
        "ids_files": _ids_files(conn, audit),
        "sources": certificate_sources(summary),
        "packs": certificate_packs(repro),
        "engine_version": repro["engine_version"],
        "scoring_config": repro["scoring_config"],
        "completeness": summary["completeness"],
        "evidence_manifest_sha256": (summary.get("evidence_manifest") or {}).get("sha256"),
        "audited_at": repro["created_at"],
        "issued_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "issued_by": issued_by,
    }


def _out(row) -> dict:
    return {**row._asdict(), "payload": row.payload_json, "valid": verify(row.payload_json, row.sha256)}


class ConceptNotCertifiable(Exception):
    """409: concept models never receive a delivery certificate (P19/R7, L16)."""


class GateUndecided(Exception):
    """409: an undecided gate is not a delivery decision, so there is nothing to certify."""


def issue(engine: Engine, audit_run_id: int, issued_by: str) -> dict:
    with engine.begin() as conn:
        audit = _audit(conn, audit_run_id)
        if project_repo.is_concept_revision(conn, audit.revision_id):
            raise ConceptNotCertifiable("this revision is a generated concept model and cannot be certified")
        payload = _payload(conn, audit, issued_by)
        if payload["decision"] == "undecided":
            raise GateUndecided("the gate is undecided; resolve its reasons before issuing a certificate")
        cid = cert_repo.insert_certificate(conn, audit_run_id, payload, digest(payload))
        return next(_out(r) for r in cert_repo.list_for_audit(conn, audit_run_id) if r.id == cid)


def list_for_audit(engine: Engine, audit_run_id: int) -> list[dict]:
    with engine.connect() as conn:
        _audit(conn, audit_run_id)
        return [_out(r) for r in cert_repo.list_for_audit(conn, audit_run_id)]
