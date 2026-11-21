"""IFC-SCHEMA: IfcOpenShell schema + EXPRESS rule validation in a bounded worker (P15 Task 4).

One layer next to the built-in rules. It proves conformance to the EXPRESS schema as IfcOpenShell
implements it, not to buildingSMART's normative and industry-practice rules (declared not checked).
Issues are grouped per (violated rule or attribute, GlobalId), so a finding is stable across revisions.
A checker error or an unsupported schema is never a pass; see docs/validation-adapter-decision.md.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

import ifcopenshell

from axiom.conformance import EXPRESS_ERROR_LAYER, ConformanceResult, validate_file
from axiom.extract.snapshot import Element, Snapshot
from axiom.findings import CheckStatus
from axiom.rules.engine import AuditOutput, CheckResult, ModelContext, Rule, RuleMeta, Scope, run_rules
from axiom.rules.provenance import RuleSource

META = RuleMeta(
    id="IFC-SCHEMA",
    version=f"{ifcopenshell.version}+express_rules",
    name="File conforms to the IFC schema",
    category="identity",
    severity="critical",  # a conformance failure prevents acceptance (P15 plan, Task 4)
    dimension="identity",
    scope=Scope.MODEL,
    applies_to=(),
    description=(
        "ifcopenshell.validate with EXPRESS rules, in a time-limited worker: attribute types, "
        "cardinalities, inverses, uniqueness (IfcRoot.UR1), where rules and global rules. "
        "Not checked: strict STEP syntax, buildingSMART normative rules, industry practice."
    ),
    source=RuleSource(kind="ifc_spec", reference="IFC EXPRESS schema", edition="file schema"),
    required_inputs=("IFC file",),
)
TIMEOUT_S = 120.0  # 7x the slowest demo model measured (docs/validation-adapter-decision.md)
MAX_EXAMPLES = 3


def run_schema_check(snap: Snapshot, ifc_path: Path, model_id: int) -> tuple[AuditOutput, dict]:
    """Returns the rule output and the conformance record (adapter, status, layers, resources)."""
    result = validate_file(ifc_path, timeout_s=TIMEOUT_S)

    def check(_ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
        yield from _results(result)

    return run_rules(snap, model_id, rules=[Rule(META, check)]), conformance_record(result)


def conformance_record(r: ConformanceResult) -> dict:
    d = asdict(r)
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items() if k != "assertions"}


def not_evaluated() -> AuditOutput:
    """The IFC file is not at hand (no files_dir): say so instead of skipping silently."""
    return AuditOutput((), {META.id: {CheckStatus.NOT_EVALUATED.value: 1}}, META.version, (META,))


def _results(r: ConformanceResult) -> Iterable[tuple[None, CheckResult]]:
    if r.status != "completed":
        status = CheckStatus.ERROR if r.status == "error" else CheckStatus.NOT_EVALUATED
        yield (
            None,
            CheckResult(
                status,
                f"schema:{r.status}",
                expected="the validator completes on this file",
                actual=r.status,
                message=f"IFC schema validation did not complete ({r.status}): {r.error}",
                evidence={
                    "error": r.error,
                    "schema": r.schema,
                    "layers_not_checked": list(r.layers_not_checked),
                },
            ),
        )
        return
    groups: dict[tuple[str, str | None], list] = defaultdict(list)
    for a in r.assertions:
        groups[(a.rule, a.global_id)].append(a)
    if not groups:
        yield None, CheckResult(CheckStatus.PASS)
    if r.assertions_total > len(r.assertions):
        yield (
            None,
            CheckResult(
                CheckStatus.INSUFFICIENT_DATA,
                "schema:assertions_truncated",
                message="Validator evidence was truncated; unreported violations cannot be compared.",
                expected=f"all {r.assertions_total} assertions retained",
                actual=f"{len(r.assertions)} retained",
                evidence={
                    "missing_inputs": ["complete validator assertions"],
                    "assertions_total": r.assertions_total,
                    "assertions_retained": len(r.assertions),
                },
            ),
        )
    for (key, gid), found in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        yield (
            None,
            CheckResult(
                CheckStatus.FAIL,
                f"schema:{key}",
                expected=f"conforms to {key}",
                actual=f"{len(found)} instance(s) violate it",
                message=f"IFC schema: {key} violated by {len(found)} instance(s)",
                evidence={
                    "global_id": gid,
                    "layer": next((a.layer for a in found if a.layer == EXPRESS_ERROR_LAYER), found[0].layer),
                    "instances": len(found),
                    "step_ids": [a.step_id for a in found[:MAX_EXAMPLES]],
                    "examples": [a.message for a in found[:MAX_EXAMPLES]],
                    "assertions_truncated": r.assertions_total > len(r.assertions),
                },
            ),
        )
