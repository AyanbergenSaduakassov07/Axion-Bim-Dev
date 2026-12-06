"""Known-answer cross-check of documentation schedules against the model (G-12)."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.schedules import check_schedule, parse_schedule
from axiom.services import projects, revisions
from tests.test_rooms import _model


def _with_openings(model: ifcopenshell.file) -> ifcopenshell.file:
    door_type = ifcopenshell.api.root.create_entity(model, ifc_class="IfcDoorType", name="ДГ 21-9")
    for i in range(3):
        door = ifcopenshell.api.root.create_entity(model, ifc_class="IfcDoor", name=f"Door {i}")
        ifcopenshell.api.type.assign_type(model, related_objects=[door], relating_type=door_type)
    window = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWindow", name="Window")
    pset = ifcopenshell.api.pset.add_pset(model, product=window, name="Pset_WindowCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Reference": "ОК-1"})
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcWindow", name="Unmarked")
    return model


def _issues(results: list) -> list[tuple[str, str, str | None, str | None]]:
    return [(r.key, r.issue, r.expected, r.actual) for r in results]


def test_room_schedule_known_answers() -> None:
    # model spaces: "Office 101" (Office East, net 12.5), "102" (Office West, gross 29.5), "WC" (no area)
    rows = parse_schedule(
        "rooms", "number,name,area_m2\nOffice 101,office east,12.55\n102,Office,30\nWC,,4\n201,Lobby,40\n"
    )
    assert _issues(check_schedule(_model(), "rooms", rows)) == [
        (
            "Office 101",
            "match",
            "Office 101",
            "Office 101",
        ),  # case-insensitive name, 0.05 m² within tolerance
        ("102", "name_differs", "Office", "Office West"),
        ("102", "area_differs", "30", "29.5"),
        ("WC", "area_unknown", "4", None),
        ("201", "missing_in_model", "Lobby", None),
    ]


def test_room_schedule_flags_unlisted_and_duplicate_rows() -> None:
    rows = parse_schedule("rooms", "number,name,area_m2\nWC,,\nWC,,\n")
    results = check_schedule(_model(), "rooms", rows)
    assert [(r.key, r.issue, r.status) for r in results] == [
        ("WC", "duplicate", "fail"),
        ("WC", "duplicate", "fail"),
        ("102", "missing_in_schedule", "fail"),
        ("Office 101", "missing_in_schedule", "fail"),
    ]


def test_opening_schedule_known_answers() -> None:
    rows = parse_schedule("openings", "mark,count\nДГ 21-9,2\nОК-1,1\nОК-2,4\n")
    results = check_schedule(_with_openings(_model()), "openings", rows)
    assert _issues(results) == [
        ("ДГ 21-9", "count_differs", "2", "3"),  # type name used as mark when Reference is absent
        ("ОК-1", "match", "1", "1"),  # Pset_WindowCommon.Reference
        ("ОК-2", "missing_in_model", "4", "0"),
        ("(no mark)", "missing_in_schedule", None, "1"),
    ]
    assert len(results[0].global_ids) == 3


@pytest.mark.parametrize(
    ("kind", "text", "message"),
    [
        ("rooms", "number,area_m2\n1,2\n", "header"),
        ("rooms", "number,name,area_m2\n,Hall,2\n", "number is empty"),
        ("rooms", "number,name,area_m2\n1,Hall,big\n", "area_m2 must be a number"),
        ("openings", "mark,count\nД-1,1.5\n", "count must be a number"),
        ("openings", "mark,count\nД-1,-1\n", "≥ 0"),
    ],
)
def test_parse_schedule_rejects_bad_input(kind: str, text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_schedule(kind, text)  # type: ignore[arg-type]


def test_parse_schedule_accepts_decimal_comma_and_bom() -> None:
    rows = parse_schedule("rooms", '﻿number,name,area_m2\r\n101,Hall,"12,5"\r\n')
    assert rows == [{"number": "101", "name": "Hall", "area_m2": 12.5}]


def test_schedule_check_api(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}")
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        model_id = projects.ensure_model(engine, "Schedules", "Architecture")
        path = tmp_path / "rooms.ifc"
        _model().write(path)
        revision = revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id
        url = f"/api/v1/revisions/{revision}/schedule-check"
        ok = client.post(url, json={"kind": "rooms", "schedule_csv": "number,name,area_m2\n102,,29.5\n"})
        assert ok.status_code == 200, ok.text
        assert ok.json()[0] | {"global_ids": []} == {
            "key": "102", "issue": "match", "status": "pass", "expected": "102", "actual": "102",
            "global_ids": [],
        }  # fmt: skip
        bad = client.post(url, json={"kind": "rooms", "schedule_csv": "mark,count\n"})
        assert bad.status_code == 422
