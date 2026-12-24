"""Audit reports: one canonical JSON dict, rendered to JSON, CSV, XLSX, HTML or BCF 3.0 / 2.1."""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, pass_context, select_autoescape
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.worksheet._write_only import WriteOnlyWorksheet

from axiom.findings import basis_of
from axiom.i18n import localize_finding, token, tr
from axiom.report.headers import CSV_HEADERS, SUMMARY_HEADERS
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
    "state", "assignee", "due_date", "note", "concept", "basis",
)  # fmt: skip

# Pre-check wording only; kk falls back to ru until a reviewed kk string exists.
DISCLAIMERS = {
    "en": "Pre-check only; not a Gosexpertiza conclusion or legal approval",
    "ru": "Предварительная проверка, не заключение Госэкспертизы и не юридическое одобрение",
}
KZ_DESIGNATION = re.compile(r"(^|\s)РК(\s|$)")  # same test as advisoryKz in apps/web
NUMBER = re.compile(r"-\d+([.,]\d+)?")
COMMA_LANGS = ("ru", "kk")


def disclaimer(lang: str) -> str:
    return DISCLAIMERS.get(lang, DISCLAIMERS["ru"])


@pass_context
def _nf(ctx, fmt: str, value: float) -> str:
    """printf-style number with the decimal comma of ru/kk reports."""
    text = fmt % value
    return text.replace(".", ",") if ctx.get("lang") in COMMA_LANGS else text


_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.filters["nf"] = _nf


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
        return _csv(report["findings"], concept=report["audit"].get("concept", False), lang=lang)
    if fmt == "xlsx":
        return _xlsx(report, lang)
    if fmt == "html":
        return _env.get_template("report.html.j2").render(
            r=report,
            norm_cov=(norm_cov := norm_coverage(report["counts"], report["rules"])),
            advisory_kz=sum(n["failed"] for n in norm_cov if KZ_DESIGNATION.search(n["designation"])),
            basis_of=lambda f: basis_of(f.get("evidence")),
            lang=lang,
            disclaimer=disclaimer(lang),
            _=lambda text, **v: tr(lang, text, **v),
            tok=lambda v: token(lang, v),
        )
    if fmt in ("bcf", "bcf21", "bcf21-grouped"):
        from axiom.report.bcf import to_bcf  # noqa: PLC0415 - loads bcf-client/xsdata only when asked

        return to_bcf(report, "3.0" if fmt == "bcf" else "2.1", grouped=fmt == "bcf21-grouped")
    raise ValueError(f"unknown report format {fmt!r}; use one of {', '.join(FORMATS)}")


def _csv_safe(value: object) -> object:
    """Spreadsheet formula injection: a leading = + - @ tab or CR makes Excel evaluate the cell."""
    if (
        isinstance(value, str)
        and value[:1] in ("=", "+", "-", "@", "\t", "\r")
        and not NUMBER.fullmatch(value)
    ):
        return "'" + value
    return value


def _csv(findings: list[dict], *, concept: bool = False, lang: str = "en") -> str:
    # BOM so Excel reads UTF-8; comma delimiter stays (XLSX is preferred for ru-locale Excel, see docs/pilot).
    out = io.StringIO()
    out.write("\ufeff")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        CSV_HEADERS.get(lang, CSV_FIELDS)
    )  # header stays line 1 for importers; the disclaimer closes the file
    for row in _finding_rows(findings, concept):
        w.writerow(_csv_safe(row.get(field)) for field in CSV_FIELDS)
    w.writerow((disclaimer(lang),))
    return out.getvalue()


def _finding_rows(findings: list[dict], concept: bool) -> Iterator[dict]:
    for finding in findings:
        yield {
            "state": "open", **finding, **(finding.get("issue") or {}), "concept": concept,
            "basis": basis_of(finding.get("evidence")),
        }  # fmt: skip


def _shown(lang: str, value: str | None) -> str | None:
    return value if lang == "en" else token(lang, value)  # en keeps the canonical tokens


def _widths(sheet: WriteOnlyWorksheet, widths: Iterable[int]) -> None:
    for letter, width in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", widths, strict=False):
        sheet.column_dimensions[letter].width = width


def _xlsx(report: dict, lang: str = "en") -> bytes:
    workbook = Workbook(write_only=True)
    note = workbook.create_sheet("Disclaimer")
    note.column_dimensions["A"].width = 100
    note.append((disclaimer(lang),))
    findings = workbook.create_sheet("Findings")
    _widths(findings, (24, 28, 18, 26, 10, 20, 12, 16, 16, 24, 24, 60, 24, 12, 16, 12, 30, 10, 12, 20))
    sh = SUMMARY_HEADERS.get(lang, SUMMARY_HEADERS["en"])
    findings.append((*CSV_HEADERS.get(lang, CSV_FIELDS), sh[11]))
    counts: Counter[tuple[str, str]] = Counter()
    for row in _finding_rows(report["findings"], report["audit"].get("concept", False)):
        label = token(lang, row.get("status"))
        findings.append(_xlsx_cells(findings, (*(row.get(field) for field in CSV_FIELDS), label)))
        counts[row["severity"], row["status"]] += 1

    summary = workbook.create_sheet("Summary")
    _widths(summary, (28, 18, 16, 36, 12, 12, 40))
    summary.append((sh[0], _shown(lang, (report.get("gate") or {}).get("decision"))))
    summary.append(())
    summary.append(sh[1:4])
    for (severity, status), count in sorted(counts.items()):
        summary.append((_shown(lang, severity), _shown(lang, status), count))
    summary.append(())
    summary.append(sh[4:11])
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
