import csv
import io
from itertools import product
from zipfile import ZipFile

import pytest

from axiom.csv_safe import csv_safe
from axiom.quantities.aggregate import QuantityRow
from axiom.quantities.export import to_csv
from axiom.report.cobie import _cell, _write_csv

FORMULAS = [
    "=1",
    "+1",
    "-1+2",
    "@x",
    "＝1",
    "＋1",
    "－1",
    "＠x",
    "  =1",
    "\t=1",
    " \t@x",
    "　＝1",
    "\tx",
    "\rx",
    "\nx",
]


@pytest.mark.parametrize("value", FORMULAS)
def test_formula_like_text_is_prefixed(value: str) -> None:
    assert csv_safe(value) == "'" + value


@pytest.mark.parametrize("value", [-1.5, -3, None, "Wall = 1", "a;b", "", "  x"])
def test_numbers_and_plain_text_are_untouched(value: object) -> None:
    assert csv_safe(value) == value


@pytest.mark.parametrize("value", ["-1", "-1.5", "-1,5", "-001"])
def test_numeric_text_is_exempt_only_in_numeric_fields(value: str) -> None:
    assert csv_safe(value) == "'" + value
    assert csv_safe(value, numeric=True) == value


def _semicolon_cells(text: str) -> list[str]:
    return [cell for row in csv.reader(io.StringIO(text, newline=""), delimiter=";") for cell in row]


def _evaluates(cell: str) -> bool:
    return cell.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_semicolon_import_never_yields_a_formula_cell(ending: str) -> None:
    pieces = ["a", ";", "=", "-", '"', ",", " ", "\n", "\r", "\t", "＝"]
    for combo in product(pieces, repeat=4):
        value = "".join(combo)
        out = io.StringIO()
        w = csv.writer(out, lineterminator=ending)
        w.writerows([[csv_safe(value), csv_safe(value), -1.5], [csv_safe(value), "z", csv_safe(value)]])
        # -1.5 is a real number; a split may leave it alone in a cell
        bad = [c for c in _semicolon_cells(out.getvalue()) if _evaluates(c) and c.strip() != "-1.5"]
        assert not bad, (value, out.getvalue(), bad)


def test_every_quantity_string_cell_is_escaped() -> None:
    row = QuantityRow("=g", "+qto", "@name", "  =m", "＝u", -6.5, 1, ())
    _, got = csv.reader(io.StringIO(to_csv((row,), ()).lstrip("﻿")))
    assert got[:6] == ["'=g", "'+qto", "'@name", "'  =m", "'＝u", "-6.5"]
    assert _quantity_group("-001") == "'-001"


def _quantity_group(group: str) -> str:
    row = QuantityRow(group, "q", "n", "m", "u", 1.0, 1, ())
    return list(csv.reader(io.StringIO(to_csv((row,), ()).lstrip("\ufeff"))))[1][0]


def test_cobie_escapes_in_csv_only_and_keeps_numbers() -> None:
    output = io.BytesIO()
    assert (_cell("－01"), _cell("-1.5")) == ("－01", "'-1.5")  # shared with XLSX: unchanged
    row = [_cell(v) for v in ("＝1+1", "  @x", "-001", -2.0, "abc;=1+2;end")]
    _write_csv(output, {"Type": [row]}, {})
    with ZipFile(output) as archive:
        got = next(csv.reader(io.StringIO(archive.read("Type.csv").decode("utf-8-sig"))))
        assert got == ["'＝1+1", "'@x", "'-001", "-2.0", "abc;'=1+2;end"]
