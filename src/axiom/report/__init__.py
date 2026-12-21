"""Audit reports: one canonical JSON dict, rendered to JSON, CSV, XLSX, HTML or BCF 3.0 / 2.1."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.worksheet._write_only import WriteOnlyWorksheet

from axiom.i18n import localize_finding, token, tr
from axiom.report.sources import norm_coverage

FORMAT_VERSION = "axiom-report/1"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMATS = {
    "json": "application/json",
    "csv": "text/csv",
    "xlsx": XLSX_MEDIA_TYPE,
    "html": "text/html",
    "bcf": "application/zip",
    "bcf21": "application/zip",  # BCF 2.1: Revit add-ins, Autodesk Construction Cloud
    "bcf21-grouped": "application/zip",  # BCF 2.1, one topic per rule: large models in Revit / Archicad
}
DETAIL_CAP = 200  # findings listed per rule in JSON, HTML and BCF; CSV and XLSX carry all findings
OPEN = ("fail", "warning")
SUFFIX = {"bcf21": ".bcf", "bcf21-grouped": ".bcf"}  # file extension when it differs from the format name
CSV_FIELDS = (
    "global_id", "element_name", "ifc_class", "rule_id", "rule_version", "status", "severity",
    "category", "dimension", "expected", "actual", "message", "identity_key",
    "state", "assignee", "due_date", "note", "concept",
)  # fmt: skip

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def cap_detail(report: dict, cap: int = DETAIL_CAP) -> dict:
    """Keep at most `cap` findings per rule (open ones first); `findings_omitted` says what was left out."""
    items = report["findings"]
    keep, taken = set(), Counter()
    for i in sorted(range(len(items)), key=lambda i: items[i]["status"] not in OPEN):  # stable
        if taken[items[i]["rule_id"]] < cap:
            taken[items[i]["rule_id"]] += 1
            keep.add(i)
    omitted = Counter(f["rule_id"] for i, f in enumerate(items) if i not in keep)
    if not omitted:
        return report
    return {
        **report,
        "findings": [f for i, f in enumerate(items) if i in keep],
        "findings_omitted": [{"rule_id": r, "n": n} for r, n in omitted.items()],
    }


def render(report: dict, fmt: str, lang: str = "en") -> str | bytes:
    """`lang` translates labels and rule texts for display; JSON stays canonical (English)."""
    if fmt not in ("csv", "xlsx") and "findings_omitted" not in report:
        report = cap_detail(report)
    if fmt == "json":
        return json.dumps(report, indent=2, default=str)
    if lang != "en":
        report = {**report, "findings": [localize_finding(f, lang) for f in report["findings"]]}
    if fmt == "csv":
        return _csv(report["findings"], concept=report["audit"].get("concept", False))
    if fmt == "xlsx":
        return _xlsx(report)
    if fmt == "html":
        return _env.get_template("report.html.j2").render(
            r=report,
            norm_cov=norm_coverage(report["counts"], report["rules"]),
            lang=lang,
            _=lambda text, **v: tr(lang, text, **v),
            tok=lambda v: token(lang, v),
        )
    if fmt in ("bcf", "bcf21", "bcf21-grouped"):
        from axiom.report.bcf import to_bcf  # noqa: PLC0415 - loads bcf-client/xsdata only when asked

        return to_bcf(report, "3.0" if fmt == "bcf" else "2.1", grouped=fmt == "bcf21-grouped")
    raise ValueError(f"unknown report format {fmt!r}; use one of {', '.join(FORMATS)}")


def _csv(findings: list[dict], *, concept: bool = False) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=CSV_FIELDS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(_finding_rows(findings, concept))
    return out.getvalue()


def _finding_rows(findings: list[dict], concept: bool) -> Iterator[dict]:
    for finding in findings:
        yield {"state": "open", **finding, **(finding.get("issue") or {}), "concept": concept}


def _xlsx(report: dict) -> bytes:
    workbook = Workbook(write_only=True)
    findings = workbook.create_sheet("Findings")
    findings.append(CSV_FIELDS)
    counts: Counter[tuple[str, str]] = Counter()
    for row in _finding_rows(report["findings"], report["audit"].get("concept", False)):
        findings.append(_xlsx_cells(findings, (row.get(field) for field in CSV_FIELDS)))
        counts[row["severity"], row["status"]] += 1

    summary = workbook.create_sheet("Summary")
    summary.append(("Gate decision", (report.get("gate") or {}).get("decision")))
    summary.append(())
    summary.append(("Severity", "Status", "Count"))
    for (severity, status), count in sorted(counts.items()):
        summary.append((severity, status, count))
    summary.append(())
    summary.append(("Rule", "Version", "Source kind", "Reference", "Edition", "Clause", "URI"))
    for rule in report.get("rules") or ():
        source = rule.get("source") or {}
        fields = (source.get(field) for field in ("kind", "reference", "edition", "clause", "uri"))
        summary.append(_xlsx_cells(summary, (rule["id"], rule.get("version"), *fields)))
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _xlsx_cells(sheet: WriteOnlyWorksheet, values: Iterable[object]) -> Iterator[object]:
    for value in values:
        if isinstance(value, str):
            # Model and triage strings must stay literal and valid in Excel's XML.
            cell: Cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
            cell.data_type = "s"
            yield cell
        else:
            yield value
