"""Required-rule completeness (P15): did every required rule reach a verdict or an explicit applicability?

Separate from the score: the score stays pass / (pass + fail); completeness says whether the score
covers everything that had to be checked. Pure.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

UNRESOLVED = ("error", "not_evaluated", "insufficient_data")


def rule_completeness(counts: Mapping[str, Mapping[str, int]], required_rule_ids: Iterable[str]) -> dict:
    """A required rule is resolved when it ran, produced results, and none of them is unresolved.
    All not_applicable is an explicit applicability result, so it is resolved; an empty result is not."""
    required = sorted(set(required_rule_ids))
    reasons: list[dict] = []
    for rid in required:
        c = counts.get(rid)
        if c is None:
            reasons.append({"rule_id": rid, "code": "not_run"})
        elif not any(c.values()):
            reasons.append({"rule_id": rid, "code": "no_result"})
        else:
            reasons += [{"rule_id": rid, "code": s, "n": c[s]} for s in UNRESOLVED if c.get(s)]
    return {
        "complete": not reasons,
        "required_rule_ids": required,
        "unresolved_rule_ids": sorted({r["rule_id"] for r in reasons}),
        "reasons": reasons,
        "counts": {rid: dict(counts.get(rid, {})) for rid in required},
    }
