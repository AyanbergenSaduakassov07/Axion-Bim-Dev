"""Advisory classification code checks (G-15), evaluated offline and outside the score.

CLS-001 only checks that a reference exists. CLS-002 checks that a Uniclass 2015 or OmniClass code is
well formed for the system it names. CLS-003 checks it against locally cached bSDD dictionaries.
"""

from __future__ import annotations

import re
from functools import partial
from pathlib import Path

from ifcopenshell import entity_instance
from ifcopenshell.util.classification import get_classification, get_references

from axiom.bsdd import DictionaryCache, load_dictionaries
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


def _system(name: str) -> tuple[str, re.Pattern[str], str] | None:
    name = name.casefold()
    return next((system for system in SYSTEMS if system[0] in name), None)


def _code_format(element: entity_instance) -> CheckResult:
    checked = False
    for reference in get_references(element):
        source = get_classification(reference)
        system = _system(getattr(source, "Name", None) or "")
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


def _code_exists(element: entity_instance, caches: dict[str, list[DictionaryCache]]) -> CheckResult:
    checked = False
    for reference in get_references(element):
        source = get_classification(reference)
        system = _system(getattr(source, "Name", None) or "")
        if system is None or not (matches := caches.get(system[0])):
            continue
        code = _code(reference)
        if any(code in cache.codes for cache in matches):
            checked = True
        elif system[1].fullmatch(code):
            dictionaries = ", ".join(
                f"{cache.name or cache.dictionary_uri} as of {cache.fetched_at}" for cache in matches
            )
            return CheckResult(
                CheckStatus.WARNING,
                f"classification:{system[0]}_dictionary",
                f"a code in {dictionaries}",
                code,
                f"{code!r} not in {dictionaries}",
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

DICTIONARY_META = RuleMeta(
    "CLS-003",
    "1",
    "Classification code exists in the dictionary",
    Category.CLASSIFICATION,
    Severity.LOW,
    Category.CLASSIFICATION,
    Scope.ELEMENT,
    ("IfcElement",),
    "Advisory check: a Uniclass 2015 or OmniClass code appears in a locally cached bSDD dictionary.",
    RuleSource(kind="heuristic", reference="buildingSMART Data Dictionary"),
    ("IfcRelAssociatesClassification",),
)


def run_classification_codes(ifc_path: Path, model_id: int, *, cache_dir: Path | None = None) -> AuditOutput:
    caches: dict[str, list[DictionaryCache]] = {}
    for cache in load_dictionaries(cache_dir) if cache_dir else []:
        if system := _system(cache.name or "") or _system(cache.dictionary_uri):
            caches.setdefault(system[0], []).append(cache)
    rules = (*CLASSIFICATION_RULES, Rule(DICTIONARY_META, partial(_code_exists, caches=caches)))
    return run_element_rules(rules, ifc_path, model_id)
