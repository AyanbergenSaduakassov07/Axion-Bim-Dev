"""Reference (definition/method) and out-of-scope buckets of the KZ norm register."""

from pathlib import Path

import yaml

from axiom.findings import CheckStatus
from axiom.rules.kz_norms import NORM_RULE_IDS
from axiom.rules.kz_norms.reference import REFERENCE_IDS, reference_findings

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = yaml.safe_load((ROOT / "standards/kz/norm-register.yaml").read_text(encoding="utf-8"))[
    "documents"
]
ROWS = {row["id"]: row for doc in DOCUMENTS for row in doc["clauses"]}


def _marked(kind: str) -> dict[str, dict]:
    return {i: row for i, row in ROWS.items() if row.get("coverage") == kind}


def test_reference_findings_are_never_a_pass() -> None:
    findings = reference_findings(1)
    assert len(findings) == len(_marked("reference")) > 0
    assert {f.status for f in findings} == {CheckStatus.NOT_EVALUATED}
    assert all(f.message and f.evidence["quote"] and f.evidence["reason"] for f in findings)


def test_reference_quote_is_register_verbatim() -> None:
    for finding in reference_findings(1):
        assert finding.evidence["quote"] == ROWS[finding.evidence["register_row_id"]]["quote"].strip()


def test_marked_rows_are_consistent() -> None:
    reference, scope = _marked("reference"), _marked("out_of_scope")
    assert not reference.keys() & scope.keys()
    for row in (*reference.values(), *scope.values()):
        assert row["reason"].strip()
        assert "implemented" not in row  # a clause is a check, a reference or out of scope, not two
        assert row["checkable"] in {"ifc_geometry", "ifc_property"}
    assert set(REFERENCE_IDS).isdisjoint(NORM_RULE_IDS)
    assert len(REFERENCE_IDS) == len(reference)


def test_out_of_scope_is_listed_in_doc() -> None:
    doc = (ROOT / "docs/p25/w58-out-of-scope.md").read_text(encoding="utf-8")
    assert all(f"| {i} |" in doc for i in _marked("out_of_scope"))
