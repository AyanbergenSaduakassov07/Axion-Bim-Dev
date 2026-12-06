"""Cross-check the model against schedules from the project documentation (G-12, СП РК 1.02-117 п. 7.2.3).

Two schedule kinds, exported from the drawings as CSV:
- rooms (экспликация помещений): number,name,area_m2 -> IfcSpace.Name / LongName / floor area
- openings (ведомость заполнения проёмов): mark,count -> IfcDoor/IfcWindow type mark (Pset_*Common.Reference)
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from io import StringIO
from math import isfinite
from typing import Any, Literal

import ifcopenshell
from ifcopenshell.util.element import get_pset, get_type
from ifcopenshell.util.unit import calculate_unit_scale

from axiom.rooms import _floor_area

ScheduleKind = Literal["rooms", "openings"]
Issue = Literal[
    "match", "missing_in_model", "missing_in_schedule", "duplicate", "name_differs", "area_differs",
    "area_unknown", "count_differs",
]  # fmt: skip
COLUMNS: dict[str, tuple[str, ...]] = {"rooms": ("number", "name", "area_m2"), "openings": ("mark", "count")}
# shortcut: one absolute tolerance covering schedules rounded to 0.1 m²; make it a project setting on request
AREA_TOLERANCE_M2 = 0.1
NO_MARK = "(no mark)"
_STATUS: dict[str, Literal["pass", "fail", "not_evaluated"]] = {
    "match": "pass",
    "area_unknown": "not_evaluated",
}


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


def _number(value: str, column: str, line: int, *, integer: bool = False) -> float | None:
    if not value.strip():
        return None
    try:
        number = int(value) if integer else float(value.replace(",", "."))
    except ValueError as exc:
        raise ValueError(f"schedule line {line}: {column} must be a number") from exc
    if not isfinite(number) or number < 0:
        raise ValueError(f"schedule line {line}: {column} must be a finite number ≥ 0")
    return number


def parse_schedule(kind: ScheduleKind, text: str) -> list[dict]:
    """Validated rows; the key column must be filled, other columns may be blank."""
    columns = COLUMNS[kind]
    reader = csv.reader(StringIO(text.removeprefix("﻿"), newline=""), strict=True)
    rows = []
    try:
        header = [h.strip() for h in next(reader, [])]
        if sorted(header) != sorted(columns):
            raise ValueError(f"invalid {kind} schedule header: expected {','.join(columns)}")
        for fields in reader:
            if not any(f.strip() for f in fields):
                continue
            if len(fields) != len(header):
                raise ValueError(f"schedule line {reader.line_num}: expected {len(header)} fields")
            cells: dict[str, Any] = {k: v.strip() for k, v in zip(header, fields, strict=True)}
            if not cells[columns[0]]:
                raise ValueError(f"schedule line {reader.line_num}: {columns[0]} is empty")
            if kind == "rooms":
                cells["area_m2"] = _number(cells["area_m2"], "area_m2", reader.line_num)
            else:
                cells["count"] = _number(cells["count"], "count", reader.line_num, integer=True)
            rows.append(cells)
    except csv.Error as exc:
        raise ValueError(f"schedule line {reader.line_num}: {exc}") from exc
    return rows


def _check_room(row: dict, space: ifcopenshell.entity_instance, scale: float) -> list[ScheduleResult]:
    key, gid = row["number"], [space.GlobalId]
    out = []
    if row["name"] and (space.LongName or "").strip().casefold() != row["name"].casefold():
        out.append(_result(key, "name_differs", row["name"], space.LongName, gid))
    if row["area_m2"] is not None:
        area = _floor_area(space, scale)
        if area is None:
            out.append(_result(key, "area_unknown", row["area_m2"], None, gid))
        elif abs(area - row["area_m2"]) > AREA_TOLERANCE_M2:
            out.append(_result(key, "area_differs", row["area_m2"], round(area, 2), gid))
    return out or [_result(key, "match", row["number"], space.Name, gid)]


def _check_rooms(model: ifcopenshell.file, rows: list[dict]) -> list[ScheduleResult]:
    scale = calculate_unit_scale(model, "AREAUNIT")
    spaces = defaultdict(list)
    for space in model.by_type("IfcSpace"):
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
        gids = marks.get(row["mark"], [])
        if listed[row["mark"]] > 1:
            out.append(_result(row["mark"], "duplicate", listed[row["mark"]], len(gids), gids))
        elif not gids:
            out.append(_result(row["mark"], "missing_in_model", row["count"], 0, []))
        elif row["count"] is not None and row["count"] != len(gids):
            out.append(_result(row["mark"], "count_differs", row["count"], len(gids), gids))
        else:
            out.append(_result(row["mark"], "match", row["count"], len(gids), gids))
    out.extend(
        _result(mark, "missing_in_schedule", None, len(gids), gids)
        for mark, gids in sorted(marks.items())
        if mark not in listed
    )
    return out


def check_schedule(model: ifcopenshell.file, kind: ScheduleKind, rows: list[dict]) -> list[ScheduleResult]:
    return _check_rooms(model, rows) if kind == "rooms" else _check_openings(model, rows)
