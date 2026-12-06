"""Classification code format (G-15): advisory and offline, outside the score like OPN-*.

CLS-001 only checks that a reference exists. CLS-002 checks that a Uniclass 2015 or OmniClass code is
well formed for the system it names. It does not confirm the code exists in the published table.
shortcut: pattern check only; a cached bSDD/Uniclass dictionary would also catch codes that are well formed
but do not exist. Add it when a pilot asks for it.
"""

from __future__ import annotations

import re
from pathlib import Path

from ifcopenshell import entity_instance
from ifcopenshell.util.classification import get_classification, get_references

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import PASS
from axiom.rules.engine import AuditOutput, CheckResult, Rule, RuleMeta, Scope
from axiom.rules.openings import run_element_rules
from axiom.rules.provenance import RuleSource

# Uniclass 2015 tables, a two-letter prefix and 1-4 pairs of digits: Ss_25_10_30, Pr_20_93_52_14
UNICLASS = re.compile(r"(Co|En|SL|EF|Ss|Pr|TE|PM|Ac|FI|Ro|Zz|PC|RK|CR|Ma)(_\d{2}){1,4}")
# OmniClass tables 11-49: 23-13 11 11
OMNICLASS = re.compile(r"(1[1-9]|[2-4]\d)-\d{2}( \d{2}){0,4}")
SYSTEMS = (
    ("uniclass", UNICLASS, "Uniclass 2015, e.g. Ss_25_10_30"),
    ("omniclass", OMNICLASS, "OmniClass, e.g. 23-13 11 11"),
)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _code(reference: entity_instance) -> str:
    code = getattr(reference, "Identification", None) or getattr(reference, "ItemReference", None) or ""
    return code.strip()


def _code_format(element: entity_instance) -> CheckResult:
    checked = False
    for reference in get_references(element):
        source = get_classification(reference)
        name = (getattr(source, "Name", None) or "").casefold()
        system = next((s for s in SYSTEMS if s[0] in name), None)
        if system is None:
            continue
        checked = True
        code = _code(reference)
        if not system[1].fullmatch(code):
            return CheckResult(
                CheckStatus.WARNING,
                f"classification:{system[0]}_format",
                system[2],
                code or "(empty)",
                f"{source.Name} code {code!r} is not well formed",
                {"global_id": element.GlobalId},
            )
    return PASS if checked else NOT_APPLICABLE


CLASSIFICATION_RULES = (
    Rule(
        RuleMeta(
            "CLS-002",
            "1",
            "Classification code is well formed",
            Category.CLASSIFICATION,
            Severity.LOW,
            Category.CLASSIFICATION,
            Scope.ELEMENT,
            ("IfcElement",),
            "Advisory check: a Uniclass 2015 or OmniClass code matches the format of its system.",
            RuleSource(kind="heuristic", reference="Uniclass 2015 (NBS); OmniClass (CSI)"),
            ("IfcRelAssociatesClassification",),
        ),
        _code_format,
    ),
)


def run_classification_codes(ifc_path: Path, model_id: int) -> AuditOutput:
    return run_element_rules(CLASSIFICATION_RULES, ifc_path, model_id)
