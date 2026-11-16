"""IFC-SCHEMA: IfcOpenShell schema validation (types, cardinalities, inverses, where/unique rules).

One bounded layer next to the built-in rules (P15). It proves conformance to the EXPRESS schema as
IfcOpenShell implements it, not to buildingSMART's full normative and industry-practice rules.
Issues are grouped per (violated rule or attribute, GlobalId), so a finding is stable across revisions.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path

import ifcopenshell
import ifcopenshell.validate

from axiom.extract.snapshot import Element, Snapshot
from axiom.findings import CheckStatus
from axiom.rules.engine import AuditOutput, CheckResult, ModelContext, Rule, RuleMeta, Scope, run_rules

META = RuleMeta(
    id="IFC-SCHEMA",
    version=ifcopenshell.version,
    name="File conforms to the IFC schema",
    category="identity",
    severity="medium",
    dimension="identity",
    scope=Scope.MODEL,
    applies_to=(),
    description=(
        "ifcopenshell.validate without EXPRESS function rules: attribute types, cardinalities, "
        "inverses and uniqueness rules such as IfcRoot.UR1 (GlobalId unique across every IfcRoot)."
    ),
)
MAX_EXAMPLES = 3
_RULE = re.compile(r"Rule (\S+?):")


def run_schema_check(snap: Snapshot, ifc_path: Path, model_id: int) -> AuditOutput:
    def check(_ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(ifcopenshell.open(str(ifc_path)), logger, express_rules=False)
        yield from _results(logger.statements)

    return run_rules(snap, model_id, rules=[Rule(META, check)])


def not_evaluated() -> AuditOutput:
    """The IFC file is not at hand (no files_dir): say so instead of skipping silently."""
    return AuditOutput((), {META.id: {CheckStatus.NOT_EVALUATED.value: 1}}, META.version, (META,))


def _results(statements: Iterable[Mapping]) -> Iterable[tuple[None, CheckResult]]:
    groups: dict[tuple[str, str | None], list[str]] = defaultdict(list)
    for s in statements:
        groups[(_key(s), _global_id(s.get("instance")))].append(str(s.get("instance") or "")[:200])
    if not groups:
        yield None, CheckResult(CheckStatus.PASS)
    for (key, gid), instances in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        yield (
            None,
            CheckResult(
                CheckStatus.FAIL,
                f"schema:{key}",
                expected=f"conforms to {key}",
                actual=f"{len(instances)} instance(s) violate it",
                message=f"IFC schema: {key} violated by {len(instances)} instance(s)",
                evidence={
                    "global_id": gid,
                    "instances": len(instances),
                    "examples": instances[:MAX_EXAMPLES],
                },
            ),
        )


def _key(s: Mapping) -> str:
    """Named schema rule (IfcRoot.UR1), else the attribute (IfcMaterialLayer.ToMaterialLayerSet)."""
    if m := _RULE.search(str(s.get("message", ""))):
        return m.group(1)
    return str(s.get("attribute") or str(s.get("message", "")).splitlines()[0].rstrip(":"))


def _global_id(inst: object) -> str | None:
    if isinstance(inst, ifcopenshell.entity_instance) and inst.is_a("IfcRoot"):
        return inst.GlobalId
    return None
