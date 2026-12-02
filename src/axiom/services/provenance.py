"""Rule provenance of one stored audit, as shown on findings, reports and certificates."""

from __future__ import annotations

from sqlalchemy import Connection

from axiom.repo import browse as repo
from axiom.repo import ids_library
from axiom.report.sources import by_rule
from axiom.standards import list_packs


def ids_name(conn: Connection, audit) -> str | None:
    """Library name of the IDS file this audit used; None when no IDS ran or it left the library."""
    if audit.ids_hash is None:
        return None
    model = repo.get_model(conn, repo.get_revision(conn, audit.revision_id).model_id)
    entry = ids_library.find(conn, model.project_id, ids_hash=audit.ids_hash)
    return entry.name if entry else None


def packs_checked(summary: dict) -> list[dict]:
    """Packs the audit recorded (id, version, hash), with the pack file's title and whether it has changed
    since. The version shown is always the recorded one, never the file on disk (P11)."""
    disk = {p.id: p for p in list_packs()}
    out = []
    for rec in (summary.get("reproducibility") or {}).get("packs") or []:
        cur = disk.get(rec["id"])
        out.append(
            {
                **rec,
                "title": cur.title if cur else rec["id"],
                "current_version": cur.version if cur else None,
                "outdated": cur is None or cur.hash != rec["sha256"],
            }
        )
    return out


def finding_sources(conn: Connection, audit, summary: dict) -> dict[str, dict]:
    return by_rule(summary.get("rules") or [], ids_name(conn, audit), packs_checked(summary))
