"""Register clauses that state a requirement and have no implemented rule.

Never evaluated, never a pass: each is one insufficient_data finding with the register's
`decidable_after` reason, so reviewers see what is left rather than a silent omission.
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
            done = row.get("implemented") or row.get("implemented_by")
            if done or row.get("coverage") == "reference" or row.get("checkable") == "not_model":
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
                (row.get("input") or row["decidable_after"],),
            )
            rows.append((meta, row))
    return tuple(rows)


NEEDS_INPUT_IDS = frozenset(meta.id for meta, _ in _rows())


def needs_input_findings(model_id: int) -> tuple[Finding, ...]:
    """One insufficient_data finding per unimplemented clause."""
    findings = []
    for meta, row in _rows():
        result = CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "register:needs_input",
            expected=meta.required_inputs[0],
            message=(
                f"{meta.source.reference}, {meta.source.clause}. "
                f"Не проверено. Decidable after: {row['decidable_after']}."
            ),
            evidence={
                "register_row_id": row["id"],
                "missing_inputs": list(meta.required_inputs),
                "decidable_after": row["decidable_after"],
                "quote": row["quote"].strip(),
                "review": "draft",
            },
        )
        findings.append(_finding(model_id, meta, None, result))
    return tuple(findings)


def run_needs_input(model_id: int) -> AuditOutput:
    """Advisory AuditOutput listing unimplemented register clauses."""
    rows = _rows()
    findings = needs_input_findings(model_id)
    counts = {meta.id: {CheckStatus.INSUFFICIENT_DATA.value: 1} for meta, _ in rows}
    return AuditOutput(findings, counts, ruleset_version(()), tuple(meta for meta, _ in rows))
