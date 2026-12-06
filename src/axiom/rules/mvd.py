"""Declared model view definition (G-17): advisory, outside the score like OPN-*.

Identifiers from the buildingSMART MVD Database (technical.buildingsmart.org/standards/ifc/mvd/mvd-database,
read 2026-12-06), syntax from the Implementation Guide for IFC Header Data 1.0.2 (2008).
Entity scope per view is checked by IFC430/IFC431 (IFC4X3) and SPS001 (IFC2X3 CV 2.0).
shortcut: no IFC4 RV 1.2 entity-scope check; port the RV_1-2.mvdxml concept list if a pilot needs it.
"""

from __future__ import annotations

import re
from pathlib import Path

import ifcopenshell

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import PASS, _finding
from axiom.rules.engine import AuditOutput, CheckResult, Rule, RuleMeta, Scope, ruleset_version
from axiom.rules.provenance import RuleSource

MVD_DATABASE = "https://technical.buildingsmart.org/standards/ifc/mvd/mvd-database/"
# Final MVD identifiers per schema; IFC2X3 add-on views may accompany a base view.
REGISTERED = {
    "IFC2X3": {"coordinationview_v2.0", "basicfmhandoverview", "structuralanalysisview"},
    "IFC4": {"referenceview_v1.2", "ifc4precast"},
    "IFC4X3": {"referenceview", "alignment-basedview"},
}
ADD_ONS = {
    "IFC2X3": {
        "spaceboundaryaddonview", "quantitytakeoffaddonview", "spaceboundary1stleveladdonview",
        "spaceboundary2ndleveladdonview",
    },
}  # fmt: skip
# Recognised but not final: DTV is a draft without an identifier; CoordinationView is the 2008 keyword.
NOT_FINAL = {"designtransferview_v1.0", "designtransferview_v1.1", "designtransferview", "coordinationview"}
VIEW = re.compile(r"\s*ViewDefinition\s*\[(.*?)\]", re.IGNORECASE)


def declared_views(model: ifcopenshell.file) -> list[str]:
    descriptions = model.header.file_description.description or ()
    return [
        view.strip()
        for text in descriptions
        if (match := VIEW.match(text))
        for view in match[1].split(",")
        if view.strip()
    ]


def _warning(issue: str, expected: str, actual: str, message: str) -> CheckResult:
    return CheckResult(CheckStatus.WARNING, f"mvd:{issue}", expected, actual, message)


def _declared_mvd(model: ifcopenshell.file) -> CheckResult:
    schema = model.schema.upper()
    schema = "IFC4X3" if schema.startswith("IFC4X3") else schema
    registered = REGISTERED.get(schema)
    if registered is None:
        return CheckResult(CheckStatus.NOT_APPLICABLE)
    expected = f"a registered {schema} view: " + ", ".join(sorted(registered))
    views = declared_views(model)
    if not views:
        return _warning("undeclared", expected, "(none)", "The file header declares no ViewDefinition.")
    keys = {view.casefold() for view in views}
    unknown = keys - registered - ADD_ONS.get(schema, set())
    if keys & registered and not unknown:
        return PASS
    actual = ", ".join(views)
    if unknown <= NOT_FINAL:
        message = f"{actual} is not a final buildingSMART view for {schema}; receivers may not support it."
        return _warning("not_final", expected, actual, message)
    return _warning("unregistered", expected, actual, f"{actual} is not registered for {schema}.")


MVD_RULES = (
    Rule(
        RuleMeta(
            "MVD-001",
            "1",
            "Declared model view is registered for the schema",
            Category.METADATA,
            Severity.LOW,
            Category.METADATA,
            Scope.MODEL,
            (),
            "Advisory check: FILE_DESCRIPTION declares a final buildingSMART MVD for the file's schema.",
            RuleSource(
                kind="heuristic",  # advisory: a missing header keyword never rejects
                reference="buildingSMART MVD Database; Implementation Guide for IFC Header Data 1.0.2",
                uri=MVD_DATABASE,
            ),
            ("FILE_DESCRIPTION",),
        ),
        _declared_mvd,
    ),
)


def run_mvd(ifc_path: Path, model_id: int) -> AuditOutput:
    """One file-level result per rule: the header belongs to no element."""
    model = ifcopenshell.open(str(ifc_path))
    findings, counts = [], {}
    for meta, check in MVD_RULES:
        result = check(model)
        counts[meta.id] = {result.status.value: 1}
        if result.status == CheckStatus.WARNING:
            findings.append(_finding(model_id, meta, None, result))
    return AuditOutput(tuple(findings), counts, ruleset_version(MVD_RULES), tuple(r.meta for r in MVD_RULES))
