"""Standalone HTML must explain the stored evidence, including legacy unknowns."""

import pytest

from axiom.services import reports
from tests.test_report import rev2_audit  # noqa: F401 - reuse the service fixture


@pytest.mark.parametrize("legacy", [False, True])
def test_html_renders_stored_rule_provenance(rev2_audit: tuple, legacy: bool) -> None:  # noqa: F811
    engine, aid = rev2_audit
    report = reports.build(engine, aid)
    rule = next(r for r in report["rules"] if r["id"] == "GEO-003")
    report["rules"] = [
        {
            **rule,
            "source": None
            if legacy
            else {
                "kind": "heuristic",
                "reference": "Recorded source <review>",
                "edition": "2026",
                "clause": None,
                "uri": None,
            },
            "required_inputs": ["ObjectPlacement"],
        }
    ]
    html = reports.render(report, "html")
    if legacy:
        assert "Source not recorded for this audit" in html
        assert "Recorded source" not in html
    else:
        assert "Heuristic" in html and "Recorded source &lt;review&gt;" in html
        assert "2026" in html and "<review>" not in html
    assert "Required inputs" in html and "ObjectPlacement" in html


def test_html_renders_unavailable_legacy_coverage(rev2_audit: tuple) -> None:  # noqa: F811
    engine, aid = rev2_audit
    report = reports.build(engine, aid)
    report["mhi"]["coverage"] = None
    assert "checks evaluated" in reports.render(report, "html")


@pytest.mark.parametrize(("lang", "label"), [("ru", "Источник правила"), ("kk", "Ереже көзі")])
def test_html_translates_rule_provenance(rev2_audit: tuple, lang: str, label: str) -> None:  # noqa: F811
    engine, aid = rev2_audit
    assert label in reports.render(reports.build(engine, aid), "html", lang=lang)
