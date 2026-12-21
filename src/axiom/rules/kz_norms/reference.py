"""Reference clauses: definitions and methods with no limit. Never evaluated, never a pass.

Rows come from the register (`coverage: reference`), so the quote is the register text, not a paraphrase.
Kept apart from NORM_RULES so reference rows are counted separately from checks.
"""

from __future__ import annotations

import re
from functools import cache

import yaml

from axiom.findings import Category, CheckStatus, Finding, Severity
from axiom.rules.bsi import _finding
from axiom.rules.engine import AuditOutput, CheckResult, RuleMeta, Scope, ruleset_version
from axiom.rules.provenance import RuleSource
from axiom.standards import standards_root

from .common import DRAFT

REFERENCE_PREFIX = "KZ-REF-"


@cache
def _rows() -> tuple[tuple[RuleMeta, dict], ...]:
    data = yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))
    rows = []
    for doc in data["documents"]:
        for row in doc["clauses"]:
            if row.get("coverage") != "reference":
                continue
            clause = row["id"].removeprefix(doc["designation"] + " ")
            slug = re.sub(r"\s+", "-", f"{doc['designation'].split(maxsplit=2)[-1]} {clause}")
            source = RuleSource(
                kind="project_rule",
                reference=doc["designation"],
                edition=doc["edition"],
                clause=clause,
                review="draft",
            )
            meta = RuleMeta(
                f"{REFERENCE_PREFIX}{slug}",
                "1",
                f"Справочное положение {clause}",
                Category.GEOMETRY,
                Severity.INFO,
                Category.GEOMETRY,
                Scope.MODEL,
                (),
                f"{source.reference}, {clause}. Определение или метод без предела ({DRAFT}).",
                source,
            )
            rows.append((meta, row))
    return tuple(rows)


REFERENCE_IDS = frozenset(meta.id for meta, _ in _rows())


def reference_findings(model_id: int) -> tuple[Finding, ...]:
    """One not_evaluated finding per reference clause, with the reason and the register quote."""
    findings = []
    for meta, row in _rows():
        result = CheckResult(
            CheckStatus.NOT_EVALUATED,
            "reference:no_limit",
            message=(
                f"{meta.source.reference}, {meta.source.clause}. "
                f"Справочное положение, не проверялось: {row['reason']}"
            ),
            evidence={
                "register_row_id": row["id"],
                "reason": row["reason"],
                "quote": row["quote"].strip(),
                "review": "draft",
            },
        )
        findings.append(_finding(model_id, meta, None, result))
    return tuple(findings)


def run_reference(model_id: int) -> AuditOutput:
    """Advisory AuditOutput listing reference register clauses (never evaluated, never a pass)."""
    rows = _rows()
    findings = reference_findings(model_id)
    counts = {meta.id: {CheckStatus.NOT_EVALUATED.value: 1} for meta, _ in rows}
    return AuditOutput(findings, counts, ruleset_version(()), tuple(meta for meta, _ in rows))
