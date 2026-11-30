"""Model Health Index v1 (PLAN §3, D-15). Pure: audit counts + findings + config -> MhiResult.

s_i = passed / (passed + failed + warnings) (config 2026.11-4: a warning is a miss, not a free pass).
not_evaluated / error count toward coverage only; not_applicable is neither scored nor a coverage gap.
Null dimensions give their weight to the rest. Any critical fail of a non-advisory rule sets `blocked`.
Each dimension reports the elements its rules applied to; `entity_coverage` is the share of model elements
class-specific checks reached, and below 50 % the result is labelled `partial`.
shortcut: lower bound from per-rule counts (widest class-scoped rule, capped at model size); a
per-element applicability set needs engine.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib.resources import files
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from axiom.findings import Finding
from axiom.score.gate import ADVISORY_KINDS

STATUSES = ("pass", "fail", "warning", "not_evaluated", "insufficient_data", "error")
UNEVALUATED = ("not_evaluated", "insufficient_data", "error")  # coverage denominator only
MODEL_LEVEL_RULES = ("IFC-SCHEMA",)  # counts are schema issues, not elements
PARTIAL_BELOW = 50.0  # % entity coverage under which the MHI is labelled partial
PARTIAL = "partial"
CATCH_ALL_CLASS = "IfcElement"  # a rule on the root product class reaches nearly every element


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
    blocking: tuple[str, ...]  # identity keys of critical fails
    dimensions: dict[str, DimensionScore]
    notes: tuple[str, ...]
    config_version: str
    entity_coverage: float | None = None  # share of model elements reached by class-specific checks
    label: str | None = None  # "partial" when entity_coverage < PARTIAL_BELOW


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
) -> MhiResult:
    tallies = {d: dict.fromkeys(STATUSES, 0) for d in cfg.weights}
    reach = dict.fromkeys(cfg.weights, 0)
    notes = []
    class_reach: int | None = None  # None = no class-scoped rule ran
    for rule_id, c in sorted(counts.items()):
        dim = cfg.dimension_of(rule_id)
        if dim is None:
            notes.append(f"rule {rule_id} is not mapped to a dimension; not scored")
            continue
        for s in STATUSES:
            tallies[dim][s] += c.get(s, 0)
        if rule_id not in MODEL_LEVEL_RULES:
            n = _applied(c, model_elements)
            reach[dim] = max(reach[dim], n)
            if rule_id in class_scoped:
                class_reach = max(class_reach or 0, n)
    raw = {d: _s(t) for d, t in tallies.items()}
    live = sum(cfg.weights[d] for d, s in raw.items() if s is not None)
    dims = {
        d: _dimension(tallies[d], raw[d], cfg.weights[d], live, applicable=reach[d], model=model_elements)
        for d in cfg.weights
    }
    cover = 100 * class_reach / model_elements if model_elements and class_reach is not None else None
    notes += [f"{d}: nothing evaluated, weight redistributed" for d, s in raw.items() if s is None]
    kinds = rule_kinds or {}  # advisory rules (Axiom guidance) never block; an unknown kind still does
    blocking = tuple(
        f.identity_key
        for f in findings
        if f.severity == "critical" and f.status == "fail" and kinds.get(f.rule_id) not in ADVISORY_KINDS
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
    )


def _s(t: dict[str, int]) -> float | None:
    scored = t["pass"] + t["fail"] + t["warning"]
    return t["pass"] / scored if scored else None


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
