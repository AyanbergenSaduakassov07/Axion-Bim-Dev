"""Quantity tables as CSV and XLSX. Numbers come from `aggregate` and `quantity_delta`."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from axiom.quantities.aggregate import QuantityDelta, QuantityRow

COLUMNS = (
    "group",
    "qto",
    "quantity",
    "method",
    "unit",
    "total",
    "elements",
    "missing",
    "previous",
    "change",
    "min",
    "max",
)
BOM = "﻿"  # Excel assumes a legacy code page without it; storey and material names are often Cyrillic
PRECISION = 6


def _key(r: QuantityRow | QuantityDelta) -> tuple[str, str, str, str]:
    return (r.group, r.qto, r.quantity, r.method)


def _change(d: QuantityDelta | None) -> dict:
    if d is None:
        return {}
    change = None if d.old is None or d.new is None else round(d.new - d.old, PRECISION)
    return {"previous": d.old, "change": change}


def _export_rows(
    rows: Iterable[QuantityRow], deltas: Iterable[QuantityDelta]
) -> Iterator[dict[str, str | int | float | None]]:
    """One line per (group, quantity, method). A group only the previous revision had keeps a line."""
    delta = {_key(d): d for d in deltas}
    for r in rows:
        yield {
            **dict(zip(COLUMNS[:5], (*_key(r), r.unit), strict=True)),
            "total": r.total,
            "min": r.min,
            "max": r.max,
            "elements": r.count,
            "missing": len(r.missing),
            **_change(delta.pop(_key(r), None)),
        }
    for d in delta.values():  # present before, gone now
        yield {**dict(zip(COLUMNS[:5], (*_key(d), d.unit), strict=True)), **_change(d)}


def to_csv(rows: Iterable[QuantityRow], deltas: Iterable[QuantityDelta]) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    for row in _export_rows(rows, deltas):
        group = str(row["group"])
        if group.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            group = f"'{group}"
        w.writerow({**row, "group": group})
    return BOM + out.getvalue()


def to_xlsx(rows: Iterable[QuantityRow], deltas: Iterable[QuantityDelta]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Quantities"
    sheet.append(COLUMNS)
    for row_number, row in enumerate(_export_rows(rows, deltas), start=2):
        for column, name in enumerate(COLUMNS, start=1):
            raw = row.get(name)
            # XML 1.0 forbids control characters. IFC strings must stay text in Excel.
            value = ILLEGAL_CHARACTERS_RE.sub("", raw) if isinstance(raw, str) else raw
            cell = sheet.cell(row_number, column, value)
            if isinstance(value, str):
                cell.data_type = "s"
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
