"""Acceptance gate (D-36): the delivery decision, derived from open findings and a project threshold.

Pure: no DB, no IFC. Decision words are their own vocabulary, distinct from finding statuses and
revision events.
A delivery is never `accepted` when the score or the client requirements (IDS) were not evaluated, or when
too few checks reached a verdict to support one.

Owner decision 2026-11-30: a fail from a `project_rule` or `heuristic` rule is Axiom guidance, not a
standard. It stays visible and counts as a comment (`accepted_with_comments`), never `rejected`. Only the
other sources (ISO 16739 schema, `ifc_spec` rules, IDS) can reject, and only for an open `fail` at
`GatePolicy.block_severity` or above. The default is `high` (owner decision 2026-12-27, D-63), so under the
default policy a `critical` or `high` fail, which includes every IDS requirement fail, rejects, and a
`medium` or lower fail is a comment. Owner decision 2026-12-05 (D-60): the
MHI is advisory, so a score under the floor is a comment, never a rejection.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Set
from dataclasses import dataclass

from axiom.findings import Finding, Severity

DECISIONS = ("accepted", "accepted_with_comments", "rejected", "undecided")
OPEN_STATUSES = ("fail", "warning")
_RANK = {s.value: i for i, s in enumerate(Severity)}  # critical = 0
VERDICTS = ("pass", "fail", "warning")
# shortcut: one global floor, not per project; move into GatePolicy (migration) when a BEP needs another
MIN_COVERAGE = 80.0  # % of checks that reached a verdict (MHI coverage)
SCHEMA_RELAXED_STAGES = ("concept", "design")  # owner decision P20/C2 (L2); unset stage stays strict
ADVISORY_KINDS = ("project_rule", "heuristic")  # RuleSource.kind values that never reject
# reference of a standards-pack rule: "<pack>@<version> [<status>] <spec>"
PACK_REFERENCE = re.compile(r"\S+@\S+ \[\w+\] ")
WHERE_RULE_LAYER = "express_rules"
ALWAYS_BLOCKING_SCHEMA = ("schema:IfcRoot.UR1",)  # duplicate GlobalIds break identity at any stage
_LEGACY_EMPTY_AGGREGATE = re.compile(
    r"With attribute:\n[^\n]*<(?:set|list|array|bag) \[[1-9]\d*:[^\]]+\][^\n]*\nValue:\n    \(\)\nNot valid\n"
    r"|For instance:\n    FILE_[\s\S]*\n    Current value type: EMPTY LIST\n"
)


@dataclass(frozen=True)
class GatePolicy:
    min_score: float = 80.0
    block_severity: str = "high"  # an open `fail` at this severity or above rejects the delivery
    require_ids: bool = True


def blocking_keys(
    findings: Iterable[tuple[str, str, str]], *, policy: GatePolicy, excluded: Set[str]
) -> tuple[str, ...]:
    limit = _RANK[policy.block_severity]
    return tuple(
        key
        for sev, status, key in findings
        if status == "fail" and _RANK[sev] <= limit and key not in excluded
    )


def decide(
    score: float | None,
    findings: Iterable[tuple[str, str, str]],
    *,
    waived: set[str],
    ids_checked: bool,
    coverage: float | None,
    policy: GatePolicy,
    completeness: dict | None,
    report_only: set[str] = frozenset(),
    advisory: set[str] = frozenset(),
) -> dict:
    """`findings` are (severity, status, identity_key); `waived` are keys the reviewer took as they are.
    `completeness` is the audit's frozen rule completeness (P15); None = legacy audit, rerun required.
    A waiver covers a raised finding only, never a check that did not reach a verdict.
    `report_only` keys are reported and counted but never block (P20/C2); so are `advisory` keys (fails of
    project_rule / heuristic rules, see `advisory_keys`)."""
    raised = [f for f in findings if f[1] in OPEN_STATUSES]
    open_ = [f for f in raised if f[2] not in waived]
    blocking = len(blocking_keys(raised, policy=policy, excluded=waived | report_only | advisory))
    report_only_keys = sorted(key for _, status, key in open_ if status == "fail" and key in report_only)
    below = score is not None and score < policy.min_score
    unchecked = policy.require_ids and not ids_checked
    thin = coverage is None or coverage < MIN_COVERAGE
    unresolved = None if completeness is None else completeness["unresolved_rule_ids"]

    counted = (("blocking_findings", blocking), ("schema_report_only", len(report_only_keys)))
    reasons: list[dict] = [{"code": code, "n": n} for code, n in counted if n]
    if below:
        reasons.append({"code": "score_below_minimum", "score": score, "minimum": policy.min_score})
    if unchecked:
        reasons.append({"code": "ids_not_evaluated"})
    if score is None:
        reasons.append({"code": "score_not_evaluated"})
    elif thin:
        reasons.append({"code": "coverage_below_minimum", "coverage": coverage, "minimum": MIN_COVERAGE})
    if unresolved is None:
        reasons.append({"code": "rerun_required"})
    elif unresolved:
        reasons.append({"code": "required_checks_incomplete", "n": len(unresolved), "rule_ids": unresolved})
    if open_:
        reasons.append({"code": "open_findings", "n": len(open_)})
    if len(raised) > len(open_):
        reasons.append({"code": "waived", "n": len(raised) - len(open_)})

    if blocking:
        decision = "rejected"
    elif unchecked or score is None or thin or unresolved is None or unresolved:
        decision = "undecided"
    else:  # a waiver or a score under the advisory floor is still a comment
        decision = "accepted_with_comments" if raised or below else "accepted"
    return {"decision": decision, "reasons": reasons, "report_only_keys": report_only_keys}


def advisory_keys(findings: Iterable, rule_kinds: dict[str, str]) -> set[str]:
    """Identity keys of fails whose rule is Axiom guidance; `rule_kinds` maps rule id -> source kind.
    A rule with no known kind stays blocking."""
    return {
        f.identity_key for f in findings if f.status == "fail" and rule_kinds.get(f.rule_id) in ADVISORY_KINDS
    }


def ids_evaluated(
    counts: dict[str, dict[str, int]], rules: Iterable[dict] = (), version_mismatch: str | None = None
) -> bool:
    """True when the IDS reached a verdict; all not_applicable is not a check. With a customer IDS among
    the audit's `rules`, only its own specifications count (a passing pack rule does not stand in), and a
    `version_mismatch` (no customer requirement targets the model's schema) is never a check."""
    if version_mismatch:
        return False
    customer = {
        r["id"]
        for r in rules
        if (src := r.get("source") or {}).get("kind") == "ids"
        and not PACK_REFERENCE.match(src.get("reference") or "")
    }
    wanted = customer or {rule for rule in counts if rule.startswith("IDS:")}
    return any(counts.get(rule, {}).get(s, 0) for rule in wanted for s in VERDICTS)


def schema_blocks(stage: str | None) -> bool:
    """Whether exporter where-rule findings block at this delivery stage."""
    return stage not in SCHEMA_RELAXED_STAGES


def _empty_aggregate(evidence: dict) -> bool:
    if "empty_aggregate" in evidence:
        return evidence["empty_aggregate"] is True
    # Older audits retained example messages only. They can establish the cause if none were omitted.
    examples = evidence.get("examples") or ()
    return (
        evidence.get("layer") == "schema"
        and bool(examples)
        and (
            len(examples) == evidence.get("instances")
            and all(_LEGACY_EMPTY_AGGREGATE.fullmatch(m) for m in examples)
        )
    )


def is_report_only_schema(rule_id: str, issue_key: str, evidence: dict, stage: str | None) -> bool:
    if rule_id != "IFC-SCHEMA" or issue_key in ALWAYS_BLOCKING_SCHEMA:
        return False
    return _empty_aggregate(evidence) or (
        not schema_blocks(stage) and evidence.get("layer") == WHERE_RULE_LAYER
    )


def schema_report_only_keys(findings: Iterable[Finding], stage: str | None) -> set[str]:
    return {
        f.identity_key for f in findings if is_report_only_schema(f.rule_id, f.issue_key, f.evidence, stage)
    }
