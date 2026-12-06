"""Space boundaries (G-33, СП РК 1.02-117 п. 8.1): advisory, outside the score like OPN-*.

shortcut: checks only that a space has boundaries once the export writes any; true closure (the
boundary faces enclose a volume) needs geometry, add it with the clash/geometry worker if a pilot asks.
"""

from __future__ import annotations

from pathlib import Path

from ifcopenshell import entity_instance

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import PASS
from axiom.rules.engine import AuditOutput, CheckResult, Rule, RuleMeta, Scope
from axiom.rules.openings import SCHEMA_URI, run_element_rules
from axiom.rules.provenance import RuleSource

NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _bounded(space: entity_instance) -> CheckResult:
    if getattr(space, "BoundedBy", None):
        return PASS
    if not space.file.by_type("IfcRelSpaceBoundary"):
        return NOT_APPLICABLE  # the export wrote no boundaries at all, so this is an export setting
    return CheckResult(
        CheckStatus.WARNING,
        "space:no_boundaries",
        "bounded by building elements (IfcRelSpaceBoundary)",
        "no boundaries",
        "Other spaces have boundaries but this one has none, so it may not be closed by walls and slabs.",
        {"global_id": space.GlobalId},
    )


SPACE_RULES = (
    Rule(
        RuleMeta(
            "SPB-001",
            "1",
            "Space has space boundaries",
            Category.SPATIAL,
            Severity.LOW,
            Category.SPATIAL,
            Scope.ELEMENT,
            ("IfcSpace",),
            "Advisory check: when the export writes space boundaries, every space has some.",
            RuleSource(
                kind="heuristic",
                reference="IFC4 IfcRelSpaceBoundary; СП РК 1.02-117 п. 8.1",
                edition="IFC4 ADD2 TC1",
                uri=SCHEMA_URI,
            ),
            ("IfcRelSpaceBoundary",),
        ),
        _bounded,
    ),
)


def run_space_boundaries(ifc_path: Path, model_id: int) -> AuditOutput:
    return run_element_rules(SPACE_RULES, ifc_path, model_id)
