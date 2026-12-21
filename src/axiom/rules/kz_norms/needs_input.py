"""Register clauses marked `checkable: needs_input` without an implemented rule.

Never evaluated, never a pass. Surfaces the exact missing input from the register so
reviewers see what the model did not carry rather than silent omission.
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

NEEDS_INPUT_PREFIX = "KZ-INPUT-"


@cache
def _rows() -> tuple[tuple[RuleMeta, dict], ...]:
    data = yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))
    rows = []
    for doc in data["documents"]:
        for row in doc["clauses"]:
            if row.get("checkable") != "needs_input" or row.get("implemented"):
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
                f"{NEEDS_INPUT_PREFIX}{slug}",
                "1",
                f"Требуются данные: {clause}",
                Category.GEOMETRY,
                Severity.INFO,
                Category.GEOMETRY,
                Scope.MODEL,
                (),
                f"{source.reference}, {clause}. Требуются исходные данные ({DRAFT}).",
                source,
                (row["input"],),
            )
            rows.append((meta, row))
    return tuple(rows)


NEEDS_INPUT_IDS = frozenset(meta.id for meta, _ in _rows())


def needs_input_findings(model_id: int) -> tuple[Finding, ...]:
    """One not_evaluated finding per unimplemented needs_input clause."""
    findings = []
    for meta, row in _rows():
        result = CheckResult(
            CheckStatus.NOT_EVALUATED,
            "register:needs_input",
            expected=row["input"],
            message=(
                f"{meta.source.reference}, {meta.source.clause}. "
                f"Не проверено, требуются данные: {row['input']}"
            ),
            evidence={
                "register_row_id": row["id"],
                "missing_inputs": [row["input"]],
                "quote": row["quote"].strip(),
                "review": "draft",
            },
        )
        findings.append(_finding(model_id, meta, None, result))
    return tuple(findings)


def run_needs_input(model_id: int) -> AuditOutput:
    """Advisory AuditOutput listing unimplemented needs_input register clauses."""
    rows = _rows()
    findings = needs_input_findings(model_id)
    counts = {meta.id: {CheckStatus.NOT_EVALUATED.value: 1} for meta, _ in rows}
    return AuditOutput(findings, counts, ruleset_version(()), tuple(meta for meta, _ in rows))
