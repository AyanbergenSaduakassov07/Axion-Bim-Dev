"""What `isolated.call` runs in the job child: everything here opens an untrusted file."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell

from axiom import inspect as inspector
from axiom import structural
from axiom.extract.extractor import has_grid_axes
from axiom.passport import Passport, read_passport
from axiom.rooms import RoomResult, check_programme
from axiom.schedules import (
    ScheduleKind,
    ScheduleResult,
    check_schedule,
    parse_pdf_schedule,
    parse_xlsx_schedule,
)
from axiom.services import frame
from axiom.tep import TepItem, measure_tep


def passport(path: Path, building_use: str | None) -> Passport:
    return read_passport(ifcopenshell.open(path), building_use=building_use)


def tep(path: Path, building_use: str | None) -> list[TepItem]:
    return measure_tep(ifcopenshell.open(path), building_use=building_use)


def rooms(path: Path, rows: list) -> list[RoomResult]:
    return check_programme(ifcopenshell.open(path), rows)


def schedule(path: Path, kind: ScheduleKind, rows: list[dict]) -> list[ScheduleResult]:
    return check_schedule(ifcopenshell.open(path), kind, rows)


def xlsx_schedule(path: Path, kind: ScheduleKind, data: bytes) -> list[ScheduleResult]:
    rows = parse_xlsx_schedule(kind, data)
    return schedule(path, kind, rows)


def pdf_schedule(path: Path, kind: ScheduleKind, data: bytes) -> list[ScheduleResult]:
    rows = parse_pdf_schedule(kind, data)
    return schedule(path, kind, rows)


def systems(path: Path) -> list[inspector.System]:
    return inspector.list_systems(ifcopenshell.open(path))


def geotechnics(path: Path) -> list[inspector.Borehole]:
    return inspector.list_geotechnics(ifcopenshell.open(path))


def grid_axes(path: Path) -> bool | None:
    return has_grid_axes(ifcopenshell.open(str(path)))


def structural_analysis(path: Path) -> structural.Analysis:
    return structural.read_analysis(ifcopenshell.open(path))


def structural_element(path: Path, global_id: str) -> structural.StructuralInspection:
    return structural.inspect_ifc_element(ifcopenshell.open(path), global_id)


def frame_input(path: Path, body: frame.FrameIfcIn) -> tuple:
    return frame._ifc_input(ifcopenshell.open(path), body)
