"""W68 claude-report: declared basis, CSV/XLSX quirks, repro labels, submission note, run header tz."""

import csv
import io
import json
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
    cov = [{"designation": "СН РК 2.02-01-2023", "failed": 2}]
    from unittest.mock import patch  # noqa: PLC0415

    with patch("axiom.report.norm_coverage", return_value=[{**_cov(), **cov[0]}]):
        html = render(_report(), "html", "ru")
    assert "носят рекомендательный характер" in html


def _cov():
    return {
        "designation": "", "title": None, "status": None, "coverage": None, "passed": 0, "failed": 0,
        "insufficient": 0, "clauses": 0, "implemented": 0, "not_run": 0, "references": 0,
        "needs_input": 0, "not_covered": 0, "draft": True,
    }  # fmt: skip


def test_csv_header_is_line_one_and_localized():
    body = render(_report([_finding()]), "csv", "ru")
    lines = body.lstrip("﻿").split("\n")
    assert body.startswith("﻿") and lines[0].split(",")[0] == "Идентификатор элемента (GlobalId)"
    assert render(_report([_finding()]), "csv", "en").lstrip("﻿").startswith("global_id,")
    rows = list(csv.reader(io.StringIO(body.lstrip("﻿"))))
    assert rows[-1][0].startswith("Предварительная проверка")  # disclaimer follows the data


def test_csv_negative_numbers_stay_numbers_formulas_stay_neutralised():
    msgs = ("-1", "-1.5", "-1,5", "-1+2", "=1+1", "+1", "@x")
    body = render(_report([_finding(message=m) for m in msgs]), "csv")
    got = [r["message"] for r in csv.DictReader(io.StringIO(body.lstrip("﻿"))) if r["rule_id"] == "R"]
    assert got == ["-1", "-1.5", "-1,5", "'-1+2", "'=1+1", "'+1", "'@x"]


def test_xlsx_headers_localized():
    wb = load_workbook(io.BytesIO(render(_report([_finding()]), "xlsx", "kk")))
    assert wb["Findings"]["A1"].value != "global_id"
    wb = load_workbook(io.BytesIO(render(_report([_finding()]), "xlsx", "ru")))
    assert wb["Summary"]["A1"].value == "Решение шлюза"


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


def test_run_header_naive_timestamp_is_utc():
    run = conclusion.run_header(
        file_name="A",
        file_sha256="x",
        ruleset_version="1",
        engine_version="1",
        audited_at="2026-12-22T10:00:00",
    )
    assert dict(run)["Дата и время проверки"] == "22.12.2026 15:00 (Астана)"


def test_header_tables_match_csv_fields():
    from axiom.report import CSV_FIELDS  # noqa: PLC0415
    from axiom.report.headers import CSV_HEADERS, SUMMARY_HEADERS  # noqa: PLC0415

    assert all(len(h) == len(CSV_FIELDS) for h in CSV_HEADERS.values())
    assert len({len(h) for h in SUMMARY_HEADERS.values()}) == 1
