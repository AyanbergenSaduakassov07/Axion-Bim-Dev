"""Tests for unimplemented `needs_input` clauses from the KZ norm register."""

from pathlib import Path

import yaml

from axiom.findings import CheckStatus
from axiom.rules.kz_mgn import MGN_RULE_IDS
from axiom.rules.kz_norms import NORM_RULE_IDS
from axiom.rules.kz_norms.needs_input import (
    NEEDS_INPUT_IDS,
    NEEDS_INPUT_PREFIX,
    needs_input_findings,
    run_needs_input,
)
from axiom.rules.kz_norms.reference import REFERENCE_IDS, run_reference
from axiom.services.gate import delivery_findings

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = yaml.safe_load((ROOT / "standards/kz/norm-register.yaml").read_text(encoding="utf-8"))[
    "documents"
]
ROWS = {row["id"]: row for doc in DOCUMENTS for row in doc["clauses"]}


def _unimplemented() -> dict[str, dict]:
    return {
        i: row
        for i, row in ROWS.items()
        if not (row.get("implemented") or row.get("implemented_by"))
        and row.get("coverage") != "reference"
        and row["checkable"] != "not_model"
    }


def test_every_clause_is_implemented_reference_or_has_a_reason() -> None:
    assert [i for i, row in _unimplemented().items() if not row.get("decidable_after")] == []
    assert {row["implemented_by"] for row in ROWS.values() if row.get("implemented_by")} <= set(MGN_RULE_IDS)


def test_needs_input_findings_are_never_a_pass() -> None:
    expected = _unimplemented()
    findings = needs_input_findings(1)
    assert len(findings) == len(expected) > 0
    assert {f.status for f in findings} == {CheckStatus.INSUFFICIENT_DATA}
    assert all("Decidable after: " in f.message for f in findings)
    assert all(f.rule_id.startswith(NEEDS_INPUT_PREFIX) for f in findings)
    assert all(f.evidence["missing_inputs"] and f.evidence["quote"] for f in findings)
    assert set(NEEDS_INPUT_IDS).isdisjoint(NORM_RULE_IDS)
    assert set(NEEDS_INPUT_IDS).isdisjoint(REFERENCE_IDS)


def test_reference_and_needs_input_are_excluded_from_delivery_gate() -> None:
    ref_out = run_reference(1)
    ni_out = run_needs_input(1)
    assert ref_out.findings and ni_out.findings
    assert delivery_findings(ref_out.findings) == ()
    assert delivery_findings(ni_out.findings) == ()
    assert all(counts == {"not_evaluated": 1} for counts in ref_out.counts.values())
    assert all(counts == {"insufficient_data": 1} for counts in ni_out.counts.values())
