"""Keep explicit Russian and Kazakh translations in sync with English."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from axiom.i18n import KK, RU

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps/web/src"
REPORT = ROOT / "src/axiom/report"
STRING = r'"(?:[^"\\\n]|\\.)*"'
WEB_ENTRY = re.compile(rf"({STRING}|[A-Za-z_$][\w$]*)\s*:\s*({STRING})\s*(?:,|$)")
WEB_CALL = re.compile(rf"\bt\(\s*({STRING})")
REPORT_CALL = re.compile(rf"\b_\(\s*({STRING})")
PLACEHOLDER = re.compile(r"\{\{\s*\w+\s*\}\}|\{\w+\}|%%|%s")

# English values that are deliberately shared across languages.
SHARED_LABELS = {
    "backend": {"IDS: {reason}", "Qto_*BaseQuantities", "ТЭП"},
    "web": {"GlobalId", "OK", "SHA-256", "qto"},
}

# (catalog, language, problem, English key)
type Gap = tuple[str, str, str, str]
KNOWN_GAPS: set[Gap] = {
    # Backend report labels, finding text, and display tokens still fall back to Russian.
    *{
        ("backend", "kk", "missing", key)
        for key in (
            "0 matching entities",
            "Actual",
            "Authoring applications",
            "Axiom audit report",
            "Axiom geometric method",
            "Change",
            "Declared",
            "Delivery decision",
            "Dimension",
            "Element",
            "Elements",
            "Event",
            "Expected",
            "Failed",
            "Gate policy: minimum MHI {minimum}; blocking severity {severity}; requirements file "
            "required: {ids}.",
            "IFC declarations and linked records",
            "Indicator",
            "MHI {score} is below the project minimum of {minimum}.",
            "Measured",
            "Method",
            "Model Health Index",
            "Model audit report",
            "Model passport and indicators were not recorded for this audit. Rerun the audit to "
            "include them.",
            "Model passport and ТЭП",
            "New",
            "No building indicators in this model",
            "No client requirement (IDS) was checked against this model, so the delivery cannot be accepted.",
            "No declared units",
            "Not evaluated",
            "Note",
            "Old",
            "Only {coverage}% of checks reached a verdict (minimum {minimum}%), so the delivery "
            "cannot be accepted.",
            "Organisations",
            "Passed",
            "Path",
            "Project creation time",
            "Property changes",
            "Qto_*BaseQuantities",
            "Reproducibility",
            "Rule",
            "SHA-256 digests are integrity hashes, not electronic digital signatures (ЭЦП).",
            "Score",
            "Severity",
            "TODO — published calculation rules",
            "The MHI measures information completeness and consistency of the model file. It is not "
            "a structural or safety assessment.",
            "The MHI was not computed, so the delivery cannot be accepted.",
            "The decision concerns the information in the model file. It is not a structural or "
            "safety assessment.",
            "The two audits used different IDS files; affected events are uncertain.",
            "The two audits used different rule sets; affected events are uncertain.",
            "Unnamed project",
            "Weight",
            "accepted",
            "accepted with comments",
            "added",
            "audited",
            "body representation",
            "changed",
            "checks evaluated",
            "classification quality",
            "classification reference",
            "contained in a spatial element",
            "contained in a storey",
            "container none",
            "critical",
            "declared volume disagrees with geometry",
            "element removed",
            "error",
            "geometry integrity",
            "high",
            "ids compliance",
            "info",
            "low",
            "material association",
            "material completeness",
            "medium",
            "model",
            "model consistency",
            "model has no IfcBuildingStorey or IfcFacility; containment cannot be assessed",
            "modified",
            "new",
            "no",
            "no element changes",
            "no entities matching the applicability",
            "non-empty Name",
            "none",
            "not evaluated",
            "persistent",
            "property completeness",
            "recurring",
            "rejected",
            "removed",
            "resolved",
            "rule version changed",
            "spatial integrity",
            "uncertain",
            "undecided",
            "unique GlobalId",
            "yes",
        )
    },
    # These web keys already use Russian wording as the English fallback.
    ("web", "ru", "missing", "Госэкспертиза"),
    ("web", "ru", "missing", "электронная модель (ЭМ) в IFC"),
}


def _web_catalog(language: str) -> dict[str, str]:
    path = WEB / f"i18n-{language}.ts"
    source = path.read_text(encoding="utf-8")
    body = source.split("= {", 1)[1].rsplit("};", 1)[0]
    body = re.sub(r"(?m)^[ \t]*//.*$", "", body)
    unparsed = WEB_ENTRY.sub("", body).strip()
    assert not unparsed, f"{path.name} has unsupported entries: {unparsed[:200]}"
    catalog = {
        json.loads(key) if key.startswith('"') else key: json.loads(value)
        for key, value in WEB_ENTRY.findall(body)
    }
    assert catalog, f"{path.name} has no translations"
    return catalog


def _literal_keys(paths: list[Path], pattern: re.Pattern[str]) -> set[str]:
    return {
        json.loads(literal) for path in paths for literal in pattern.findall(path.read_text(encoding="utf-8"))
    }


def _web_source_keys() -> set[str]:
    source = (WEB / "i18n.test.ts").read_text(encoding="utf-8")
    indirect = source.split("const INDIRECT = [", 1)[1].split("];", 1)[0]
    return _literal_keys(list(WEB.rglob("*.tsx")), WEB_CALL) | {
        json.loads(literal) for literal in re.findall(STRING, indirect)
    }


def _placeholders(text: str) -> Counter[str]:
    return Counter(re.sub(r"\s+", "", token) for token in PLACEHOLDER.findall(text) if token != "%%")


def _catalog_gaps(catalog: str, source_keys: set[str], translations: dict[str, dict[str, str]]) -> set[Gap]:
    # English is implicit, including fallback keys found in either translated table.
    english = source_keys.union(*(table.keys() for table in translations.values()))
    gaps: set[Gap] = set()
    for key in english:
        if not key.strip():
            gaps.add((catalog, "en", "empty", key))
        for language, table in translations.items():
            if key not in table:
                gaps.add((catalog, language, "missing", key))
                continue
            value = table[key]
            if not value.strip():
                gaps.add((catalog, language, "empty", key))
            if _placeholders(key) != _placeholders(value):
                gaps.add((catalog, language, "placeholders", key))
            if key == value and key not in SHARED_LABELS[catalog]:
                gaps.add((catalog, language, "identical to English", key))
    return gaps


@pytest.fixture(scope="module")
def actual_gaps() -> set[Gap]:
    return _catalog_gaps(
        "backend", _literal_keys(list(REPORT.glob("*.j2")), REPORT_CALL), {"ru": RU, "kk": KK}
    ) | _catalog_gaps(
        "web", _web_source_keys(), {language: _web_catalog(language) for language in ("ru", "kk")}
    )


def test_i18n_has_no_new_gaps(actual_gaps: set[Gap]) -> None:
    new_gaps = actual_gaps - KNOWN_GAPS
    assert not new_gaps, "New translation gaps:\n" + "\n".join(map(repr, sorted(new_gaps)))


def test_i18n_known_gaps_are_still_present(actual_gaps: set[Gap]) -> None:
    fixed_gaps = KNOWN_GAPS - actual_gaps
    assert not fixed_gaps, "Remove fixed entries from KNOWN_GAPS:\n" + "\n".join(
        map(repr, sorted(fixed_gaps))
    )
