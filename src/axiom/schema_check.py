"""IFC-SCHEMA: IfcOpenShell schema + EXPRESS rule validation in a bounded worker (P15 Task 4).

One layer next to the built-in rules. It proves conformance to the EXPRESS schema as IfcOpenShell
implements it, not to buildingSMART's normative and industry-practice rules (declared not checked).
Issues are grouped per (violated rule or attribute, GlobalId), so a finding is stable across revisions.
A checker error or an unsupported schema is never a pass; see docs/validation-adapter-decision.md.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, replace
from pathlib import Path

import ifcopenshell

from axiom.config import load_settings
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
SECONDS_PER_MIB = 1.5  # 2x the measured rate in docs/benchmarks/large-models.md
BYTES_PER_MIB = 1024**2
JOB_RESERVE_S = 120.0
# ingest + audit + quantities share the job: 0.46 s/MiB measured at 500 MiB on Linux, with margin
RESERVE_SECONDS_PER_MIB = 0.6
JOB_LIMIT_REASON = "IFC file is too large for the configured job time limit (AXIOM_JOB_TIMEOUT_S)."
MAX_EXAMPLES = 3


def run_schema_check(snap: Snapshot, ifc_path: Path, model_id: int) -> tuple[AuditOutput, dict]:
    """Returns the rule output and the conformance record (adapter, status, layers, resources)."""
    mib = snap.meta.file_size / BYTES_PER_MIB
    requested_s = max(TIMEOUT_S, SECONDS_PER_MIB * mib)
    job_timeout_s = load_settings().job_timeout_s
    reserve_s = max(JOB_RESERVE_S, RESERVE_SECONDS_PER_MIB * mib)
    # Preserve the validator floor wherever the full job budget can accommodate it.
    job_cap_s = max(TIMEOUT_S, job_timeout_s - reserve_s)
    timeout_s = min(requested_s, job_cap_s, job_timeout_s)
    result = validate_file(ifc_path, timeout_s=timeout_s)
    budget_limited = (
        timeout_s < requested_s
        and result.status == "error"
        and result.error == f"exceeded the time limit of {timeout_s:g} s"
    )
    if budget_limited:
        result = replace(result, error=JOB_LIMIT_REASON)

    def check(_ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
        yield from _results(result, budget_limited=budget_limited)

    return run_rules(snap, model_id, rules=[Rule(META, check)]), conformance_record(result)


def conformance_record(r: ConformanceResult) -> dict:
    d = asdict(r)
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items() if k != "assertions"}


def not_evaluated() -> AuditOutput:
    """The IFC file is not at hand (no files_dir): say so instead of skipping silently."""
    return AuditOutput((), {META.id: {CheckStatus.NOT_EVALUATED.value: 1}}, META.version, (META,))


def _incomplete(r: ConformanceResult, *, budget_limited: bool) -> CheckResult:
    outcome = CheckStatus.NOT_EVALUATED.value if budget_limited else r.status
    status = CheckStatus.ERROR if outcome == "error" else CheckStatus.NOT_EVALUATED
    return CheckResult(
        status,
        f"schema:{outcome}",
        expected="the validator completes on this file",
        actual=outcome,
        message=f"IFC schema validation did not complete ({outcome}): {r.error}",
        evidence={
            "error": r.error,
            "schema": r.schema,
            "layers_not_checked": list(r.layers_not_checked),
        },
    )


def _results(r: ConformanceResult, *, budget_limited: bool = False) -> Iterable[tuple[None, CheckResult]]:
    if r.status != "completed":
        yield None, _incomplete(r, budget_limited=budget_limited)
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
                    "empty_aggregate": all(a.empty_aggregate for a in found),
                    "instances": len(found),
                    "step_ids": [a.step_id for a in found[:MAX_EXAMPLES]],
                    "examples": [a.message for a in found[:MAX_EXAMPLES]],
                    "assertions_truncated": r.assertions_total > len(r.assertions),
                },
            ),
        )
