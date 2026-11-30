"""Finding regression across revisions (D-03): classify each finding by identity_key. Pure."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from axiom.findings import Finding, identity_key
from axiom.revision.diff import DiffResult

UNRESOLVED = frozenset({"error", "not_evaluated", "insufficient_data"})  # no verdict: not an issue (P15)


class HistoryFinding(Finding):
    """Finding with the model context needed to recompute its identity during comparison."""

    model_id: int


@dataclass(frozen=True)
class FindingEvent:
    event: str  # new | resolved | persistent | recurring | changed | uncertain
    identity_key: str
    rule_id: str
    global_id: str | None
    element_name: str | None
    severity: str
    note: str | None = None


def classify(
    current: Iterable[Finding],
    history: Sequence[Iterable[Finding]],
    d: DiffResult | None = None,
    evaluated: tuple[set[str], set[str]] | None = None,
    version_changed: Iterable[str] = (),
    *,
    partial: tuple[set[str], set[str]] = (set(), set()),
    aliases: Mapping[str, str] | None = None,
) -> tuple[FindingEvent, ...]:
    """history: reported findings of earlier revisions, oldest first; history[-1] is the compared one.
    evaluated: (rule ids run on base, rule ids run on head). A rule run on one side only cannot
    resolve or introduce a finding, so its events are uncertain.
    version_changed: rule ids whose version differs between the audits; their new/resolved/changed
    events may come from the rule, not the model, so they are uncertain.
    partial: (base, head) rule ids with not_evaluated rows; those rows are counted but not stored,
    so a finding of such a rule that appears or disappears may be that gap, not the model.
    aliases: base to head GlobalIds applied by diff. Matching history rows must carry a model_id."""
    changed_rules = set(version_changed)
    base_partial, head_partial = partial
    base_rules, head_rules = evaluated or (None, None)
    current = list(current)
    history = [tuple(_rekey(f, aliases) for f in rows) for rows in history] if aliases else history
    last = list(history[-1]) if history else []
    prev = {f.identity_key: f for f in last if f.status not in UNRESOLVED}
    earlier = {f.identity_key for h in history[:-1] for f in h if f.status not in UNRESOLVED}
    head_unresolved = _unresolved(current)
    base_unresolved = _unresolved(last)
    removed = {c.global_id for c in d.changes if c.kind == "removed"} if d else set()

    def uncertain(f: Finding) -> bool:
        return d is not None and (d.identity_unstable or f.global_id in d.uncertain_global_ids)

    events: list[FindingEvent] = []
    seen: set[str] = set()
    for f in (f for f in current if f.status not in UNRESOLVED):
        seen.add(f.identity_key)
        if uncertain(f):
            kind = "uncertain"
        elif base_rules is not None and f.rule_id not in base_rules:
            events.append(_event("uncertain", f, "rule_not_evaluated_in_base"))
            continue
        elif f.identity_key not in prev and (_blocked(f, base_unresolved) or f.rule_id in base_partial):
            note = (
                "rule_unresolved_in_base"
                if _blocked(f, base_unresolved)
                else "rule_partially_unresolved_in_base"
            )
            events.append(_event("uncertain", f, note))
            continue
        elif (p := prev.get(f.identity_key)) is not None:
            same = (p.status, p.severity, p.actual, p.evidence) == (
                f.status,
                f.severity,
                f.actual,
                f.evidence,
            )
            kind = "persistent" if same else "changed"
        else:
            kind = "recurring" if f.identity_key in earlier else "new"
        if kind not in {"persistent", "uncertain"} and f.rule_id in changed_rules:
            events.append(_event("uncertain", f, "rule_version_changed"))
            continue
        events.append(_event(kind, f))
    for key, p in prev.items():
        if key not in seen and head_rules is not None and p.rule_id not in head_rules:
            events.append(_event("uncertain", p, "rule_not_evaluated_in_head"))
        elif key not in seen and (
            _blocked(p, head_unresolved) or (p.rule_id in head_partial and p.global_id not in removed)
        ):
            note = (
                "rule_unresolved_in_head"
                if _blocked(p, head_unresolved)
                else "rule_partially_unresolved_in_head"
            )
            events.append(_event("uncertain", p, note))
        elif (
            key not in seen and p.rule_id in changed_rules and p.global_id not in removed and not uncertain(p)
        ):
            events.append(_event("uncertain", p, "rule_version_changed"))
        elif key not in seen:
            note = "element_removed" if p.global_id in removed else None
            events.append(_event("uncertain" if uncertain(p) else "resolved", p, note))
    return tuple(events)


def _rekey(finding: Finding, aliases: Mapping[str, str]) -> Finding:
    if finding.global_id is None or (head_id := aliases.get(finding.global_id)) is None:
        return finding
    if not isinstance(finding, HistoryFinding):
        raise ValueError("aliased history findings require a model_id")
    key = identity_key(finding.model_id, finding.rule_id, head_id, finding.issue_key)
    return finding.model_copy(update={"global_id": head_id, "identity_key": key})


def _unresolved(findings: Iterable[Finding]) -> set[tuple[str, str | None]]:
    return {(f.rule_id, f.global_id) for f in findings if f.status in UNRESOLVED}


def _blocked(f: Finding, unresolved: set[tuple[str, str | None]]) -> bool:
    """Same rule had no verdict on this element, or on the whole model (global_id None)."""
    return (f.rule_id, None) in unresolved or (f.rule_id, f.global_id) in unresolved


def _event(kind: str, f: Finding, note: str | None = None) -> FindingEvent:
    return FindingEvent(kind, f.identity_key, f.rule_id, f.global_id, f.element_name, f.severity, note)


@dataclass(frozen=True)
class Impact:
    """A finding event on an element that also changed: "material changed on C2 -> MAT-001 resolved"."""

    global_id: str
    element_name: str | None
    rule_id: str
    event: str
    paths: tuple[str, ...]  # change paths on the element; ("added",) / ("removed",) for whole elements


def impact(d: DiffResult, events: Iterable[FindingEvent]) -> tuple[Impact, ...]:
    paths: dict[str, list[str]] = {}
    for c in d.changes:
        paths.setdefault(c.global_id, []).append(c.path or c.kind)
    return tuple(
        Impact(e.global_id, e.element_name, e.rule_id, e.event, tuple(paths[e.global_id]))
        for e in events
        if e.event != "persistent" and e.global_id in paths
    )
