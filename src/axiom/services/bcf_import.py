"""BCF topics into the issue workflow: match to Axiom issues by topic GUID, else create; keep every GUID."""

from __future__ import annotations

import datetime
import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy import Connection, Engine

from axiom.jobs import isolated
from axiom.repo import issues as repo
from axiom.report.bcf import AUTHOR, NAMESPACE, topic_guid
from axiom.report.bcf_import import BcfTopic
from axiom.services import issues
from axiom.services.clash import issue_key as clash_issue_key

# Explicit table, lower-cased and whitespace-folded. The first five are what Axiom exports; the rest are
# common aliases from other tools. Anything else (e.g. "Resolved") leaves the state alone and is reported.
STATUS_TO_STATE = {
    "open": "open",
    "new": "open",
    "reopened": "open",
    "in progress": "in_progress",
    "active": "in_progress",
    "assigned": "in_progress",
    "disputed": "disputed",
    "accepted": "accepted",
    "closed": "closed",
}
NOTE_MAX = 2000
IMPORTED = " (imported)"
FIELD_COMMENT, FIELD_ELEMENT = "comment", "element"


@dataclass(frozen=True)
class _Ctx:
    axiom: dict[str, str]
    known: set[str]
    author: str | None
    report: dict
    may_waive: bool
    mark_imported: bool


def _foreign_key(guid: str) -> str:
    return hashlib.sha1(f"bcf:{guid}".encode(), usedforsecurity=False).hexdigest()


def _axiom_topics(conn: Connection, model_id: int) -> dict[str, str]:
    """topic GUID -> issue identity key, for every topic Axiom could have exported for this model."""
    out = {topic_guid(k): k for k in repo.finding_keys(conn, model_id)}
    out.update({topic_guid(i.identity_key): i.identity_key for i in repo.list_issues(conn, model_id)})
    for r in repo.clash_pairs(conn, model_id):
        for prefix in ("clash", "clearance"):
            out[topic_guid(f"{prefix}:{r.a_global_id}:{r.b_global_id}")] = clash_issue_key(r.clash_key)
    return out


def import_bcf(
    engine: Engine,
    model_id: int,
    data: bytes,
    author: str | None = None,
    *,
    may_waive: bool = True,
    mark_imported: bool = False,
) -> dict:
    version, topics = isolated.call("axiom.report.bcf_import:parse_bcf", data)  # before any DB work
    report = {
        "version": version, "topics": len(topics), "created": 0, "updated": 0, "comments_added": 0,
        "unmatched_elements": [], "unknown_status": [],
    }  # fmt: skip
    with engine.connect() as conn:
        issues._model(conn, model_id)
        axiom = _axiom_topics(conn, model_id)
        known = repo.known_global_ids(conn, model_id, sorted({g for t in topics for g in t.ifc_guids}))
    if not may_waive:
        _refuse_waivers(engine, model_id, topics, axiom)  # before the first write
    ctx = _Ctx(axiom, known, author, report, may_waive, mark_imported)
    for t in topics:
        _apply(engine, model_id, t, ctx)
    return report


def _key(t: BcfTopic, axiom: dict[str, str]) -> str:
    return axiom.get(t.guid) or _foreign_key(t.guid)


def _state(t: BcfTopic) -> str | None:
    return STATUS_TO_STATE.get(" ".join((t.status or "").lower().split()))


def _refuse_waivers(engine: Engine, model_id: int, topics: list[BcfTopic], axiom: dict[str, str]) -> None:
    with engine.connect() as conn:
        current = repo.current(conn, model_id, [_key(t, axiom) for t in topics])
    for t in topics:
        row, state = current.get(_key(t, axiom)), _state(t)
        if state and issues.is_waiver_change(row.state if row else "open", state):
            raise issues.WaiverForbidden


def _fields(t: BcfTopic, existing: bool, report: dict) -> dict:
    fields: dict = {}
    state = _state(t)
    if state:
        fields["state"] = state
    elif t.status:
        report["unknown_status"].append({"topic": t.guid, "status": t.status})
    if t.assignee:
        fields["assignee"] = t.assignee
    if t.due_date:
        fields["due_date"] = t.due_date
    if not existing:
        fields["note"] = "\n".join(x for x in (t.title, t.description) if x)[:NOTE_MAX] or None
        fields.setdefault("state", "open")
    return fields


def _apply(engine: Engine, model_id: int, t: BcfTopic, ctx: _Ctx) -> None:
    axiom, known, author, report = ctx.axiom, ctx.known, ctx.author, ctx.report
    matched = t.guid in axiom  # an Axiom-exported topic counts as updated even before it had an issue row
    key = _key(t, axiom)
    with engine.connect() as conn:
        existing = key in repo.current(conn, model_id, [key])
    fields = _fields(t, existing, report)
    if fields:
        issues.update(engine, model_id, [key], fields, author=author, may_waive=ctx.may_waive)
    report["updated" if matched or existing else "created"] += 1
    with engine.begin() as conn:
        rows = _comment_rows(conn, model_id, key, t, ctx.mark_imported) + _element_rows(
            conn, model_id, key, t
        )
        repo.insert_events(conn, rows)
    report["comments_added"] += sum(r["field"] == FIELD_COMMENT for r in rows)
    report["unmatched_elements"] += [{"topic": t.guid, "ifc_guid": g} for g in t.ifc_guids if g not in known]


def _comment_rows(conn: Connection, model_id: int, key: str, t: BcfTopic, mark: bool) -> list[dict]:
    """Comments not seen before. Axiom's own exported comments (stable GUIDs) and repeats are skipped."""
    n = repo.event_count(conn, model_id, key)
    own = {str(uuid.uuid5(NAMESPACE, f"{t.guid}:event:{i}")) for i in range(n + 1)}
    own.add(str(uuid.uuid5(NAMESPACE, f"{t.guid}:note")))
    seen = {(e.author, e.new) for e in repo.events_of(conn, model_id, key, (FIELD_COMMENT,))}
    rows = []
    for c in t.comments:
        author = c.author
        if mark and author and not author.endswith(IMPORTED):  # a file cannot speak as a signed-in user
            author += IMPORTED
        if not c.text or c.guid in own or c.author == AUTHOR or {(c.author, c.text), (author, c.text)} & seen:
            continue
        seen.add((author, c.text))
        rows.append(_event(model_id, key, FIELD_COMMENT, c.text, author=author, at=c.at))
    return rows


def _element_rows(conn: Connection, model_id: int, key: str, t: BcfTopic) -> list[dict]:
    seen = {e.new for e in repo.events_of(conn, model_id, key, (FIELD_ELEMENT,))}
    return [
        _event(model_id, key, FIELD_ELEMENT, g, author=None, at=None) for g in t.ifc_guids if g not in seen
    ]


def _event(model_id: int, key: str, field: str, new: str, *, author: str | None, at) -> dict:
    return {
        "model_id": model_id, "identity_key": key, "field": field, "old": None, "new": new,
        "author": author, "at": at or datetime.datetime.now(datetime.UTC),
    }  # fmt: skip
