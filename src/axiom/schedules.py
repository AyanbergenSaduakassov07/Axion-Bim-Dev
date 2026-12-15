"""Cross-check the model against schedules from the project documentation (G-12, СП РК 1.02-117 п. 7.2.3).

Schedule kinds, exported from the project documentation as delimited text, XLSX or vector PDF:
- rooms (экспликация помещений): number,name,area_m2 -> IfcSpace.Name / LongName / floor area
- openings (ведомость заполнения проёмов): mark,count -> IfcDoor/IfcWindow type mark (Pset_*Common.Reference)
- quantities (ведомость объёмов работ): ifc_class,type,unit,quantity -> element counts or declared quantities
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from collections.abc import Generator, Iterator
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from heapq import nsmallest
from io import BytesIO, StringIO
from math import isfinite
from typing import Any, Literal
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

import ifcopenshell
import pdfplumber
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from ifcopenshell.ifcopenshell_wrapper import schema_by_name
from ifcopenshell.util.element import get_pset, get_psets, get_type
from ifcopenshell.util.unit import calculate_unit_scale, get_property_unit, get_unit_scale
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.xml.constants import XLSX
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from axiom.rooms import _floor_area, room_spaces

ScheduleKind = Literal["rooms", "openings", "quantities"]
Issue = Literal[
    "match", "missing_in_model", "missing_in_schedule", "duplicate", "name_differs", "area_differs",
    "area_unknown", "count_differs", "quantity_differs", "quantity_partial", "quantity_unknown",
    "area_missing_in_schedule", "count_missing_in_schedule",
]  # fmt: skip
COLUMNS: dict[ScheduleKind, tuple[str, ...]] = {
    "rooms": ("number", "name", "area_m2"),
    "openings": ("mark", "count"),
    "quantities": ("ifc_class", "type", "unit", "quantity"),
}
_HEADER_ALIASES: dict[ScheduleKind, dict[str, str]] = {
    "rooms": {
        "номер": "number", "номер помещения": "number", "№": "number", "поз": "number",
        "нөмірі": "number", "бөлме нөмірі": "number",
        "наименование": "name", "наименование помещения": "name", "атауы": "name", "бөлменің атауы": "name",
        "площадь": "area_m2", "площадь помещения": "area_m2", "ауданы": "area_m2",
    },
    "openings": {
        "марка": "mark", "обозначение": "mark", "маркасы": "mark", "поз": "mark",
        "количество": "count", "кол": "count", "кол-во": "count", "саны": "count",
    },
    "quantities": {},
}  # fmt: skip
_DELIMITERS = ",;\t"
_UNITS = {
    "m": "m", "m²": "m2", "m2": "m2", "м²": "m2", "м2": "m2",
    "m³": "m3", "m3": "m3", "м³": "m3", "mm": "mm", "мм": "mm", "шт": "pcs", "pcs": "pcs",
}  # fmt: skip
_UNIT_SUFFIX = re.compile(rf"(?<=[\d\s])({'|'.join(_UNITS)})\Z", re.IGNORECASE)
_HEADER_UNIT = re.compile(r"\s*(?:,\s*([^,()]+)|\(([^()]+)\))$")
_HEADER_PUNCTUATION = " .,;:!?…"
_COLUMN_UNITS = {"area_m2": "m2", "count": "pcs"}
# shortcut: fixed expansion budgets for schedule uploads, revisit when larger workbooks are needed
_MAX_EXPANDED_XLSX = 32 * 1024 * 1024
_MAX_SHEET_TEXT = 8 * 1024 * 1024
_MAX_PDF_PAGES = 50
_MAX_PDF_TEXT = 8 * 1024 * 1024
_PDF_TEXT_TABLE_SETTINGS = {"vertical_strategy": "text", "horizontal_strategy": "text"}
# shortcut: one absolute tolerance covering schedules rounded to 0.1 m²; make it a project setting on request
AREA_TOLERANCE_M2 = 0.1
# shortcut: one relative tolerance for measured quantities; make it a project setting on request
QUANTITY_RELATIVE_TOLERANCE = 0.02
MAX_QUANTITY_GLOBAL_IDS = 200
# Use Length only, prefer net over gross and side over general, then fall back to any area or volume.
_MEASURES = {
    "m": ("IfcQuantityLength", ("Length",)),
    "m2": ("IfcQuantityArea", ("NetSideArea", "NetArea", "GrossSideArea", "GrossArea")),
    "m3": ("IfcQuantityVolume", ("NetVolume", "GrossVolume")),
}
QuantityKey = tuple[str, str, str]
NO_MARK = "(no mark)"
_STATUS: dict[str, Literal["pass", "fail", "not_evaluated"]] = {
    "match": "pass",
    "area_unknown": "not_evaluated",
    "quantity_unknown": "not_evaluated",
    "area_missing_in_schedule": "not_evaluated",
    "count_missing_in_schedule": "not_evaluated",
}


class InvalidScheduleWorkbook(ValueError):
    """The upload could not be read as an XLSX workbook."""


class InvalidSchedulePDF(ValueError):
    """The upload could not be read as a PDF."""


class _MissingScheduleHeader(ValueError):
    """No table header matched the requested schedule kind."""


@dataclass(frozen=True)
class ScheduleResult:
    key: str
    issue: Issue
    status: Literal["pass", "fail", "not_evaluated"]
    expected: str | None
    actual: str | None
    global_ids: tuple[str, ...]


def _text(value: object) -> str | None:
    return None if value is None else f"{value:g}" if isinstance(value, float) else str(value)


def _result(key: str, issue: Issue, expected: object, actual: object, gids: list[str]) -> ScheduleResult:
    return ScheduleResult(
        key, issue, _STATUS.get(issue, "fail"), _text(expected), _text(actual), tuple(sorted(gids))
    )


def _location(line: int | str) -> str:
    return f"schedule line {line}" if isinstance(line, int) else f"schedule {line}"


def _number(value: str, column: str, line: int | str, unit: str, *, integer: bool = False) -> float | None:
    if not value:
        return None
    if suffix := _UNIT_SUFFIX.search(value):
        token = suffix.group()
        if _UNITS[token.casefold()] != unit:
            raise ValueError(f"{_location(line)}: {column} expects {unit}, found {token}")
        value = value[: suffix.start()].rstrip()
    value = value.replace(",", ".")
    try:
        number = Decimal(value) if integer else float(value)
    except (ValueError, InvalidOperation) as exc:
        raise ValueError(f"{_location(line)}: {column} must be a number") from exc
    if (isinstance(number, Decimal) and not number.is_finite()) or not isfinite(number) or number < 0:
        raise ValueError(f"{_location(line)}: {column} must be a finite number ≥ 0")
    if isinstance(number, Decimal):
        if number != number.to_integral_value():
            raise ValueError(f"{_location(line)}: {column} must be a number with no fractional part")
        return int(number)
    return number


def _header_cell(kind: ScheduleKind, field: str) -> tuple[str, str | None]:
    name = " ".join(field.casefold().replace("ё", "е").split()).rstrip(_HEADER_PUNCTUATION)
    unit = None
    if suffix := _HEADER_UNIT.search(name):
        unit = (suffix.group(1) or suffix.group(2)).strip().rstrip(_HEADER_PUNCTUATION)
        name = name[: suffix.start()].rstrip(_HEADER_PUNCTUATION)
    return _HEADER_ALIASES[kind].get(name, name), unit


def _matching_header(kind: ScheduleKind, fields: list[str]) -> list[tuple[str, str | None]] | None:
    header = [_header_cell(kind, field) for field in fields]
    return header if set(COLUMNS[kind]).issubset(name for name, _ in header) else None


def _header_layout(
    kind: ScheduleKind, header: list[tuple[str, str | None]], line: int | str
) -> tuple[list[str], str | None]:
    names = [name for name, _ in header]
    if any(names.count(column) > 1 for column in COLUMNS[kind]):
        raise ValueError(f"{_location(line)}: duplicate {kind} schedule header columns")
    quantity_unit = None
    for name, unit in header:
        if unit is None or name not in COLUMNS[kind]:
            continue
        normalized = _UNITS.get(unit)
        if name == "quantity" and (normalized == "pcs" or normalized in _MEASURES):
            quantity_unit = normalized
        else:
            expected = _COLUMN_UNITS.get(name)
            if expected is None or normalized != expected:
                raise ValueError(f"{_location(line)}: {name} expects {expected or 'no unit'}, found {unit}")
    return names, quantity_unit


def _text_rows(kind: ScheduleKind, text: str) -> Iterator[tuple[int, list[str]]]:
    source = StringIO(text.removeprefix("\ufeff"), newline="")
    for line, raw in enumerate(source, 1):
        if not any(delimiter in raw for delimiter in _DELIMITERS):
            yield line, []
            continue
        try:
            preferred = csv.Sniffer().sniff(raw, delimiters=_DELIMITERS).delimiter
        except csv.Error:
            preferred = ","
        for delimiter in dict.fromkeys(preferred + _DELIMITERS):
            try:
                fields = next(csv.reader([raw], delimiter=delimiter, strict=True, skipinitialspace=True))
            except csv.Error:
                continue
            if _matching_header(kind, fields) is not None:
                break
        else:
            yield line, []
            continue
        yield line, fields
        break
    else:
        return

    reader = csv.reader(source, delimiter=delimiter, strict=True, skipinitialspace=True)
    try:
        yield from ((line + reader.line_num, fields) for fields in reader)
    except csv.Error as exc:
        raise ValueError(f"schedule line {line + reader.line_num}: {exc}") from exc


def _parse_rows(
    kind: ScheduleKind,
    records: Iterator[tuple[int | str, list[str]]],
    *,
    strict_width: bool,
    repeated_headers: bool = False,
) -> list[dict]:
    columns = COLUMNS[kind]
    line = "page 1 row 1" if repeated_headers else 1
    for line, fields in records:
        if (candidate := _matching_header(kind, fields)) is not None:
            header, quantity_unit = _header_layout(kind, candidate, line)
            break
    else:
        raise _MissingScheduleHeader(
            f"{_location(line)}: invalid {kind} schedule header: expected {','.join(columns)}"
        )

    rows = []
    for line, fields in records:
        if not any(field.strip() for field in fields):
            continue
        if repeated_headers and (candidate := _matching_header(kind, fields)) is not None:
            header, quantity_unit = _header_layout(kind, candidate, line)
            continue
        if strict_width and len(fields) != len(header):
            raise ValueError(f"{_location(line)}: expected {len(header)} fields")
        values = dict(zip(header, fields, strict=False))
        cells: dict[str, Any] = {column: values.get(column, "").strip() for column in columns}
        if not cells[columns[0]]:
            raise ValueError(f"{_location(line)}: {columns[0]} is empty")
        if kind == "rooms":
            cells["area_m2"] = _number(cells["area_m2"], "area_m2", line, "m2")
        elif kind == "openings":
            cells["count"] = _number(cells["count"], "count", line, "pcs", integer=True)
        else:
            cells["quantity"] = _schedule_quantity(cells["unit"], cells["quantity"], line, quantity_unit)
            cells["line"] = line
        rows.append(cells)
    return rows


def parse_schedule(kind: ScheduleKind, text: str) -> list[dict]:
    """Validate delimited schedule text and retain line numbers for quantity validation."""
    return _parse_rows(kind, _text_rows(kind, text), strict_width=True)


def _xlsx_rows(data: bytes) -> Generator[tuple[int, list[str]], None, None]:
    if not data.startswith(b"PK\x03\x04"):
        raise InvalidScheduleWorkbook("Expected an XLSX schedule workbook")
    try:
        with BytesIO(data) as source:
            with ZipFile(source) as archive:
                if sum(entry.file_size for entry in archive.infolist()) > _MAX_EXPANDED_XLSX:
                    raise InvalidScheduleWorkbook("XLSX schedule expands to too much data")
                manifest = fromstring(archive.read("[Content_Types].xml"))
                types = {entry.get("ContentType", "").casefold() for entry in manifest}
                if XLSX not in types or any("macroenabled" in t or "vbaproject" in t for t in types):
                    raise InvalidScheduleWorkbook("Expected a macro-free XLSX schedule workbook")
            with closing(load_workbook(source, read_only=True, data_only=True, keep_links=False)) as book:
                sheet = book.worksheets[0]
                sheet.reset_dimensions()
                budget = _MAX_SHEET_TEXT
                for line, values in enumerate(sheet.iter_rows(values_only=True), 1):
                    fields = ["" if value is None else str(value) for value in values]
                    budget -= 1 + sum(1 + len(field) for field in fields)
                    if budget < 0:
                        raise InvalidScheduleWorkbook("XLSX schedule sheet is too large")
                    yield line, fields
    except InvalidScheduleWorkbook:
        raise
    except (
        BadZipFile, DefusedXmlException, IndexError, InvalidFileException, KeyError, OSError,
        OverflowError, ParseError, RuntimeError, TypeError, ValueError, ZlibError,
    ) as exc:  # fmt: skip
        raise InvalidScheduleWorkbook("Could not read the XLSX schedule workbook") from exc


def parse_xlsx_schedule(kind: ScheduleKind, data: bytes) -> list[dict]:
    with closing(_xlsx_rows(data)) as records:
        return _parse_rows(kind, records, strict_width=False)


def _pdf_rows(pages: list[Page], *, text_strategy: bool = False) -> Iterator[tuple[str, list[str]]]:
    text_bytes = table_bytes = 0
    has_text = False
    for page in pages:
        try:
            text = page.extract_text()
            text_bytes += len(text.encode("utf-8"))
            if text_bytes > _MAX_PDF_TEXT:
                raise ValueError("PDF schedule exceeds 8 MiB of extracted text")
            has_text |= bool(text.strip())
            tables = page.extract_tables(_PDF_TEXT_TABLE_SETTINGS) if text_strategy else page.extract_tables()
        finally:
            page.close()
        row_number = 0
        for table in tables:
            for row in table:
                row_number += 1
                fields = [" ".join((cell or "").splitlines()) for cell in row]
                table_bytes += 1 + sum(1 + len(field.encode("utf-8")) for field in fields)
                if table_bytes > _MAX_PDF_TEXT:
                    raise ValueError("PDF schedule exceeds 8 MiB of extracted table text")
                yield f"page {page.page_number} row {row_number}", fields
    if not has_text:
        raise ValueError("PDF schedule has no text layer; OCR is not supported")


def parse_pdf_schedule(kind: ScheduleKind, data: bytes) -> list[dict]:
    # shortcut: DWG is not read, export the schedule to PDF or XLSX
    if not data.startswith(b"%PDF-"):
        raise InvalidSchedulePDF("Expected a PDF schedule")
    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            pages = pdf.pages
            if len(pages) > _MAX_PDF_PAGES:
                raise ValueError(f"PDF schedule exceeds {_MAX_PDF_PAGES} pages")
            try:
                return _parse_rows(kind, _pdf_rows(pages), strict_width=True, repeated_headers=True)
            except _MissingScheduleHeader:
                records = _pdf_rows(pages, text_strategy=True)
                return _parse_rows(kind, records, strict_width=True, repeated_headers=True)
    except (MalformedPDFException, PdfminerException, OSError, ZlibError) as exc:
        raise InvalidSchedulePDF("Could not read the PDF schedule") from exc


def _schedule_quantity(unit: str, value: str, line: int | str, header_unit: str | None) -> float:
    if unit != "pcs" and unit not in _MEASURES:
        raise ValueError(f"{_location(line)}: unit must be pcs, m, m2 or m3")
    if header_unit is not None and unit != header_unit:
        raise ValueError(f"{_location(line)}: quantity header expects {header_unit}, found {unit}")
    quantity = _number(value, "quantity", line, unit)
    if not quantity:
        raise ValueError(f"{_location(line)}: quantity must be a positive number")
    return quantity


def _check_room(row: dict, space: ifcopenshell.entity_instance, scale: float) -> list[ScheduleResult]:
    key, gid = row["number"], [space.GlobalId]
    out = []
    if row["name"] and (space.LongName or "").strip().casefold() != row["name"].casefold():
        out.append(_result(key, "name_differs", row["name"], space.LongName, gid))
    area = _floor_area(space, scale)
    if row["area_m2"] is None:
        out.append(_result(key, "area_missing_in_schedule", None, area, gid))
    elif area is None:
        out.append(_result(key, "area_unknown", row["area_m2"], None, gid))
    elif abs(area - row["area_m2"]) > AREA_TOLERANCE_M2:
        out.append(_result(key, "area_differs", row["area_m2"], round(area, 2), gid))
    return out or [_result(key, "match", row["number"], space.Name, gid)]


def _check_rooms(model: ifcopenshell.file, rows: list[dict]) -> list[ScheduleResult]:
    scale = calculate_unit_scale(model, "AREAUNIT")
    spaces = defaultdict(list)
    for space in room_spaces(model):
        spaces[(space.Name or "").strip()].append(space)
    listed = Counter(row["number"] for row in rows)
    out = []
    for row in rows:
        found = spaces.get(row["number"], [])
        if listed[row["number"]] > 1 or len(found) > 1:
            out.append(_result(row["number"], "duplicate", listed[row["number"]], len(found),
                               [s.GlobalId for s in found]))  # fmt: skip
        elif not found:
            out.append(_result(row["number"], "missing_in_model", row["name"] or row["number"], None, []))
        else:
            out.extend(_check_room(row, found[0], scale))
    for number, found in sorted(spaces.items()):
        if number not in listed:
            out.append(_result(number or "(no number)", "missing_in_schedule", None, found[0].LongName,
                               [s.GlobalId for s in found]))  # fmt: skip
    return out


def _mark(element: ifcopenshell.entity_instance) -> str:
    reference = get_pset(element, f"Pset_{element.is_a()[3:]}Common", "Reference")  # type psets included
    if isinstance(reference, str) and reference.strip():
        return reference.strip()
    element_type = get_type(element)
    return (element_type.Name or "").strip() or NO_MARK if element_type is not None else NO_MARK


def _check_openings(model: ifcopenshell.file, rows: list[dict]) -> list[ScheduleResult]:
    marks = defaultdict(list)
    for element in (*model.by_type("IfcDoor"), *model.by_type("IfcWindow")):
        marks[_mark(element)].append(element.GlobalId)
    listed = Counter(row["mark"] for row in rows)
    out = []
    for row in rows:
        mark, count = row["mark"], row["count"]
        gids = marks.get(mark, [])
        if listed[mark] > 1:
            out.append(_result(mark, "duplicate", listed[mark], len(gids), gids))
        elif not gids:
            out.append(_result(mark, "missing_in_model", count, 0, []))
        elif count is None:
            out.append(_result(mark, "count_missing_in_schedule", None, len(gids), gids))
        elif count != len(gids):
            out.append(_result(mark, "count_differs", count, len(gids), gids))
        else:
            out.append(_result(mark, "match", count, len(gids), gids))
    out.extend(
        _result(mark, "missing_in_schedule", None, len(gids), gids)
        for mark, gids in sorted(marks.items())
        if mark not in listed
    )
    return out


def _quantity_keys(model: ifcopenshell.file, rows: list[dict]) -> list[QuantityKey]:
    schema = schema_by_name(model.schema_identifier)
    keys = []
    for row in rows:
        name = row["ifc_class"]
        error = f"{_location(row['line'])}: unknown IFC entity {name!r} in {model.schema_identifier}"
        try:
            declaration = schema.declaration_by_name(name).as_entity()
        except RuntimeError as exc:
            raise ValueError(error) from exc
        if declaration is None:
            raise ValueError(error)
        keys.append((declaration.name(), row["type"], row["unit"]))
    return keys


def _quantity_groups(
    model: ifcopenshell.file, keys: list[QuantityKey]
) -> dict[tuple[str, str], list[ifcopenshell.entity_instance]]:
    groups = defaultdict(list)
    typed_classes = {ifc_class for ifc_class, type_name, _ in keys if type_name}
    for ifc_class in {ifc_class for ifc_class, _, _ in keys}:
        for element in model.by_type(ifc_class):
            if not element.is_a("IfcProduct") or element.is_a("IfcOpeningElement"):
                continue
            groups[ifc_class, ""].append(element)
            if ifc_class not in typed_classes:
                continue
            element_type = get_type(element)
            type_name = (element_type.Name or "").strip() if element_type else ""
            if type_name:
                groups[ifc_class, type_name].append(element)
    return groups


def _element_quantity(element: ifcopenshell.entity_instance, unit: str) -> float | None:
    measure_class, names = _MEASURES[unit]
    values: dict[str, float] = {}
    for qto in get_psets(element, qtos_only=True, verbose=True).values():
        for name, measure in qto.items():
            if name == "id" or measure["class"] != measure_class:
                continue
            value = measure["value"]
            if value is not None and isfinite(value) and value >= 0:
                quantity = element.file.by_id(measure["id"])
                if declared_unit := get_property_unit(quantity, element.file):
                    si_value = value * get_unit_scale(declared_unit)
                    if isfinite(si_value):
                        values.setdefault(name, si_value)
    for name in names:
        if name in values:
            return values[name]
    return next(iter(values.values()), None) if unit != "m" else None


def _compare_quantity(
    elements: list[ifcopenshell.entity_instance], unit: str, expected: float
) -> tuple[Issue, float | str | None]:
    if not elements:
        return "missing_in_model", 0
    count = len(elements)
    if unit == "pcs":
        return ("match" if count == expected else "quantity_differs"), count
    values = [value for element in elements if (value := _element_quantity(element, unit)) is not None]
    if not values:
        return "quantity_unknown", None
    actual = sum(values)
    if missing := count - len(values):
        return "quantity_partial", f"{actual:g} ({missing} of {count} elements missing quantity)"
    tolerance = QUANTITY_RELATIVE_TOLERANCE
    within_tolerance = expected * (1 - tolerance) <= actual <= expected * (1 + tolerance)
    return ("match" if within_tolerance else "quantity_differs"), actual


def _check_quantities(model: ifcopenshell.file, rows: list[dict]) -> list[ScheduleResult]:
    keys = _quantity_keys(model, rows)
    duplicates = Counter(keys)
    groups = _quantity_groups(model, keys)
    out = []
    for row, (ifc_class, type_name, unit) in zip(rows, keys, strict=True):
        elements = groups.get((ifc_class, type_name), [])
        key = " · ".join(part for part in (ifc_class, type_name, unit) if part)
        gids = nsmallest(
            MAX_QUANTITY_GLOBAL_IDS, (element.GlobalId for element in elements if element.GlobalId)
        )
        expected = row["quantity"]
        issue, actual = (
            ("duplicate", None)
            if duplicates[ifc_class, type_name, unit] > 1
            else _compare_quantity(elements, unit, expected)
        )
        out.append(_result(key, issue, expected, actual, gids))
    return out


def check_schedule(model: ifcopenshell.file, kind: ScheduleKind, rows: list[dict]) -> list[ScheduleResult]:
    if kind == "quantities":
        return _check_quantities(model, rows)
    return _check_rooms(model, rows) if kind == "rooms" else _check_openings(model, rows)
