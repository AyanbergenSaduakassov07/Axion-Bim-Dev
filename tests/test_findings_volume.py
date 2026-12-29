"""T27: findings pagination, groups and the per-rule detail cap in reports."""

import csv
import json
import zipfile
from collections import Counter
from io import BytesIO, StringIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import insert, select

from axiom.repo.tables import findings
from axiom.report import DETAIL_CAP, render
from tests import test_api
from tests.test_api import V1, _model, _upload
from tests.test_bcf import _finding

BULK = 1000
client = test_api.client  # reuse the fixture without a redefinition-prone import


@pytest.fixture
def audit(client, ifc_path):
    aid = _upload(client, _model(client), ifc_path("rev1"))["result"]["audit_run_id"]
    with client.app.state.engine.begin() as conn:
        row = dict(conn.execute(select(findings).where(findings.c.audit_run_id == aid)).mappings().first())
        row.pop("id")
        rows = [
            {**row, "rule_id": "BULK-1", "status": "warning", "severity": "low", "identity_key": f"b{i}",
             "global_id": f"BULKGID{i % 10:015d}", "message": f"bulk {i}"}
            for i in range(BULK)
        ]  # fmt: skip
        conn.execute(insert(findings), rows)
    return aid


def _all(client, aid, **params):
    return client.get(f"{V1}/audits/{aid}/findings", params=params)


def test_without_limit_returns_everything_with_total_header(client, audit):
    r = _all(client, audit)
    assert int(r.headers["X-Total-Count"]) == len(r.json())


def test_pagination_slices_and_reports_the_filtered_total(client, audit):
    r = _all(client, audit, rule="BULK-1", limit=50, offset=980)
    assert int(r.headers["X-Total-Count"]) == BULK
    assert [f["message"] for f in r.json()][:1] == ["bulk 980"] and len(r.json()) == 20
    assert _all(client, audit, limit=0).status_code == 422
    assert _all(client, audit, limit=1001).status_code == 422


def test_global_id_filter(client, audit):
    r = _all(client, audit, rule="BULK-1", global_id="BULKGID" + "3".zfill(15))
    assert len(r.json()) == BULK // 10 and int(r.headers["X-Total-Count"]) == BULK // 10


def test_identity_key_filter_returns_one_finding(client, audit):
    r = _all(client, audit, identity_key="b7")
    assert [f["message"] for f in r.json()] == ["bulk 7"] and r.headers["X-Total-Count"] == "1"


def test_groups_sum_to_total_and_sort_by_severity_then_n(client, audit):
    total = int(_all(client, audit).headers["X-Total-Count"])
    g = client.get(f"{V1}/audits/{audit}/findings/groups")
    groups = g.json()
    assert sum(x["n"] for x in groups) == total
    bulk = next(x for x in groups if x["rule_id"] == "BULK-1")
    assert bulk["n"] == BULK and bulk["message"].startswith("bulk ")
    order = ["critical", "high", "medium", "low", "info"]
    keys = [(order.index(x["severity"]), -x["n"]) for x in groups]
    assert keys == sorted(keys)
    only = client.get(f"{V1}/audits/{audit}/findings/groups", params={"rule": "BULK-1"}).json()
    assert [x["n"] for x in only] == [BULK]


def _bulk_report() -> dict:
    return {
        "audit": {"id": 1, "revision": {"project_name": "T", "seq": 1}},
        "findings": [_finding("fail", None, f"k{i}") for i in range(BULK)],
    }


def test_bcf_caps_topics_per_rule_and_adds_the_note(tmp_path):
    from bcf.v3.bcfxml import BcfXml  # noqa: PLC0415

    (tmp_path / "a.bcf").write_bytes(render(_bulk_report(), "bcf"))
    bcf = BcfXml.load(tmp_path / "a.bcf")
    topics = bcf.topics
    assert len(topics) == DETAIL_CAP + 1
    assert any(
        f"{BULK - DETAIL_CAP} more of rule MAT-001 not listed" in t.topic.title for t in topics.values()
    )


def test_json_and_html_keep_counts_cap_detail_and_csv_stays_complete():
    report = {**_bulk_report(), "counts": {"MAT-001": {"fail": BULK}}}
    out = json.loads(render(report, "json"))
    assert len(out["findings"]) == DETAIL_CAP and out["counts"] == report["counts"]
    assert out["findings_omitted"] == [{"rule_id": "MAT-001", "n": BULK - DETAIL_CAP}]
    assert len(render(report, "csv").splitlines()) == BULK + 1  # header + one row per finding


def test_api_html_report_shows_the_omitted_line(client, audit):
    html = client.post(f"{V1}/audits/{audit}/reports", params={"format": "html"}).text
    assert f"{BULK - DETAIL_CAP} more of rule BULK-1 not listed" in html
    z = client.post(f"{V1}/audits/{audit}/reports", params={"format": "bcf"}).content
    assert zipfile.is_zipfile(BytesIO(z))


def test_api_xlsx_report_matches_uncapped_csv_and_summarizes_the_audit(client, audit) -> None:
    url = f"{V1}/audits/{audit}/reports"
    gate = client.get(f"{V1}/audits/{audit}/gate").json()
    response = client.post(url, params={"format": "xlsx"})
    assert response.status_code == 200, response.text
    assert (
        response.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["content-disposition"] == f'attachment; filename="axiom-audit-{audit}.xlsx"'

    csv_rows = list(csv.reader(StringIO(client.post(url, params={"format": "csv"}).text.lstrip("\ufeff"))))
    with BytesIO(response.content) as data:
        workbook = load_workbook(data)
    assert workbook.sheetnames == ["Disclaimer", "Findings", "Summary"]
    header, *findings_rows = workbook["Findings"].values
    assert list(header[:18]) == csv_rows[0][:18] and header[18:] == ("status_label", "basis", "fix_guidance")
    assert [["" if cell is None else str(cell) for cell in row[:18]] for row in findings_rows] == [
        row[:18] for row in csv_rows[1:]
    ]
    assert sum(row[header.index("rule_id")] == "BULK-1" for row in findings_rows) == BULK

    summary = list(workbook["Summary"].values)
    assert summary[0][:2] == ("Gate decision", gate["decision"])
    counts_start = next(i for i, row in enumerate(summary) if row[:3] == ("Severity", "Status", "Count"))
    sources_start = next(i for i, row in enumerate(summary) if row[:3] == ("Rule", "Version", "Source kind"))
    counts = {row[:2]: row[2] for row in summary[counts_start + 1 : sources_start] if row[0] is not None}
    assert counts == Counter(
        (row[header.index("severity")], row[header.index("status")]) for row in findings_rows
    )
    assert ("MAT-001", "1", "project_rule", "Axiom named material requirement", None, None, None) in summary


def test_xlsx_keeps_user_supplied_finding_text_literal() -> None:
    report = _bulk_report()
    item = {**report["findings"][0], "issue": {"note": "=1+1\x01", "assignee": "#N/A"}}
    body = render({**report, "findings": [item]}, "xlsx")
    sheet = load_workbook(BytesIO(body))["Findings"]
    columns = {cell.value: cell.column for cell in sheet[1]}
    assert (sheet.cell(2, columns["note"]).value, sheet.cell(2, columns["note"]).data_type) == ("=1+1", "s")
    assert (sheet.cell(2, columns["assignee"]).value, sheet.cell(2, columns["assignee"]).data_type) == (
        "#N/A",
        "s",
    )
