"""Compare two audited revisions of one model: element diff + finding events, persisted (P06, D-16)."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, Row

from axiom.repo import audits as audit_repo
from axiom.repo import browse as browse_repo
from axiom.repo import comparisons as repo
from axiom.revision import DiffResult, FindingEvent, classify, diff, impact
from axiom.revision.match import suggest_with_ambiguity
from axiom.revision.regression import UNRESOLVED, HistoryFinding
from axiom.score.requirement_set import requirement_set
from axiom.services.revisions import load_snapshot

log = logging.getLogger(__name__)
MATCH_DECISIONS = {"confirm": "confirmed", "reject": "rejected", "clear": "suggested"}


@dataclass(frozen=True)
class ComparisonResult:
    comparison_id: int
    base_revision_id: int
    head_revision_id: int
    diff: DiffResult
    events: tuple[FindingEvent, ...]
    summary: dict


def compare(engine: Engine, base_revision_id: int, head_revision_id: int) -> ComparisonResult:
    """Uses the latest audit of each revision; history = latest audits of all audited revisions up to base."""
    with engine.connect() as conn:
        base, head = repo.revision_row(conn, base_revision_id), repo.revision_row(conn, head_revision_id)
        if base.model_id != head.model_id:
            raise ValueError("revisions must belong to the same model")
        base_run, head_run = _audit(conn, base_revision_id), _audit(conn, head_revision_id)
        history = [
            audit_repo.load_findings(conn, _audit(conn, r).id)
            for r in repo.audited_revisions(conn, base.model_id, base.seq)
        ]
        current = audit_repo.load_findings(conn, head_run.id)
        confirmed, rejected = _match_decisions(repo.match_decisions(conn, base_revision_id, head_revision_id))
    old, new = load_snapshot(engine, base_revision_id), load_snapshot(engine, head_revision_id)
    aliases = {m.base_global_id: m.head_global_id for m in confirmed}
    d = diff(old, new, aliases)
    applied_aliases = d.applied_aliases
    if applied_aliases:
        history = [
            tuple(
                HistoryFinding(model_id=base.model_id, **f.model_dump())
                if f.global_id in applied_aliases
                else f
                for f in findings
            )
            for findings in history
        ]
    suggestions, ambiguous = suggest_with_ambiguity(old, new, d, exclude=frozenset(rejected))
    occupied_bases = aliases.keys() | {m.base_global_id for m in suggestions}
    carried = confirmed + _rejections_to_copy(rejected, occupied_bases)
    evaluated = (_evaluated(base_run.summary_json["counts"]), _evaluated(head_run.summary_json["counts"]))
    partial = (_partial(base_run.summary_json["counts"]), _partial(head_run.summary_json["counts"]))
    events = classify(
        current,
        history,
        d,
        evaluated,
        _version_changed(base_run, head_run),
        partial=partial,
        aliases=applied_aliases,
    )
    summary = _summary(d, events, base_run, head_run)
    summary["identity"] = {"suggested": len(suggestions), "confirmed": len(confirmed), "ambiguous": ambiguous}
    row = {
        "base_revision_id": base_revision_id,
        "head_revision_id": head_revision_id,
        "base_audit_run_id": base_run.id,
        "head_audit_run_id": head_run.id,
        "identity_unstable": d.identity_unstable,
        "summary_json": summary,
    }
    with engine.begin() as conn:
        cid = repo.insert_comparison(conn, row, d.changes, events)
        repo.insert_matches(conn, cid, suggestions, carried)
    log.info("comparison %s: %s", cid, summary["events"])
    return ComparisonResult(cid, base_revision_id, head_revision_id, d, events, summary)


def _match_decisions(decisions: list[Row]) -> tuple[list[Row], dict[tuple[str, str], Row]]:
    """Use the latest decision per pair and resolve conflicts in favour of newer confirmations."""
    seen: set[tuple[str, str]] = set()
    base_ids: set[str] = set()
    head_ids: set[str] = set()
    confirmed = []
    rejected = {}
    for m in decisions:
        pair = (m.base_global_id, m.head_global_id)
        if pair in seen:
            continue
        seen.add(pair)
        if m.status == "rejected":
            rejected[pair] = m
        elif (
            m.status == "confirmed" and m.base_global_id not in base_ids and m.head_global_id not in head_ids
        ):
            confirmed.append(m)
            base_ids.add(m.base_global_id)
            head_ids.add(m.head_global_id)
    return confirmed, rejected


def _rejections_to_copy(rejected: dict[tuple[str, str], Row], occupied_bases: set[str]) -> list[Row]:
    """Keep the newest rejection for each available base ID."""
    copied = {}
    for m in rejected.values():
        if m.base_global_id not in occupied_bases:
            copied.setdefault(m.base_global_id, m)
    return list(copied.values())


def list_matches(engine: Engine, comparison_id: int) -> list[dict]:
    with engine.connect() as conn:
        if not 0 < comparison_id < 2**63 or browse_repo.get_comparison(conn, comparison_id) is None:
            raise LookupError("comparison not found")
        return [_match_out(m) for m in repo.list_matches(conn, comparison_id)]


def decide_match(
    engine: Engine, comparison_id: int, match_id: int, decision: str, user_id: int | None
) -> dict:
    if not (0 < comparison_id < 2**63 and 0 < match_id < 2**63):
        raise LookupError("identity match not found")
    with engine.begin() as conn:
        # A clear is an explicit decision, so its timestamp supersedes older copied decisions.
        row = repo.update_match(
            conn,
            comparison_id,
            match_id,
            status=MATCH_DECISIONS[decision],
            user_id=user_id,
            at=datetime.now(UTC),
        )
        if row is None:
            raise LookupError("identity match not found")
        return _match_out(row)


def _match_out(row: Row) -> dict:
    return {
        "id": row.id,
        "base_global_id": row.base_global_id,
        "head_global_id": row.head_global_id,
        "ifc_class": row.ifc_class,
        "confidence": row.confidence,
        "reasons": row.reasons_json,
        "status": row.status,
        "decided_at": row.decided_at,
    }


def compare_with_previous(engine: Engine, revision_id: int) -> ComparisonResult | None:
    """Compare against the previous revision of the same model, if there is one with an audit."""
    with engine.connect() as conn:
        rev = repo.revision_row(conn, revision_id)
        prev = repo.previous_revision_id(conn, rev.model_id, rev.seq)
        if prev is None or repo.latest_audit(conn, prev) is None:
            return None
    return compare(engine, prev, revision_id)


def load_events(engine: Engine, comparison_id: int) -> tuple[FindingEvent, ...]:
    with engine.connect() as conn:
        return repo.load_events(conn, comparison_id)


def _partial(counts: dict) -> set[str]:
    """Rules with not_evaluated rows, which are counted but never stored as findings."""
    return {rid for rid, c in counts.items() if c.get("not_evaluated")}


def _evaluated(counts: dict) -> set[str]:
    """Rule ids that reached at least one verdict or explicit applicability (P15)."""
    return {rid for rid, c in counts.items() if any(n for s, n in c.items() if s not in UNRESOLVED)}


def _version_changed(base_run, head_run) -> set[str]:
    base, head = ({m["id"]: m["version"] for m in r.summary_json["rules"]} for r in (base_run, head_run))
    return {k for k, v in head.items() if base.get(k, v) != v}


def _audit(conn: Connection, revision_id: int):
    run = repo.latest_audit(conn, revision_id)
    if run is None:
        raise ValueError(f"revision {revision_id} has no audit; run `axiom audit` first")
    return run


def _summary(d: DiffResult, events: tuple[FindingEvent, ...], base_run, head_run) -> dict:
    by_class: dict[str, Counter] = defaultdict(Counter)
    for c in d.changes:
        by_class[c.ifc_class][c.kind] += 1
    return {
        "changes": dict(Counter(c.kind for c in d.changes)),
        "changes_by_class": {k: dict(v) for k, v in sorted(by_class.items())},
        "events": dict(Counter(e.event for e in events)),
        "mhi": _mhi_delta(base_run.summary_json, head_run.summary_json),
        "impact": [asdict(i) | {"paths": list(i.paths)} for i in impact(d, events)],
        # events across different rule sets or IDS files mix "fixed" with "no longer checked"
        "ids_mismatch": base_run.ids_hash != head_run.ids_hash,
        "ruleset_mismatch": base_run.ruleset_version != head_run.ruleset_version,
        "unstable_classes": list(d.unstable_classes),
        "uncertain_global_ids": sorted(d.uncertain_global_ids),
    }


def _mhi_delta(base_summary: dict, head_summary: dict) -> dict:
    """Score delta plus per-dimension contribution delta (points of MHI each dimension moved).
    Scores from different requirement sets are not comparable (G-06): no delta, sets reported."""
    base, head = base_summary["mhi"], head_summary["mhi"]
    sets = [requirement_set(s.get("reproducibility")) for s in (base_summary, head_summary)]
    ids = [s and s["id"] for s in sets]
    b, h = base["score"], head["score"]
    if ids[0] != ids[1]:
        return {
            "base": b,
            "head": h,
            "delta": None,
            "dimensions": {},
            "requirement_sets": ids,
            "comparable": False,
        }
    dims = {
        k: round(head["dimensions"][k]["contribution"] - base["dimensions"][k]["contribution"], 6)
        for k in head["dimensions"]
        if k in base["dimensions"]
    }
    return {
        "base": b,
        "head": h,
        "delta": None if b is None or h is None else round(h - b, 6),
        "dimensions": dims,
        "requirement_sets": ids,
        "comparable": True,
    }
