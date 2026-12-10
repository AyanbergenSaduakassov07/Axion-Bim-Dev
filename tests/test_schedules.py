"""Known-answer cross-check of documentation schedules against the model (G-12)."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.schedules import ScheduleResult, check_schedule, parse_schedule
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


@pytest.fixture
def quantity_model() -> ifcopenshell.file:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject")
    ifcopenshell.api.unit.assign_unit(
        model,
        units=[
            ifcopenshell.api.unit.add_si_unit(model, unit_type=unit, prefix="MILLI")
            for unit in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")
        ],
    )
    wall_type = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="Concrete")
    first = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall")
    second = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallStandardCase")
    ifcopenshell.api.type.assign_type(model, related_objects=[first, second], relating_type=wall_type)
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcOpeningElement")
    for wall, measures in (
        (first, {"NetVolume": 2e9, "GrossVolume": 5e9, "Length": 2e3, "Width": 4e3}),
        (second, {"GrossVolume": 3e9, "Length": 1e3}),
    ):
        qto = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(model, qto=qto, properties=measures)
    return model


def _quantity_results(model: ifcopenshell.file, rows: str) -> list[ScheduleResult]:
    return check_schedule(
        model, "quantities", parse_schedule("quantities", "ifc_class,type,unit,quantity\n" + rows)
    )


def test_quantity_schedule_counts_occurrences_with_subtypes_and_type_filter(
    quantity_model: ifcopenshell.file,
) -> None:
    results = _quantity_results(
        quantity_model, "IfcElement,,pcs,3\nIfcWall,Concrete,pcs,2\nIfcWall,,pcs,3.01\nIfcWall,Other,pcs,1\n"
    )
    assert [(r.issue, r.status, r.actual) for r in results] == [
        ("match", "pass", "3"),
        ("match", "pass", "2"),
        ("quantity_differs", "fail", "3"),
        ("missing_in_model", "fail", "0"),
    ]
    assert set(results[0].global_ids) == {w.GlobalId for w in quantity_model.by_type("IfcWall")}
    assert len(results[1].global_ids) == 2


@pytest.mark.parametrize(("expected", "issue"), [(5.1, "match"), (5.11, "quantity_differs")])
def test_quantity_schedule_converts_and_sums_one_volume_per_element(
    quantity_model: ifcopenshell.file, expected: float, issue: str
) -> None:
    (result,) = _quantity_results(quantity_model, f"IfcWall,Concrete,m3,{expected}\n")
    assert (result.issue, result.actual) == (issue, "5")


def test_quantity_schedule_reports_partial_and_unknown_measures(quantity_model: ifcopenshell.file) -> None:
    partial, unknown, length = _quantity_results(
        quantity_model, "IfcWall,,m3,5\nIfcWall,,m2,7\nIfcWall,Concrete,m,3\n"
    )
    assert (partial.issue, partial.status) == ("quantity_partial", "fail")
    assert partial.actual is not None and partial.actual.startswith("5") and "1 of 3" in partial.actual
    assert (unknown.issue, unknown.status, unknown.actual) == ("quantity_unknown", "not_evaluated", None)
    assert (length.issue, length.actual) == ("match", "3")
    assert len(partial.global_ids) == len(unknown.global_ids) == 3


def test_quantity_schedule_requires_units_to_compare_measurements(quantity_model: ifcopenshell.file) -> None:
    quantity_model.by_type("IfcProject")[0].UnitsInContext = None
    (result,) = _quantity_results(quantity_model, "IfcWall,Concrete,m3,5000000000\n")
    assert (result.issue, result.status) == ("quantity_unknown", "not_evaluated")


def test_quantity_schedule_prefers_named_areas_and_falls_back_by_ifc_measure(
    quantity_model: ifcopenshell.file,
) -> None:
    first, second = quantity_model.by_type("IfcWallStandardCase"), quantity_model.by_type("IfcWall", False)
    for wall, areas in (
        (first[0], [("GrossArea", 12e6), ("NetArea", 8e6), ("NetSideArea", 3e6)]),
        (second[0], [("Footprint", 4e6)]),
    ):
        qto = ifcopenshell.api.pset.add_qto(quantity_model, product=wall, name="Areas")
        qto.Quantities = [
            quantity_model.create_entity("IfcQuantityArea", Name=name, AreaValue=area) for name, area in areas
        ]
    (result,) = _quantity_results(quantity_model, "IfcWall,Concrete,m2,7\n")
    assert (result.issue, result.actual) == ("match", "7")


def test_quantity_schedule_flags_duplicate_class_type_and_unit(quantity_model: ifcopenshell.file) -> None:
    results = _quantity_results(
        quantity_model, "IfcWall,Concrete,pcs,1\nifcwall,Concrete,pcs,2\nIfcWall,Concrete,m3,5\n"
    )
    assert [(r.issue, r.status) for r in results] == [
        ("duplicate", "fail"),
        ("duplicate", "fail"),
        ("match", "pass"),
    ]


def test_quantity_schedule_caps_global_ids_and_keeps_the_full_count(
    quantity_model: ifcopenshell.file,
) -> None:
    for _ in range(200):
        ifcopenshell.api.root.create_entity(quantity_model, ifc_class="IfcWall")
    (result,) = _quantity_results(quantity_model, "IfcWall,,pcs,203\n")
    assert (result.issue, result.actual, len(result.global_ids)) == ("match", "203", 200)


@pytest.mark.parametrize("row", ["IfcWall,,kg,1", "IfcWall,,pcs,0", "IfcWall,,pcs,", "IfcWall,,m,NaN"])
def test_quantity_schedule_rejects_invalid_input(row: str) -> None:
    with pytest.raises(ValueError, match="schedule line 2"):
        parse_schedule("quantities", f"ifc_class,type,unit,quantity\n{row}\n")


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
        header = "ifc_class,type,unit,quantity\n"
        ok_quantity = client.post(
            url, json={"kind": "quantities", "schedule_csv": header + "IfcSpace,,pcs,3\n"}
        )
        assert ok_quantity.status_code == 200, ok_quantity.text
        assert ok_quantity.json()[0]["issue"] == "match"
        for ifc_class in ("IfcUnknown", "IfcRail", "IfcLengthMeasure"):
            bad_class = client.post(
                url,
                json={
                    "kind": "quantities",
                    "schedule_csv": f"{header}IfcSpace,,pcs,3\n\n{ifc_class},,pcs,1\n",
                },
            )
            assert bad_class.status_code == 400, bad_class.text
            message = bad_class.json()["error"]["message"]
            assert "schedule line 4" in message
            assert ifc_class in message
