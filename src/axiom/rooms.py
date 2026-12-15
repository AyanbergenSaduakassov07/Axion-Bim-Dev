"""Check an IFC model against a CSV room programme."""

import csv
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from fnmatch import fnmatchcase
from io import StringIO
from math import fsum, isfinite
from pathlib import Path
from typing import Literal

import ifcopenshell
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import calculate_unit_scale

_COLUMNS = ("match", "count_min", "count_max", "area_min_m2", "area_max_m2")


@dataclass(frozen=True)
class ProgrammeRow:
    match: str
    count_min: float | None = None
    count_max: float | None = None
    area_min_m2: float | None = None
    area_max_m2: float | None = None


@dataclass(frozen=True, kw_only=True)
class RoomResult(ProgrammeRow):
    count: int
    area_m2: float | None
    global_ids: tuple[str, ...]
    status: Literal["pass", "fail", "not_evaluated"]


def _bound(value: str, column: str, line: int) -> float | None:
    if not value.strip():
        return None
    error = f"room programme line {line}: {column} must be a finite number"
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(error) from exc
    if not isfinite(number):
        raise ValueError(error)
    return number


def _parse_row(cells: dict[str, str], line: int) -> ProgrammeRow:
    match = cells["match"]
    if not match.strip():
        raise ValueError(f"room programme line {line}: match must be a non-empty glob")
    count_min, count_max, area_min, area_max = (_bound(cells[name], name, line) for name in _COLUMNS[1:])
    for low, high, label in (
        (count_min, count_max, "count_min cannot exceed count_max"),
        (area_min, area_max, "area_min_m2 cannot exceed area_max_m2"),
    ):
        if low is not None and high is not None and low > high:
            raise ValueError(f"room programme line {line}: {label}")
    return ProgrammeRow(match, count_min, count_max, area_min, area_max)


def parse_programme(text: str) -> list[ProgrammeRow]:
    """Parse and validate CSV programme rows before checking the model."""
    rows = []
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        header = next(reader, [])
        if sorted(header) != sorted(_COLUMNS):
            raise ValueError(f"invalid room programme header: expected {','.join(_COLUMNS)}")
        for fields in reader:
            if not fields:
                continue
            if len(fields) != len(header):
                raise ValueError(f"room programme line {reader.line_num}: expected {len(header)} fields")
            rows.append(_parse_row(dict(zip(header, fields, strict=True)), reader.line_num))
    except csv.Error as exc:
        raise ValueError(f"room programme line {reader.line_num}: {exc}") from exc
    return rows


def read_programme(path: Path) -> list[ProgrammeRow]:
    """Read a UTF-8 programme file, preserving CSV line endings."""
    with path.open(encoding="utf-8", newline="") as stream:
        return parse_programme(stream.read())


def _floor_area(space: ifcopenshell.entity_instance, scale: float) -> float | None:
    quantities = get_pset(space, "Qto_SpaceBaseQuantities", qtos_only=True) or {}
    for name in ("NetFloorArea", "GrossFloorArea"):
        area = quantities.get(name)
        if isinstance(area, (int, float)) and isfinite(area_m2 := area * scale):
            return area_m2
    return None


AREA_TOLERANCE = 1e-9  # relative; mm2 -> m2 scaling leaves 11.999999999 for 12


def _outside(value: float, low: float | None, high: float | None, tol: float = 0.0) -> bool:
    slack = tol * max(abs(value), 1.0)
    return (low is not None and value < low - slack) or (high is not None and value > high + slack)


def room_spaces(model: ifcopenshell.file) -> list:
    """IfcSpace rooms; Revit area-scheme zones (Category "Areas") overlap rooms, so skip them."""
    return [s for s in model.by_type("IfcSpace") if get_pset(s, "Pset_SpaceCommon", "Category") != "Areas"]


def check_programme(model: ifcopenshell.file, rows: Iterable[ProgrammeRow]) -> list[RoomResult]:
    """Check each row in order using the model's declared area unit."""
    scale = calculate_unit_scale(model, "AREAUNIT")
    spaces = [
        (space.Name, space.LongName, space.GlobalId, _floor_area(space, scale))
        for space in room_spaces(model)
    ]
    results = []
    for row in rows:
        matches = [
            (guid, area)
            for name, long_name, guid, area in spaces
            if any(fnmatchcase(label, row.match) for label in (name, long_name) if label)
        ]
        count = len(matches)
        known_areas = [area for _, area in matches if area is not None]
        area_m2 = fsum(known_areas) if len(known_areas) == count else None
        status: Literal["pass", "fail", "not_evaluated"]
        if _outside(count, row.count_min, row.count_max):
            status = "fail"
        elif row.area_min_m2 is None and row.area_max_m2 is None:
            status = "pass"
        elif area_m2 is None:
            status = "not_evaluated"
        elif _outside(area_m2, row.area_min_m2, row.area_max_m2, AREA_TOLERANCE):
            status = "fail"
        else:
            status = "pass"
        results.append(
            RoomResult(
                **asdict(row),
                count=count,
                area_m2=area_m2,
                global_ids=tuple(sorted(guid for guid, _ in matches)),
                status=status,
            )
        )
    return results
