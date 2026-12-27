"""Escaping for CSV cells a spreadsheet may open (formula injection)."""

from __future__ import annotations

import re

_FORMULA = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
_NEGATIVE_NUMBER = re.compile(r"-\d+([.,]\d+)?")


def csv_safe(value: object) -> object:
    """Prefix text Excel would evaluate with `'`; numbers, also negative ones as text, stay as they are."""
    if not isinstance(value, str) or _NEGATIVE_NUMBER.fullmatch(value):
        return value
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(_FORMULA):
        return "'" + value
    return value
