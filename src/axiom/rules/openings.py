"""Openings and their fillings (G-33, СП РК 1.02-117 п. 8.1): advisory, outside the score like МГН."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path

import ifcopenshell
from ifcopenshell import entity_instance

from axiom.findings import Category, CheckStatus, Finding, Severity
from axiom.rules.bsi import PASS, _finding
from axiom.rules.engine import (
    REPORTED,
    AuditOutput,
    CheckResult,
    Rule,
    RuleMeta,
    Scope,
    ruleset_version,
)
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)
SCHEMA_URI = "https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/"


def _host_present(opening: entity_instance) -> CheckResult:
    """IFC: IfcFeatureElementSubtraction.VoidsElements is a mandatory inverse (exactly one)."""
    if getattr(opening, "VoidsElements", None):
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "opening:no_host",
        "voids a host element (IfcRelVoidsElement)",
        "no host",
        "Opening is not attached to any element, so it cuts nothing and its filling has no host.",
        {"global_id": opening.GlobalId},
    )


def _fills_opening(filling: entity_instance) -> CheckResult:
    """IFC: IfcRelFillsElement. Optional in the schema (curtain-wall doors have none), so a warning."""
    if getattr(filling, "FillsVoids", None):
        return PASS
    return CheckResult(
        CheckStatus.WARNING,
        "opening:no_void",
        "fills an opening (IfcRelFillsElement)",
        "no opening",
        f"{filling.is_a()} does not fill an opening; the wall behind it is not cut in the model.",
        {"global_id": filling.GlobalId},
    )


def _meta(
    rule_id: str, *, name: str, severity: Severity, applies_to: tuple[str, ...], kind: str, ref: str
) -> RuleMeta:
    return RuleMeta(
        rule_id,
        "1",
        name,
        Category.SPATIAL,
        severity,
        Category.SPATIAL,
        Scope.ELEMENT,
        applies_to,
        f"Advisory check: {name.lower()} ({ref}).",
        RuleSource(kind=kind, reference=ref, edition="IFC4 ADD2 TC1", uri=SCHEMA_URI),
        ("IfcRelVoidsElement", "IfcRelFillsElement"),
    )


OPENING_RULES = (
    Rule(
        _meta("OPN-001", name="Opening voids a host element", severity=Severity.HIGH,
              applies_to=("IfcOpeningElement",), kind="ifc_spec",
              ref="IFC4 IfcFeatureElementSubtraction.VoidsElements"),
        _host_present,
    ),
    Rule(
        _meta("OPN-002", name="Door or window fills an opening", severity=Severity.LOW,
              applies_to=("IfcDoor", "IfcWindow"), kind="heuristic",
              ref="IFC4 IfcRelFillsElement; СП РК 1.02-117 п. 8.1"),
        _fills_opening,
    ),
)  # fmt: skip


def run_element_rules(rules: tuple[Rule, ...], ifc_path: Path, model_id: int) -> AuditOutput:
    """Run per-element advisory rules over `meta.applies_to`; a malformed element yields an error."""
    model = ifcopenshell.open(str(ifc_path))
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    for meta, check in rules:
        tally: Counter = Counter()
        for ifc_class in meta.applies_to:
            for element in model.by_type(ifc_class):
                try:
                    result = check(element)
                except Exception as exc:  # noqa: BLE001 - isolate a malformed element
                    log.warning("rule %s failed on #%s: %s", meta.id, element.id(), exc)
                    result = CheckResult(
                        CheckStatus.ERROR, "rule:error", meta.name, None, "Could not read it."
                    )
                tally[result.status.value] += 1
                if result.status in REPORTED:
                    findings.append(_finding(model_id, meta, element, result))
        counts[meta.id] = dict(tally) or {CheckStatus.NOT_APPLICABLE.value: 1}
    return AuditOutput(tuple(findings), counts, ruleset_version(rules), tuple(r.meta for r in rules))


def run_openings(ifc_path: Path, model_id: int) -> AuditOutput:
    return run_element_rules(OPENING_RULES, ifc_path, model_id)
