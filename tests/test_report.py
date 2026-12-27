import csv
import io
import json
import os
import re
from pathlib import Path

import pytest

from axiom.repo.db import get_engine, migrate
from axiom.rules.passport import REVIEW_PREFIXES
from axiom.services import audits, comparisons, projects, reports, revisions

IDS = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"
GOLDEN = Path(__file__).parent / "fixtures" / "expected" / "report_rev1_rev2.json"
# run-specific values: database ids, wall-clock times, and file hashes (owner-history timestamps vary)
VOLATILE = re.compile(
    r"(run|revision|comparison)_id$|created_at|file_sha256|file_size|evidence_manifest_sha256"
)


def _volatile(key: str, value) -> bool:
    if key == "id":
        return isinstance(value, int)  # database row id; rule ids are strings and stay
    return value is not None and bool(VOLATILE.search(key))


def _normalize(x):
    if isinstance(x, dict):
        return {k: "<volatile>" if _volatile(k, v) else _normalize(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_normalize(v) for v in x]
    return x


@pytest.fixture
def rev2_audit(tmp_path, ifc_path) -> tuple:
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files = tmp_path / "files"
    model = projects.ensure_model(engine, "Demo", "Structure")
    runs = []
    for name in ("rev1", "rev2"):
        rev = revisions.ingest(engine, model, ifc_path(name), files_dir=files).revision_id
        runs.append(audits.run_audit(engine, rev, ids_path=IDS, files_dir=files))
    comparisons.compare(engine, runs[0].revision_id, runs[1].revision_id)
    return engine, runs[1].audit_run_id


def test_report_json_matches_golden(rev2_audit):
    engine, audit_id = rev2_audit
    got = _normalize(json.loads(json.dumps(reports.build(engine, audit_id), default=str)))
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.write_text(json.dumps(got, indent=2, sort_keys=True) + "\n")
    assert got == json.loads(GOLDEN.read_text())


def test_report_includes_comparison_events_and_reproducibility(rev2_audit):
    engine, audit_id = rev2_audit
    r = reports.build(engine, audit_id)
    assert r["comparison"]["base"]["seq"] == 1 and r["comparison"]["head"]["seq"] == 2
    assert {e["event"] for e in r["comparison"]["events"]} >= {"resolved"}
    assert {"file_sha256", "ruleset_version", "ids_hash", "engine_version"} <= r["reproducibility"].keys()


def test_csv_has_one_row_per_finding(rev2_audit):
    engine, audit_id = rev2_audit
    first = reports.build(engine, audit_id - 1)  # rev1 audit has failures
    body = reports.render(first, "csv")
    assert body.startswith("\ufeff")  # utf-8-sig: Cyrillic opens correctly in Excel
    rows = list(csv.DictReader(io.StringIO(body.lstrip("\ufeff"))))
    assert len(rows) == len(first["findings"]) > 0
    assert {"global_id", "rule_id", "status", "expected", "actual"} <= rows[0].keys()


def test_html_is_self_contained_and_escaped(rev2_audit):
    engine, audit_id = rev2_audit
    html = reports.render(reports.build(engine, audit_id - 1), "html")
    assert "<html" in html and "@media print" in html
    assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", html)
    assert "@import" not in html and "<script" not in html


def test_html_states_how_much_of_each_norm_went_unchecked(rev2_audit):
    engine, audit_id = rev2_audit
    html = reports.render(reports.build(engine, audit_id), "html")
    assert "Norm coverage" in html and "KZ norms not checked" in html  # fixture ran no KZ rule
    ru = reports.render(reports.build(engine, audit_id), "html", "ru")
    assert "Покрытие норм" in ru and "Нормы РК не проверялись" in ru


def test_unknown_format_and_missing_audit_raise(rev2_audit):
    engine, audit_id = rev2_audit
    with pytest.raises(ValueError):
        reports.render(reports.build(engine, audit_id), "pdf")
    with pytest.raises(LookupError):
        reports.build(engine, 999)


def test_findings_carry_element_origin_for_viewpoints(rev2_audit):
    engine, audit_id = rev2_audit
    findings = reports.build(engine, audit_id - 1)["findings"]  # rev1 has element-level failures
    findings = [f for f in findings if not f["rule_id"].startswith(REVIEW_PREFIXES)]
    placed = [f for f in findings if f["global_id"]]
    assert placed and all(len(f["origin_m"]) == 3 for f in placed)
    assert all(f["origin_m"] is None for f in findings if not f["global_id"])


@pytest.mark.parametrize("legacy", [False, True])
def test_report_preserves_completeness_and_manifest_hash(rev2_audit, legacy):
    from sqlalchemy import update  # noqa: PLC0415

    from axiom.repo.tables import audit_runs  # noqa: PLC0415

    engine, aid = rev2_audit
    summary = audits.load_audit_summary(engine, aid)
    if legacy:
        summary = {k: v for k, v in summary.items() if k not in ("completeness", "evidence_manifest")}
        with engine.begin() as conn:
            conn.execute(update(audit_runs).where(audit_runs.c.id == aid).values(summary_json=summary))
    report = reports.build(engine, aid)
    assert report["completeness"] == summary.get("completeness")
    assert report["evidence_manifest_sha256"] == (None if legacy else summary["evidence_manifest"]["sha256"])
    html = reports.render(report, "html")
    assert ("Legacy audit — rerun required" in html) == legacy


def test_html_explains_unresolved_rules_and_every_finding_status(rev2_audit):
    engine, aid = rev2_audit
    report = reports.build(engine, aid - 1)
    report["completeness"] = {"complete": False, "unresolved_rule_ids": ["QTO-003"]}
    report["gate"]["reasons"] = [
        {"code": "required_checks_incomplete", "n": 1, "rule_ids": ["QTO-003"]},
        {"code": "rerun_required"},
    ]
    base = report["findings"][0]
    report["findings"] = [
        {**base, "status": status, "evidence": {"missing_inputs": ["geometry_volume_m3", "<source>"]}}
        for status in ("fail", "not_applicable", "not_evaluated", "insufficient_data", "error")
    ]
    html = reports.render(report, "html")
    for text in (
        "1 required checks are unresolved: QTO-003.",
        "Legacy audit — rerun required",
        "Unresolved rules: QTO-003",
        "fail",
        "not applicable",
        "not checked",
        "unavailable input",
        "execution error",
        "Missing inputs",
        "geometry_volume_m3",
        "&lt;source&gt;",
    ):
        assert text in html
    assert "<source>" not in html


def test_html_shows_complete_checks(rev2_audit):
    engine, aid = rev2_audit
    report = reports.build(engine, aid)
    report["completeness"] = {"complete": True, "unresolved_rule_ids": []}
    assert "Required checks complete" in reports.render(report, "html")


def test_html_coverage_table_shows_implemented_and_not_catalogued(rev2_audit, monkeypatch):
    base = {
        "title": None,
        "coverage": None,
        "passed": 1,
        "failed": 0,
        "insufficient": 0,
        "references": 0,
        "needs_input": 0,
        "not_covered": 0,
        "draft": True,
    }
    rows = [
        {**base, "designation": "DOC-A", "status": None, "clauses": 4, "implemented": 1, "not_run": 2},
        {
            **base,
            "designation": "DOC-B",
            "status": "unverified",
            "clauses": 0,
            "implemented": 0,
            "not_run": 0,
        },
    ]
    monkeypatch.setattr("axiom.report.norm_coverage", lambda *a, **k: rows)
    engine, audit_id = rev2_audit
    html = reports.render(reports.build(engine, audit_id), "html")
    assert "1/4" in html and "not catalogued (unverified)" in html and "fail/warning" in html
    assert "integrity hashes, not electronic digital signatures" in html


DISCLAIMERS = {
    "en": "Pre-check only; not a Gosexpertiza conclusion or legal approval",
    "ru": "Предварительная проверка, не заключение Госэкспертизы и не юридическое одобрение",
    "kk": "Алдын ала тексеру, Мемсараптаманың қорытындысы да, заңды мақұлдау да емес",
}


@pytest.mark.parametrize("lang", ["en", "ru", "kk"])
def test_every_export_carries_the_disclaimer(rev2_audit, lang):
    from io import BytesIO  # noqa: PLC0415

    from openpyxl import load_workbook  # noqa: PLC0415

    engine, audit_id = rev2_audit
    report = reports.build(engine, audit_id - 1)
    text = DISCLAIMERS[lang]
    html = reports.render(report, "html", lang)
    assert text in html
    assert html.index(text) < html.index("<h2>")  # first visible banner, before any section
    csv_body = reports.render(report, "csv", lang)
    assert {r["disclaimer"] for r in csv.DictReader(io.StringIO(csv_body.lstrip("\ufeff")))} == {text}
    wb = load_workbook(BytesIO(reports.render(report, "xlsx", lang)))
    assert wb.sheetnames[0] == "Disclaimer" and wb["Disclaimer"]["A1"].value == text


@pytest.mark.parametrize(("lang", "shown"), [("en", "0.19"), ("kk", "0,19")])
def test_html_formats_the_mhi_weight(rev2_audit, lang, shown):
    engine, audit_id = rev2_audit
    report = reports.build(engine, audit_id)
    next(iter(report["mhi"]["dimensions"].values()))["effective_weight"] = 0.18749999999999997
    html = reports.render(report, "html", lang)
    assert "0.1874999" not in html and f'<td class="num">{shown}</td>' in html


def test_csv_neutralises_formula_injection():
    report = {
        "audit": {},
        "findings": [
            {"rule_id": "R", "status": "fail", "severity": "low", "message": m}
            for m in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx", "plain")
        ],
    }
    rows = list(csv.DictReader(io.StringIO(reports.render(report, "csv").lstrip("\ufeff"))))
    assert [r["message"] for r in rows] == [
        "'=1+1",
        "'+1",
        "'-1",
        "'@SUM(A1)",
        "'\tx",
        "'\rx",
        "plain",
    ]  # message is text, not a numeric field


def test_xlsx_has_localized_status_labels_and_column_widths(rev2_audit):
    from io import BytesIO  # noqa: PLC0415

    from openpyxl import load_workbook  # noqa: PLC0415

    engine, audit_id = rev2_audit
    report = reports.build(engine, audit_id - 1)
    sheet = load_workbook(BytesIO(reports.render(report, "xlsx", "ru")))["Findings"]
    header = [c.value for c in sheet[1]]
    labels = {sheet.cell(r, header.index("Статус (текст)") + 1).value for r in range(2, sheet.max_row + 1)}
    assert "нарушение" in labels
    assert sheet.column_dimensions["A"].width and sheet.column_dimensions["A"].width > 10


def test_html_report_has_no_todo_heading_localized_numbers_and_print_css(rev2_audit):
    engine, audit_id = rev2_audit
    report = reports.build(engine, audit_id - 1)
    en = reports.render(report, "html", "en")
    ru = reports.render(report, "html", "ru")
    assert "TODO" not in en and "pending_source" not in en
    assert "Calculation rules: source pending" in en and "Расчётные правила: источник уточняется" in ru
    assert "@page" in en and "details:not([open])" in en
    assert "Model Health Index, 0–100" in en and "Индекс качества модели (MHI), 0–100" in ru
    assert not re.search(r"<b>\d+\.\d</b>", ru)  # decimal comma in ru
