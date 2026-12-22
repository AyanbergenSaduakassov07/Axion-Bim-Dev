"""Model Health Index v2 (credibility plan §2, D-60). Pure: audit counts + findings + config -> MhiResult.

Each requirement (rule) counts once: c_r = passed / (passed + failed + warnings), a warning is a miss; a
model-level rule is 0 or 1. A dimension is the obligation-weighted mean of its requirements
(normative 3, customer IDS 2, Axiom guidance 1). The MHI is advisory: the gate never rejects on it.
`score_low` / `score_high` count unevaluated checks as failed / passed, so missing evidence widens the
interval instead of disappearing.
not_evaluated / error count toward coverage only; not_applicable is neither scored nor a coverage gap.
Null dimensions give their weight to the rest. `blocked` records the gate's blockers at audit time.
Each dimension reports the elements its rules applied to; `entity_coverage` is the share of model elements
class-specific checks reached, and below 50 % the result is labelled `partial`.
shortcut: lower bound from per-rule counts (widest class-scoped rule, capped at model size); a
per-element applicability set needs engine.py.
"""

from __future__ import annotations

import math
from collections.abc import Set
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from axiom.findings import Finding
from axiom.score.gate import GatePolicy, advisory_keys, blocking_keys, schema_report_only_keys

STATUSES = ("pass", "fail", "warning", "not_evaluated", "insufficient_data", "error")
UNEVALUATED = ("not_evaluated", "insufficient_data", "error")  # coverage denominator only
# bSI rules deliberately outside every dimension (no quality signal); no "not mapped" note for them
INTENTIONALLY_UNSCORED = frozenset({"bSI-RFT000", "bSI-TAS000"})
MODEL_LEVEL_RULES = ("IFC-SCHEMA",)  # counts are schema issues, not elements
PARTIAL_BELOW = 50.0  # % entity coverage under which the MHI is labelled partial
PARTIAL = "partial"
CATCH_ALL_CLASS = "IfcElement"  # a rule on the root product class reaches nearly every element
OBLIGATION = {"ifc_spec": 3, "ids": 2, "project_rule": 1, "heuristic": 1}
NORMATIVE_PREFIXES = ("IFC-SCHEMA", "bSI-")  # ISO 16739 schema and buildingSMART normative rules


def obligation(rule_id: str, kind: str | None, stated: int | None = None) -> int:
    """Weight of a requirement from its source: a value the source states (pack metadata, D-61) wins,
    then normative prefixes, then IDS 2, then the source kind."""
    if stated in (1, 2, 3):
        return stated
    if rule_id.startswith(NORMATIVE_PREFIXES):
        return 3
    if rule_id.startswith("IDS:"):
        return 2
    return OBLIGATION.get(kind or "", 2)  # an unknown source is not trusted as guidance-only


def class_scoped_rules(rules) -> frozenset[str]:  # noqa: ANN001 - RuleMeta-like: .id, .applies_to
    """Ids of rules aimed at specific IFC classes (not IfcElement catch-alls, model-wide or schema rules)."""
    return frozenset(r.id for r in rules if r.applies_to and CATCH_ALL_CLASS not in r.applies_to)


class ScoringConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: str
    weights: dict[str, float]
    rules: dict[str, str]  # fnmatch pattern -> dimension, first match wins

    @model_validator(mode="after")
    def _check(self) -> ScoringConfig:
        if not math.isclose(sum(self.weights.values()), 1.0, abs_tol=1e-9):
            raise ValueError(f"weights must sum to 1, got {sum(self.weights.values())}")
        if unknown := set(self.rules.values()) - set(self.weights):
            raise ValueError(f"rules map to unknown dimension(s): {sorted(unknown)}")
        return self

    def dimension_of(self, rule_id: str) -> str | None:
        return next((d for pat, d in self.rules.items() if fnmatchcase(rule_id, pat)), None)


def load_config(path: Path | None = None) -> ScoringConfig:
    src = Path(path) if path else files("axiom.score") / "config" / "default.yaml"
    return ScoringConfig(**yaml.safe_load(src.read_text()))


@dataclass(frozen=True)
class DimensionScore:
    score: float | None  # 0..100, None = nothing evaluated
    passed: int
    failed: int
    warnings: int
    not_evaluated: int
    errors: int
    weight: float
    effective_weight: float
    contribution: float
    insufficient_data: int = 0  # a prerequisite was absent; old summaries lack it
    applicable_elements: int | None = None  # widest rule's elements in this dimension; None = unknown
    model_elements: int | None = None

    @property
    def coverage(self) -> float | None:
        evaluated = self.passed + self.failed + self.warnings
        total = evaluated + self.not_evaluated + self.insufficient_data + self.errors
        return 100 * evaluated / total if total else None


@dataclass(frozen=True)
class MhiResult:
    score: float | None
    coverage: float | None
    blocked: bool
    blocking: tuple[str, ...]  # identity keys of gate-blocking failures at audit time
    dimensions: dict[str, DimensionScore]
    notes: tuple[str, ...]
    config_version: str
    entity_coverage: float | None = None  # share of model elements reached by class-specific checks
    label: str | None = None  # "partial" when entity_coverage < PARTIAL_BELOW
    score_low: float | None = None  # unevaluated checks counted as failed
    score_high: float | None = None  # unevaluated checks counted as passed


