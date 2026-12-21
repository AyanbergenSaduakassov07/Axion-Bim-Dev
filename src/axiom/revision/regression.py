"""Finding regression across revisions (D-03): classify each finding by identity_key. Pure."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from axiom.findings import Finding, identity_key
from axiom.revision.diff import DiffResult

UNRESOLVED = frozenset({"error", "not_evaluated", "insufficient_data"})  # no verdict: not an issue (P15)
FindingEventKind = Literal["new", "resolved", "withdrawn", "persistent", "recurring", "changed", "uncertain"]


class HistoryFinding(Finding):
    """Finding with the model context needed to recompute its identity during comparison."""

    model_id: int


@dataclass(frozen=True)
class FindingEvent:
    event: FindingEventKind
    identity_key: str
    rule_id: str
    global_id: str | None
    element_name: str | None
    severity: str
    note: str | None = None


# STEP ids and the validator text that quotes them change on every re-export.
_VOLATILE_EVIDENCE = frozenset({"step_ids", "examples"})


def _stable(evidence: dict | None) -> dict:
    return {k: v for k, v in (evidence or {}).items() if k not in _VOLATILE_EVIDENCE}


def classify(
    current: Iterable[Finding],
    history: Sequence[Iterable[Finding]],
    d: DiffResult | None = None,
    evaluated: tuple[set[str], set[str]] | None = None,
    version_changed: Iterable[str] = (),
    *,
    partial: tuple[set[str], set[str]] | None = None,
    aliases: Mapping[str, str] | None = None,
) -> tuple[FindingEvent, ...]:
    """history: reported findings of earlier revisions, oldest first; history[-1] is the compared one.
    evaluated: (rule ids run on base, rule ids run on head). A rule run on one side only cannot
    resolve or introduce a finding, so its events are uncertain.
    version_changed: rule ids whose version differs between the audits; their new/resolved/changed
    events may come from the rule, not the model, so they are uncertain.
    partial: (base, head) rule ids with not_evaluated rows; those rows are counted but not stored,
    so a finding of such a rule that appears or disappears may be that gap, not the model.
    aliases: base to head GlobalIds applied by diff. Matching history rows must carry a model_id.
    A finding on a removed element is `withdrawn`: the element left, the issue was not fixed (P23 Q4)."""
    changed_rules = set(version_changed)
    base_partial, head_partial = partial or (set(), set())
    base_rules, head_rules = evaluated or (None, None)
    current = list(current)
    history = [tuple(_rekey(f, aliases) for f in rows) for rows in history] if aliases else history
    last = list(history[-1]) if history else []
    prev = {f.identity_key: f for f in last if f.status not in UNRESOLVED}
    earlier = {f.identity_key for h in history[:-1] for f in h if f.status not in UNRESOLVED}
    events = _head_events(
        current,
        prev,
        earlier,
        d,
        base_rules=base_rules,
        base_unresolved=_unresolved(last),
        base_partial=base_partial,
        changed_rules=changed_rules,
    )
    seen = {e.identity_key for e in events}
    removed = {c.global_id for c in d.changes if c.kind == "removed"} if d else set()
    head_unresolved = _unresolved(current)
    events.extend(
        _missing_event(
            p,
            d,
            removed,
            head_rules=head_rules,
            head_unresolved=head_unresolved,
            head_partial=head_partial,
            changed_rules=changed_rules,
        )
        for key, p in prev.items()
        if key not in seen
    )
    return tuple(events)


def _head_events(
    current: Iterable[Finding],
    prev: dict[str, Finding],
    earlier: set[str],
    d: DiffResult | None,
    *,
    base_rules: set[str] | None,
    base_unresolved: set[tuple[str, str | None]],
    base_partial: set[str],
    changed_rules: set[str],
) -> list[FindingEvent]:
    events = []
    for f in (f for f in current if f.status not in UNRESOLVED):
        if _uncertain(f, d):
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
            same = (p.status, p.severity, p.actual, _stable(p.evidence)) == (
                f.status,
                f.severity,
                f.actual,
                _stable(f.evidence),
            )
            kind = "persistent" if same else "changed"
        else:
            kind = "recurring" if f.identity_key in earlier else "new"
        if kind not in {"persistent", "uncertain"} and f.rule_id in changed_rules:
            events.append(_event("uncertain", f, "rule_version_changed"))
            continue
        events.append(_event(kind, f))
    return events


def _missing_event(
    f: Finding,
    d: DiffResult | None,
    removed: set[str],
    *,
    head_rules: set[str] | None,
    head_unresolved: set[tuple[str, str | None]],
    head_partial: set[str],
    changed_rules: set[str],
) -> FindingEvent:
    element_removed = f.global_id in removed
    uncertain = _uncertain(f, d)
    if element_removed and not uncertain:
        return _event("withdrawn", f, "element_removed")
    if head_rules is not None and f.rule_id not in head_rules:
        return _event("uncertain", f, "rule_not_evaluated_in_head")
    blocked = _blocked(f, head_unresolved)
    if blocked or (f.rule_id in head_partial and not element_removed):
        note = "rule_unresolved_in_head" if blocked else "rule_partially_unresolved_in_head"
        return _event("uncertain", f, note)
    if uncertain:
        return _event("uncertain", f, "element_removed" if element_removed else None)
    if f.rule_id in changed_rules:
        return _event("uncertain", f, "rule_version_changed")
    return _event("resolved", f)


def _uncertain(f: Finding, d: DiffResult | None) -> bool:
    return d is not None and (d.identity_unstable or f.global_id in d.uncertain_global_ids)


def _rekey(finding: Finding, aliases: Mapping[str, str]) -> Finding:
    if finding.global_id is None or (head_id := aliases.get(finding.global_id)) is None:
        return finding
    if not isinstance(finding, HistoryFinding):
        raise ValueError("aliased history findings require a model_id")
    key = identity_key(finding.model_id, finding.rule_id, head_id, finding.issue_key)
    return finding.model_copy(update={"global_id": head_id, "identity_key": key})


def _unresolved(findings: Iterable[Finding]) -> set[tuple[str, str | None]]:
    out: set[tuple[str, str | None]] = set()
    for f in findings:
        if f.status not in UNRESOLVED:
            continue
        # a folded row (global_id None + element_ids) blocks only the elements it lists
        ids = f.evidence.get("element_ids") if f.global_id is None else None
        out.update((f.rule_id, gid) for gid in ids) if ids else out.add((f.rule_id, f.global_id))
    return out


def _blocked(f: Finding, unresolved: set[tuple[str, str | None]]) -> bool:
    """Same rule had no verdict on this element, or on the whole model (global_id None)."""
    return (f.rule_id, None) in unresolved or (f.rule_id, f.global_id) in unresolved


def _event(kind: FindingEventKind, f: Finding, note: str | None = None) -> FindingEvent:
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
