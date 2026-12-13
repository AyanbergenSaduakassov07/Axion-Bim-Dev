"""Resolve the recorded inputs for a draft submission archive."""

import hashlib
from base64 import b64decode
from contextlib import suppress
from pathlib import Path

from sqlalchemy import Engine

from axiom.i18n import Lang
from axiom.repo import browse as repo
from axiom.report.submission import build_submission
from axiom.services import certificates, reports
from axiom.standards import list_packs
from axiom.standards.resolver import pack_digest


class SubmissionUnavailable(Exception):
    """One of the assets recorded for the audit is unavailable."""


def build(engine: Engine, files_dir: Path, audit_id: int, lang: Lang = "en") -> bytes:
    with engine.connect() as conn:
        audit = repo.get_audit(conn, audit_id)
        if audit is None:
            raise LookupError(f"audit {audit_id} not found")
        revision = repo.get_revision(conn, audit.revision_id)
    model = _stored_file(files_dir, revision.file_sha256, ".ifc", f"IFC file for revision {revision.id}")
    requirements = _requirements(audit.summary_json)
    if audit.ids_hash:
        filename = f"{audit.ids_hash}.ids"
        requirements[filename] = _stored_file(files_dir, audit.ids_hash, ".ids", "IDS file for this audit")
    issued = certificates.list_for_audit(engine, audit_id)
    certificate = None
    if issued:
        latest = issued[-1]
        certificate = {key: latest[key] for key in ("id", "payload", "sha256", "valid")}
        certificate["created_at"] = latest["created_at"].isoformat()
    return build_submission(
        reports.build(engine, audit_id, precheck_lang=lang), model, requirements, certificate, lang=lang
    )


def _stored_file(files_dir: Path, sha256: str, suffix: str, label: str) -> bytes:
    try:
        data = (files_dir / f"{sha256}{suffix}").read_bytes()
    except (FileNotFoundError, IsADirectoryError) as exc:
        raise SubmissionUnavailable(f"{label} is missing from storage") from exc
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SubmissionUnavailable(f"{label} in storage does not match the recorded SHA-256")
    return data


def _requirements(summary: dict) -> dict[str, bytes]:
    refs = summary.get("reproducibility", {}).get("packs") or []
    snapshots = summary.get("pack_files", {})
    catalog = {}
    if any(ref["sha256"] not in snapshots for ref in refs):
        with suppress(FileNotFoundError):
            catalog = {pack.ref: pack for pack in list_packs()}
    requirements = {}
    for ref in refs:
        name = f"{ref['id']}@{ref['version']}"
        sha256 = ref["sha256"]
        try:
            if sha256 in snapshots:
                files = tuple((n, b64decode(data, validate=True)) for n, data in snapshots[sha256])
            elif name in catalog:
                files = catalog[name].read_files()
            else:
                files = ()
        except (OSError, ValueError):
            files = ()
        if not files or pack_digest(files) != sha256:
            raise SubmissionUnavailable(f"recorded requirement pack {name} is unavailable")
        for filename, data in files:
            requirements[f"{name}/{filename}"] = data
    return requirements