def _compliance(rule_id: str, c: dict[str, int]) -> tuple[float | None, float, float] | None:
    """(point, low, high) compliance of one requirement; None when it has no verdict and no gap."""
    ok, bad = c.get("pass", 0), c.get("fail", 0) + c.get("warning", 0)
    gap = sum(c.get(s, 0) for s in UNEVALUATED)
    if rule_id in MODEL_LEVEL_RULES:  # counts are schema issues, so the model passes or it does not
        ok, bad, gap = (0, 1, 0) if bad else (int(ok > 0), 0, int(gap > 0 and not ok))
    total = ok + bad + gap
    if not total:
        return None
    point = ok / (ok + bad) if ok + bad else None
    return point, ok / total, (ok + gap) / total


def _weighted(items: list[tuple[int, float]]) -> float | None:
    total = sum(k for k, _ in items)
    return math.fsum(k * v for k, v in items) / total if total else None


def _applied(c: dict[str, int], cap: int | None) -> int:
    """Elements one rule reached: every verdict except not_applicable, capped at the model size."""
    n = sum(v for s, v in c.items() if s != "not_applicable")
    return n if cap is None else min(n, cap)


def compute_mhi(
    counts: dict[str, dict[str, int]],
    findings: tuple[Finding, ...],
    cfg: ScoringConfig,
    model_elements: int | None = None,
    class_scoped: frozenset[str] = frozenset(),
    *,
    rule_kinds: dict[str, str] | None = None,
    rule_obligations: dict[str, int] | None = None,
    stage: str | None = None,
    policy: GatePolicy | None = None,
    waived: Set[str] = frozenset(),
) -> MhiResult:
    tallies = {d: dict.fromkeys(STATUSES, 0) for d in cfg.weights}
    reach = dict.fromkeys(cfg.weights, 0)
    notes = []
    class_reach: int | None = None  # None = no class-scoped rule ran
    kinds = rule_kinds or {}
    point = {d: [] for d in cfg.weights}
    bounds = {d: [] for d in cfg.weights}
    for rule_id, c in sorted(counts.items()):
        dim = cfg.dimension_of(rule_id)
        if dim is None:
            if rule_id not in INTENTIONALLY_UNSCORED:
                notes.append(f"rule {rule_id} is not mapped to a dimension; not scored")
            continue
        for s in STATUSES:
            tallies[dim][s] += c.get(s, 0)
        if (comp := _compliance(rule_id, c)) is not None:
            k = obligation(rule_id, kinds.get(rule_id), (rule_obligations or {}).get(rule_id))
            if comp[0] is not None:
                point[dim].append((k, comp[0]))
            bounds[dim].append((k, comp[1], comp[2]))
        if rule_id not in MODEL_LEVEL_RULES:
            n = _applied(c, model_elements)
            reach[dim] = max(reach[dim], n)
            if rule_id in class_scoped:
                class_reach = max(class_reach or 0, n)
    raw = {d: _weighted(point[d]) for d in cfg.weights}
    live = sum(cfg.weights[d] for d, s in raw.items() if s is not None)
    dims = {
        d: _dimension(tallies[d], raw[d], cfg.weights[d], live, applicable=reach[d], model=model_elements)
        for d in cfg.weights
    }
    cover = 100 * class_reach / model_elements if model_elements and class_reach is not None else None
    notes += [f"{d}: nothing evaluated, weight redistributed" for d, s in raw.items() if s is None]
    blocking = blocking_keys(
        ((f.severity, f.status, f.identity_key) for f in findings),
        policy=policy or GatePolicy(),
        excluded=waived | schema_report_only_keys(findings, stage) | advisory_keys(findings, kinds),
    )
    evaluated = sum(t["pass"] + t["fail"] + t["warning"] for t in tallies.values())
    total = evaluated + sum(t[s] for t in tallies.values() for s in UNEVALUATED)
    return MhiResult(
        score=round(math.fsum(x.contribution for x in dims.values()), 6) if live else None,
        coverage=100 * evaluated / total if total else None,
        blocked=bool(blocking),
        blocking=blocking,
        dimensions=dims,
        notes=tuple(notes),
        config_version=cfg.version,
        entity_coverage=cover,
        label=PARTIAL if cover is not None and cover < PARTIAL_BELOW else None,
        score_low=_bound(bounds, cfg.weights, 1),
        score_high=_bound(bounds, cfg.weights, 2),
    )


def _bound(bounds: dict[str, list], weights: dict[str, float], i: int) -> float | None:
    """Dimension weights over every dimension that had a requirement, evaluated or not."""
    dims = {d: _weighted([(b[0], b[i]) for b in items]) for d, items in bounds.items() if items}
    live = sum(weights[d] for d in dims)
    return round(100 * math.fsum(weights[d] * v for d, v in dims.items()) / live, 6) if live else None


def _dimension(
    t: dict[str, int], s: float | None, weight: float, live: float, *, applicable: int, model: int | None
) -> DimensionScore:
    eff = weight / live if s is not None else 0.0
    return DimensionScore(
        score=None if s is None else 100 * s,
        passed=t["pass"],
        failed=t["fail"],
        warnings=t["warning"],
        not_evaluated=t["not_evaluated"],
        errors=t["error"],
        weight=weight,
        effective_weight=eff,
        contribution=100 * s * eff if s is not None else 0.0,
        insufficient_data=t["insufficient_data"],
        applicable_elements=None if model is None else applicable,
        model_elements=model,
    )
