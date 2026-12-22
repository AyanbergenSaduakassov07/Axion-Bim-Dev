import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def coverage_stats() -> dict[str, int]:
    result = subprocess.run(
        [sys.executable, ROOT / "scripts/coverage_stats.py"],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("filename", "clauses", "documents", "bsi", "axiom"),
    [
        (
            "README.md",
            r"(\d+) of (\d+) checkable clauses",
            r"Register of (\d+) norm documents",
            r"(\d+) buildingSMART validation rules",
            r"(\d+) (?:deterministic )?Axiom rules",
        ),
        (
            "README.ru.md",
            r"(\d+) из (\d+) пунктов, проверяемых по IFC",
            r"Реестр из (\d+) нормативных документов",
            r"(\d+) правил(?:о|а)? валидации buildingSMART",
            r"(\d+) (?:детерминированн(?:ых|ое|ые) )?правил(?:о|а)? Axiom",
        ),
    ],
    ids=["english", "russian"],
)
def test_readme_counts_match_code(
    coverage_stats: dict[str, int], *, filename: str, clauses: str, documents: str, bsi: str, axiom: str
) -> None:
    readme = (ROOT / filename).read_text(encoding="utf-8")
    assert re.findall(clauses, readme) == [
        (str(coverage_stats["implemented_clauses"]), str(coverage_stats["checkable_clauses"]))
    ]
    assert re.findall(documents, readme) == [str(coverage_stats["norm_documents"])]
    assert re.findall(bsi, readme) == [str(coverage_stats["bsi_rules"])] * 2
    assert re.findall(axiom, readme) == [str(coverage_stats["axiom_rules"])] * 2


def test_readme_basis_split_matches_register(coverage_stats: dict[str, int]) -> None:
    derived, declared = coverage_stats["derived_clauses"], coverage_stats["declared_clauses"]
    assert derived + declared == coverage_stats["implemented_clauses"]
    claims = {
        "README.md": rf"{derived} are derived from the model .*? {declared} are confirmed by a project flag",
        "README.ru.md": rf"{derived} выводятся из модели .*?, {declared} подтверждаются флагом проекта",
        "docs/pilot/institution-onboarding.md": rf"{derived} derived from the model and {declared} confirmed",
        "docs/pilot/scope.ru.md": rf"{derived} выводятся из модели, а {declared}\s+подтверждаются",
        "docs/pilot/scope.kk.md": rf"{derived}-ы модельден\s+алынады, {declared}-і",
    }
    for filename, pattern in claims.items():
        text = (ROOT / filename).read_text(encoding="utf-8")
        assert re.search(pattern, text, re.DOTALL), filename


def test_landing_bsi_rule_count_matches_code(coverage_stats: dict[str, int]) -> None:
    n = str(coverage_stats["bsi_rules"])
    html = (ROOT / "apps/landing/index.html").read_text(encoding="utf-8")
    assert re.findall(r"(\d+) rules ported from the buildingSMART", html) == [n]
    assert re.findall(r'data-count="(\d+)">\d+</b><span>agree with bSI', html) == [n]
    assert not re.search(r"\b(?:492|682)\b[^<]*(?:test files|bSI)", html)
