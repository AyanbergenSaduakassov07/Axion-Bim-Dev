import csv
import io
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


@pytest.mark.parametrize("value", [-1.5, -3, None, "-1", "-1.5", "-1,5", "Wall = 1", "", "  x"])
def test_numbers_and_plain_text_are_untouched(value: object) -> None:
    assert csv_safe(value) == value


def test_every_quantity_string_cell_is_escaped() -> None:
    row = QuantityRow("=g", "+qto", "@name", "  =m", "＝u", -6.5, 1, ())
    _, got = csv.reader(io.StringIO(to_csv((row,), ()).lstrip("﻿")))
    assert got[:6] == ["'=g", "'+qto", "'@name", "'  =m", "'＝u", "-6.5"]


def test_cobie_csv_escapes_full_width_and_keeps_numbers() -> None:
    output = io.BytesIO()
    row = [_cell(v) for v in ("＝1+1", "  @x", "-1.5", -2.0)]
    _write_csv(output, {"Type": [row]}, {})
    with ZipFile(output) as archive:
        assert next(csv.reader(io.StringIO(archive.read("Type.csv").decode()))) == [
            "'＝1+1",
            "'@x",
            "-1.5",
            "-2.0",
        ]
