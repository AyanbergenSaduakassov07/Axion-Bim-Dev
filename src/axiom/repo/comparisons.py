"""Comparison, change and finding-event rows."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Connection, Row, func, insert, or_, select, update

from axiom.repo.browse import join_label_element, spatial_name
from axiom.repo.tables import (
    audit_runs,
    comparisons,
    finding_events,
    identity_matches,
    revision_changes,
    revisions,
)
from axiom.revision import Change, FindingEvent
from axiom.revision.match import Candidate


def revision_row(conn: Connection, revision_id: int) -> Row:
    return conn.execute(select(revisions).where(revisions.c.id == revision_id)).one()


def previous_revision_id(conn: Connection, model_id: int, seq: int) -> int | None:
    q = (
        select(revisions.c.id)
        .where(revisions.c.model_id == model_id, revisions.c.seq < seq)
        .order_by(revisions.c.seq.desc())
        .limit(1)
    )
    return conn.execute(q).scalar()


def latest_audit(conn: Connection, revision_id: int) -> Row | None:
    q = select(audit_runs).where(audit_runs.c.revision_id == revision_id).order_by(audit_runs.c.id.desc())
    return conn.execute(q.limit(1)).first()


def audited_revisions(conn: Connection, model_id: int, max_seq: int) -> list[int]:
    """Revisions up to max_seq that have at least one audit, oldest first."""
    q = (
        select(revisions.c.id)
        .where(revisions.c.model_id == model_id, revisions.c.seq <= max_seq)
        .where(revisions.c.id.in_(select(audit_runs.c.revision_id)))
        .order_by(revisions.c.seq)
    )
    return list(conn.execute(q).scalars())


def insert_comparison(
    conn: Connection, row: dict, changes: tuple[Change, ...], events: tuple[FindingEvent, ...]
) -> int:
    cid = conn.execute(insert(comparisons).returning(comparisons.c.id), row).scalar_one()
    if changes:
        conn.execute(
            insert(revision_changes),
            [
                {
                    "comparison_id": cid,
                    "kind": c.kind,
                    "global_id": c.global_id,
                    "ifc_class": c.ifc_class,
                    "path": c.path,
                    "old_json": c.old,
                    "new_json": c.new,
                }  # fmt: skip
                for c in changes
            ],
        )
    if events:
        conn.execute(insert(finding_events), [{"comparison_id": cid, **asdict(e)} for e in events])
    return cid


def load_events(conn: Connection, comparison_id: int) -> tuple[FindingEvent, ...]:
    cols = [finding_events.c[f] for f in FindingEvent.__dataclass_fields__]
    q = select(*cols).where(finding_events.c.comparison_id == comparison_id).order_by(finding_events.c.id)
    return tuple(FindingEvent(**r) for r in conn.execute(q).mappings())


def list_located_events(conn: Connection, comparison_id: int) -> list[dict]:
    f, c = finding_events.c, comparisons.c
    cols = [f[k] for k in FindingEvent.__dataclass_fields__ if k != "element_name"]
    q = select(*cols).join(comparisons, c.id == f.comparison_id)
    q, e = join_label_element(
        q, finding_events, c.head_revision_id, f.global_id, fallback_revision_id=c.base_revision_id
    )
    q = q.add_columns(
        func.coalesce(e.name, f.element_name).label("element_name"),
        e.ifc_class,
        spatial_name(e.revision_id, e.storey_global_id).label("storey_name"),
    )
    return [
        dict(r) for r in conn.execute(q.where(f.comparison_id == comparison_id).order_by(f.id)).mappings()
    ]


def match_decisions(conn: Connection, base_revision_id: int, head_revision_id: int) -> list[Row]:
    m = identity_matches.c
    q = (
        select(identity_matches)
        .select_from(identity_matches.join(comparisons))
        .where(
            comparisons.c.base_revision_id == base_revision_id,
            comparisons.c.head_revision_id == head_revision_id,
        )
        .where(or_(m.status != "suggested", m.decided_at.is_not(None)))
        .order_by(m.decided_at.desc().nulls_last(), m.id.desc())
    )
    return list(conn.execute(q))


def insert_matches(
    conn: Connection, comparison_id: int, suggestions: tuple[Candidate, ...], carried: list[Row]
) -> None:
    fields = (
        "base_global_id", "head_global_id", "ifc_class", "confidence", "reasons_json",
        "status", "decided_by", "decided_at",
    )  # fmt: skip
    if carried:
        conn.execute(
            insert(identity_matches),
            [{"comparison_id": comparison_id, **{f: getattr(row, f) for f in fields}} for row in carried],
        )
    if suggestions:
        conn.execute(
            insert(identity_matches),
            [
                {
                    "comparison_id": comparison_id,
                    "base_global_id": c.base_global_id,
                    "head_global_id": c.head_global_id,
                    "ifc_class": c.ifc_class,
                    "confidence": c.confidence,
                    "reasons_json": c.reasons,
                }
                for c in suggestions
            ],
        )


def list_matches(conn: Connection, comparison_id: int) -> list[Row]:
    m = identity_matches.c
    q = select(identity_matches).where(m.comparison_id == comparison_id).order_by(m.confidence.desc(), m.id)
    return list(conn.execute(q))


def update_match(
    conn: Connection, comparison_id: int, match_id: int, *, status: str, user_id: int | None, at: datetime
) -> Row | None:
    m = identity_matches.c
    q = (
        update(identity_matches)
        .where(m.comparison_id == comparison_id, m.id == match_id)
        .values(status=status, decided_by=user_id, decided_at=at)
        .returning(*m)
    )
    return conn.execute(q).one_or_none()
