"""W68 claude-report: declared basis, CSV/XLSX quirks, repro labels, submission note, run header tz."""

import csv
import io
import json
from html import unescape
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from axiom import conclusion
from axiom.findings import basis_of
from axiom.repo.db import get_engine, migrate
from axiom.report import render
from axiom.report.submission import build_submission
from axiom.services import audits, projects, reports, revisions

DECL = "заявлено автором модели (флаг Axiom_KzNorm); независимо не проверено (declared ...)"


def _report(findings=(), **extra):
    return {**_BASE, "findings": list(findings), "counts": {}, **extra}


_BASE: dict = {}


@pytest.fixture(autouse=True)
def _base(tmp_path, ifc_path):
    """Real report as the template's shape source; tests override the parts they care about."""
    if not _BASE:
        engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
        migrate(engine)
        model = projects.ensure_model(engine, "Demo", "Structure")
        rev = revisions.ingest(engine, model, ifc_path("rev1"), files_dir=tmp_path / "f").revision_id
        run = audits.run_audit(engine, rev, files_dir=tmp_path / "f")
        _BASE.update(json.loads(json.dumps(reports.build(engine, run.audit_run_id), default=str)))


def _finding(**kw):
    return {
        "rule_id": "R", "rule_version": "1", "status": "pass", "severity": "low", "message": "m",
        "evidence": {}, "global_id": "G", "element_name": "E", "ifc_class": "IfcWall", **kw,
    }  # fmt: skip


def test_basis_of_declared_only_for_declared_evidence():
    assert basis_of({"basis": DECL}) == "declared"
    assert basis_of({}) == "derived"
    assert basis_of({"basis": "other"}) == "derived"


def test_finding_out_carries_basis():
    from axiom.api.schemas import FindingOut  # noqa: PLC0415

    f = FindingOut(
        identity_key="k", rule_id="R", rule_version="1", status="pass", severity="low", category="metadata",
        dimension="d", issue_key="i", global_id=None, step_id=None, ifc_class=None, element_name=None,
        expected=None, actual=None, message="m", evidence={"basis": DECL},
    )  # fmt: skip
    assert f.basis == "declared"


def test_html_row_chip_for_declared_findings():
    html = render(_report([_finding(evidence={"basis": DECL})]), "html", "ru")
    assert "Заявлено проектировщиком" in html
    assert "Заявлено проектировщиком" not in render(_report([_finding()]), "html", "ru")


def test_html_advisory_line_when_kz_norm_failed():
    from unittest.mock import patch  # noqa: PLC0415

    row = {**_cov(), "designation": "СН РК 2.02-01-2023", "failed": 2}
    with patch("axiom.report.norm_coverage", return_value=[row]):
        html = render(_report(), "html", "ru")
    assert "Замечаний по нормам РК: 2" in html and "не блокируют приёмку, но остаются" in html
    assert "не влияют на результат" not in html  # advisory findings can still turn accepted into comments


def _cov():
    return {
        "designation": "", "title": None, "status": None, "coverage": None, "passed": 0, "failed": 0,
        "insufficient": 0, "clauses": 0, "implemented": 0, "not_run": 0, "references": 0,
        "needs_input": 0, "not_covered": 0, "draft": True,
    }  # fmt: skip


def test_csv_keeps_machine_header_and_reads_cleanly_in_every_language():
    from axiom.report import CSV_FIELDS  # noqa: PLC0415

    findings = [_finding(evidence={"basis": DECL}), _finding()]
    for lang, text in (
        ("en", "Pre-check only"),
        ("ru", "Предварительная проверка"),
        ("kk", "Алдын ала тексеру"),
    ):
        body = render(_report(findings), "csv", lang)
        assert body.startswith("\ufeff") and body[1:].split("\n")[0] == ",".join(CSV_FIELDS)
        rows = list(csv.DictReader(io.StringIO(body[1:])))
        assert len(rows) == 2 and all(
            r["disclaimer"].startswith(text) for r in rows
        )  # no fake footer finding
        assert [r["basis"] for r in rows] == ["declared", "derived"]
    assert CSV_FIELDS[17] == "concept" and CSV_FIELDS[18] == "basis"  # old column positions unchanged


def test_csv_negative_numbers_stay_numbers_formulas_stay_neutralised():
    msgs = ("-1", "-1.5", "-1,5", "-1+2", "=1+1", "+1", "@x")
    body = render(_report([_finding(actual=m) for m in msgs]), "csv")
    got = [r["actual"] for r in csv.DictReader(io.StringIO(body.lstrip("﻿"))) if r["rule_id"] == "R"]
    assert got == ["-1", "-1.5", "-1,5", "'-1+2", "'=1+1", "'+1", "'@x"]


