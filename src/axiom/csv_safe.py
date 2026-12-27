"""Escaping for CSV cells a spreadsheet may open (formula injection)."""

from __future__ import annotations

import re

_FORMULA = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
_NEGATIVE_NUMBER = re.compile(r"-\d+([.,]\d+)?")
# ru/kk Excel splits a comma CSV on ";" and ignores quotes that do not open a field, so text after ";"
# or a newline can start a cell of its own. Quotes are skipped too: `;"=1` opens a quoted formula.
_HIDDEN_CELL = re.compile(r"""([;\r\n])(?=[\s"]*[=+\-@＝＋－＠])""")


def csv_safe(value: object, *, numeric: bool = False) -> object:
    """Prefix text Excel would evaluate with `'`. Non-strings stay as they are.

    `numeric` marks a number column, where negative numbers held as text stay numbers; identifiers
    and names such as `-001` must not set it.
    """
    if not isinstance(value, str) or (numeric and _NEGATIVE_NUMBER.fullmatch(value)):
        return value
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(_FORMULA):
        value = "'" + value
    return _HIDDEN_CELL.sub(r"\1'", value)
