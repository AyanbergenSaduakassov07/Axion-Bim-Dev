"""Per-norm coverage statement: counts come from the register and the audit, never hardcoded."""

from axiom.report.sources import _register, norm_coverage
from axiom.rules.kz_fire import FIRE_RULES
from axiom.rules.kz_mgn import MGN_RULES
from axiom.rules.kz_norms import NORM_RULES

REGISTER = {
    "review_status": "draft",
    "documents": [
        {
            "designation": "СН РК X 1",
            "clauses": [
                {"id": "a", "checkable": "ifc_geometry", "implemented": "R-1"},
                {"id": "b", "checkable": "ifc_property", "implemented": "R-2"},
                {"id": "c", "checkable": "ifc_geometry", "coverage": "reference", "reason": "definition"},
                {"id": "d", "checkable": "needs_input"},
                {"id": "e", "checkable": "ifc_geometry", "coverage": "out_of_scope", "reason": "x"},
                {"id": "f", "checkable": "ifc_property"},
            ],
        },
        {"designation": "СП РК Y 2", "clauses": [{"id": "g", "checkable": "needs_input"}]},
    ],
}
RULES = [
    {"id": "R-1", "source": {"reference": "СН РК X 1"}},
    {"id": "R-2", "source": {"reference": "СН РК X 1"}},
    {"id": "OTHER", "source": {"reference": "elsewhere"}},
]
COUNTS = {
    "R-1": {"pass": 5, "fail": 2, "warning": 1, "not_applicable": 9},
    "R-2": {"insufficient_data": 3},
    "OTHER": {"pass": 100},
}


def test_counts_derive_from_register_and_audit():
    x, y = norm_coverage(COUNTS, RULES, REGISTER)
    assert (x["designation"], x["passed"], x["failed"], x["insufficient"]) == ("СН РК X 1", 5, 3, 3)
    assert (x["references"], x["needs_input"], x["not_covered"]) == (1, 1, 2)
    assert (y["passed"], y["failed"], y["needs_input"], y["not_covered"]) == (0, 0, 1, 0)
    assert x["draft"] and y["draft"]


def test_unregistered_rule_counts_are_ignored():
    assert sum(r["passed"] for r in norm_coverage(COUNTS, RULES, REGISTER)) == 5


def test_register_row_without_verdict_is_not_run_not_implemented():
    only_r1 = {"R-1": {"pass": 1}}
    x, _ = norm_coverage(only_r1, RULES, REGISTER)
    assert (x["implemented"], x["not_run"]) == (1, 1)  # R-2 has no verdict
    zero = {"R-1": {"pass": 1}, "R-2": {"not_applicable": 4}}
    assert norm_coverage(zero, RULES, REGISTER)[0]["not_run"] == 1


def test_nothing_ran_gives_no_coverage_statement():
    assert norm_coverage({}, [], REGISTER) == []
    assert norm_coverage({}, RULES, REGISTER) == []
    assert norm_coverage({"OTHER": {"pass": 3}}, RULES, REGISTER) == []


def test_doc_status_and_coverage_are_copied():
    doc = {"designation": "D", "status": "unverified", "coverage": "clause_register", "clauses": []}
    reg = {"documents": [doc]}
    row = norm_coverage({"R-1": {"pass": 1}}, [{"id": "R-1", "source": {"reference": "D"}}], reg)[0]
    assert (row["status"], row["coverage"], row["clauses"]) == ("unverified", "clause_register", 0)


# kz_fire cites СП РК 2.02-101-2022, which is not in the register: known gap, all 16 fire rules.
KNOWN_UNREGISTERED = {"СП РК 2.02-101-2022"}


def test_rule_references_are_register_designations():
    designations = {d["designation"] for d in _register()["documents"]}
    refs = {r.meta.source.reference for r in (*NORM_RULES, *FIRE_RULES, *MGN_RULES)}
    assert refs - designations <= KNOWN_UNREGISTERED
    assert sum(r.meta.source.reference in KNOWN_UNREGISTERED for r in FIRE_RULES) == 16
