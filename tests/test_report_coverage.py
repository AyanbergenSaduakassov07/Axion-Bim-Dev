"""Per-norm coverage statement: counts come from the register and the audit, never hardcoded."""

from axiom.report.sources import norm_coverage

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