def test_xlsx_headers_localized_and_columns_stay_put():
    findings = [_finding(evidence={"basis": DECL})]
    en = load_workbook(io.BytesIO(render(_report(findings), "xlsx", "en")))["Findings"]
    assert en["S1"].value == "status_label" and en["T1"].value == "basis" and en["T2"].value == "declared"
    kk = load_workbook(io.BytesIO(render(_report(findings), "xlsx", "kk")))["Findings"]
    assert kk["A1"].value != "global_id" and kk["T2"].value == "declared"
    ru = load_workbook(io.BytesIO(render(_report(findings), "xlsx", "ru")))
    assert ru["Summary"]["A1"].value == "Решение шлюза" and ru["Findings"]["S1"].value == "Статус (текст)"


def test_html_repro_table_has_no_raw_keys():
    repro = {
        "created_at": "x",
        "packs": [],
        "geometry": True,
        "scoring_config": "1",
        "building_use": "school",
    }
    html = render(_report(reproducibility={**_BASE["reproducibility"], **repro}), "html", "ru")
    for raw in ("<th>packs</th>", "<th>geometry</th>", "<th>scoring_config</th>", "<th>building_use</th>"):
        assert raw not in html


def test_submission_defaults_to_ru_note():
    z = build_submission(_report(), b"IFC", {})
    note = json.loads(ZipFile(io.BytesIO(z)).read("manifest.json"))["format_note"]
    assert "Qportal" in note and "не опубликовал" in note
    z = build_submission(_report(), b"IFC", {}, lang="en")
    assert "has not published" in json.loads(ZipFile(io.BytesIO(z)).read("manifest.json"))["format_note"]


def test_run_header_naive_timestamp_is_utc(monkeypatch):
    import time  # noqa: PLC0415

    monkeypatch.setenv("TZ", "Asia/Almaty")  # a server-local reading would give 10:00 here
    time.tzset()
    try:
        run = conclusion.run_header(
            file_name="A", file_sha256="x", ruleset_version="1", engine_version="1",
            audited_at="2026-12-22T10:00:00",
        )  # fmt: skip
        assert dict(run)["Дата и время проверки"] == "22.12.2026 15:00 (Астана)"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_header_tables_match_field_names():
    from axiom.report.headers import FIELD_NAMES, SUMMARY_HEADERS, XLSX_HEADERS  # noqa: PLC0415

    assert all(len(h) == len(FIELD_NAMES) for h in XLSX_HEADERS.values())
    assert len({len(h) for h in SUMMARY_HEADERS.values()}) == 1


def test_finding_out_serialises_basis():
    from axiom.api.schemas import FindingOut  # noqa: PLC0415

    kw = dict(
        identity_key="k", rule_id="R", rule_version="1", status="pass", severity="low", category="metadata",
        dimension="d", issue_key="i", global_id=None, step_id=None, ifc_class=None, element_name=None,
        expected=None, actual=None, message="m",
    )  # fmt: skip
    assert FindingOut(**kw, evidence={"basis": DECL}).model_dump(mode="json")["basis"] == "declared"
    assert FindingOut(**kw, evidence={}).model_dump(mode="json")["basis"] == "derived"


def test_markdown_conclusion_carries_the_advisory_line():
    from axiom.conclusion import render_markdown  # noqa: PLC0415
    from tests.test_conclusion import _build  # noqa: PLC0415

    c = _build([])
    assert "Замечаний по нормам РК" not in render_markdown(c)
    c._advisory_kz = 3
    assert "Замечаний по нормам РК: 3. Они не блокируют приёмку" in render_markdown(c)


@pytest.mark.parametrize("lang", ["en", "ru", "kk"])
def test_localized_fix_guidance_in_reports(lang):
    from axiom.fix_guidance import lookup  # noqa: PLC0415

    row = _finding(
        rule_id="KZ-FIRE-007",
        status="insufficient_data",
        expected="Pset_DoorCommon.FireRating",
        evidence={"missing_inputs": ["Axiom_KzNorm.Test"]},
    )
    report = _report([row, _finding(status="fail")])
    guide = lookup(row["rule_id"], lang=lang, prop="Pset_DoorCommon.FireRating Axiom_KzNorm.Test")
    csv_rows = list(csv.DictReader(io.StringIO(render(report, "csv", lang).lstrip("\ufeff"))))
    text = csv_rows[0]["fix_guidance"]
    sheet = load_workbook(io.BytesIO(render(report, "xlsx", lang)))["Findings"]
    assert sheet["U2"].value == text
    assert csv_rows[1]["fix_guidance"] == "" and sheet["U3"].value is None
    html = render(report, "html", lang)
    for part in (guide.summary, *guide.revit, *guide.archicad, *guide.notes):
        assert part in text
        assert part in unescape(html)
    assert "fix_guidance" not in row
