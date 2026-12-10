"""Known-answer cross-check of documentation schedules against the model (G-12)."""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import ifcopenshell
import ifcopenshell.api
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import Workbook
from reportlab.lib.colors import black
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Table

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


@pytest.mark.parametrize(
    "text",
    [
        "Номер помещения;Наименование;Площадь, м²\n101;Hall;12,5\n",
        "№ п/п;Номер  помещения;Наименование;Площадь помещения (м²).\n9;101;Hall;12,5\n",
        "Бөлме нөмірі;Бөлменің атауы;Ауданы\n101;Hall;12,5\n",
    ],
)
def test_parse_rooms_schedule_accepts_local_headers(text: str) -> None:
    assert parse_schedule("rooms", text) == parse_schedule("rooms", "number,name,area_m2\n101,Hall,12.5\n")


def test_parse_openings_schedule_accepts_kazakh_headers() -> None:
    assert parse_schedule("openings", "Маркасы;Саны (шт.)\nД-1;2\n") == [{"mark": "Д-1", "count": 2}]


@pytest.mark.parametrize(
    ("header", "message"),
    [
        ("Номер;Наименование;Площадь, мм²", "area_m2 expects m2, found мм²"),
        ("Номер;Наименование;Площадь;area_m2", "duplicate"),
        ("№ п/п;Наименование;Площадь", "invalid rooms schedule header"),
    ],
)
def test_parse_schedule_rejects_invalid_local_headers(header: str, message: str) -> None:
    with pytest.raises(ValueError, match=f"schedule line 2: .*{message}"):
        parse_schedule("rooms", f"Room schedule\n{header}\n")


@pytest.mark.parametrize(
    "text",
    [
        "number;name;area_m2\n101;Hall;12,5\n",
        "number;name;area_m2;Level, reference\n101;Hall;12,5;Ground\n",
        'Room Schedule\r\n\r\n" NUMBER "\t"NAME"\t"Area_m2"\t"Level"\r\n"101"\t"Hall"\t"12.50 m²"\t"1"\r\n',
    ],
)
def test_parse_rooms_schedule_accepts_excel_and_revit_delimiters(text: str) -> None:
    assert parse_schedule("rooms", text) == [{"number": "101", "name": "Hall", "area_m2": 12.5}]


@pytest.mark.parametrize("unit", ["m²", "m2", "м²", "м2"])
def test_parse_rooms_schedule_accepts_matching_area_units(unit: str) -> None:
    (row,) = parse_schedule("rooms", f'number,name,area_m2\n101,Hall,"12,5{unit}"\n')
    assert row["area_m2"] == 12.5


@pytest.mark.parametrize("unit", ["mm", "мм"])
def test_parse_rooms_schedule_rejects_conflicting_unit_with_line(unit: str) -> None:
    with pytest.raises(ValueError, match=rf"schedule line 4: area_m2.*{unit}"):
        parse_schedule("rooms", f"Room Schedule\n\nnumber\tname\tarea_m2\n101\tHall\t12.50 {unit}\n")


def test_parse_rooms_schedule_reports_missing_header_with_line() -> None:
    with pytest.raises(ValueError, match=r"schedule line 3: .*header"):
        parse_schedule("rooms", "Room schedule\n\nnumber,area_m2\n")


def test_parse_openings_and_quantities_accept_matching_units() -> None:
    (opening,) = parse_schedule("openings", "mark;count\nД-1;2,0 шт\n")
    assert opening["count"] == 2
    quantities = parse_schedule(
        "quantities",
        "ifc_class;type;unit;quantity\nIfcWall;;m;2 m\nIfcWall;;m3;1,25 м³\nIfcWall;;pcs;3 pcs\n",
    )
    assert [row["quantity"] for row in quantities] == [2, 1.25, 3]
    with pytest.raises(ValueError, match=r"schedule line 2: quantity.*m³"):
        parse_schedule("quantities", "ifc_class;type;unit;quantity\nIfcWall;;m2;1,25 m³\n")


def test_quantity_header_unit_must_match_the_row_unit() -> None:
    header = "ifc_class;type;unit;quantity (м²)\n"
    (row,) = parse_schedule("quantities", header + "IfcWall;;m2;2\n")
    assert row["quantity"] == 2
    with pytest.raises(ValueError, match=r"schedule line 2: quantity header expects m2, found m3"):
        parse_schedule("quantities", header + "IfcWall;;m3;2\n")


def test_schedule_rows_with_missing_area_or_count_do_not_pass() -> None:
    model = _with_openings(_model())
    rooms = check_schedule(model, "rooms", parse_schedule("rooms", "number,name,area_m2\n102,,\n"))
    openings = check_schedule(model, "openings", parse_schedule("openings", "mark,count\nОК-1,\n"))
    assert rooms[0].status == openings[0].status == "not_evaluated"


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


@pytest.fixture
def schedule_client(tmp_path: Path) -> Iterator[tuple[TestClient, str]]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}")
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        model_id = projects.ensure_model(engine, "Schedules", "Architecture")
        path = tmp_path / "rooms.ifc"
        _model().write(path)
        revision = revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id
        yield client, f"/api/v1/revisions/{revision}/schedule-check"


def test_schedule_check_api(schedule_client: tuple[TestClient, str]) -> None:
    client, url = schedule_client
    ok = client.post(url, json={"kind": "rooms", "schedule_csv": "number,name,area_m2\n102,,29.5\n"})
    assert ok.status_code == 200, ok.text
    assert ok.json()[0] | {"global_ids": []} == {
        "key": "102", "issue": "match", "status": "pass", "expected": "102", "actual": "102",
        "global_ids": [],
    }  # fmt: skip
    bad = client.post(url, json={"kind": "rooms", "schedule_csv": "mark,count\n"})
    assert bad.status_code == 422
    header = "ifc_class,type,unit,quantity\n"
    ok_quantity = client.post(url, json={"kind": "quantities", "schedule_csv": header + "IfcSpace,,pcs,3\n"})
    assert ok_quantity.status_code == 200, ok_quantity.text
    assert ok_quantity.json()[0]["issue"] == "match"
    for ifc_class in ("IfcUnknown", "IfcRail", "IfcLengthMeasure"):
        bad_class = client.post(
            url,
            json={"kind": "quantities", "schedule_csv": f"{header}IfcSpace,,pcs,3\n\n{ifc_class},,pcs,1\n"},
        )
        assert bad_class.status_code == 400, bad_class.text
        message = bad_class.json()["error"]["message"]
        assert "schedule line 4" in message
        assert ifc_class in message


def _xlsx_rooms(
    area: float | str = 12.5, *, header: tuple[str, str, str] = ("NUMBER", "Name", "area_m2")
) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in [("Room schedule",), (), header, ("Office 101", "Office East", area)]:
        sheet.append(row)
    workbook.create_sheet("Other").append(("Unrelated sheet",))
    workbook.active = 1
    with BytesIO() as output:
        workbook.save(output)
        return output.getvalue()


@pytest.mark.parametrize(
    "header", [("NUMBER", "Name", "area_m2"), ("Номер помещения", "Наименование", "Площадь, м²")]
)
def test_rooms_schedule_xlsx_matches_csv(
    schedule_client: tuple[TestClient, str], header: tuple[str, str, str]
) -> None:
    client, url = schedule_client
    csv_result = client.post(
        url, json={"kind": "rooms", "schedule_csv": "number,name,area_m2\nOffice 101,Office East,12.5\n"}
    )
    result = client.post(
        f"{url}/xlsx", data={"kind": "rooms"}, files={"file": ("rooms.xlsx", _xlsx_rooms(header=header))}
    )
    assert result.status_code == csv_result.status_code == 200, result.text
    assert result.json() == csv_result.json()
    assert result.json()[0]["status"] == "pass"


def test_rooms_schedule_xlsx_keeps_sheet_row_in_parse_errors(schedule_client: tuple[TestClient, str]) -> None:
    client, url = schedule_client
    result = client.post(
        f"{url}/xlsx", data={"kind": "rooms"}, files={"file": ("rooms.xlsx", _xlsx_rooms("12.5 mm"))}
    )
    assert result.status_code == 422, result.text
    assert "schedule line 4: area_m2" in result.json()["error"]["message"]


@pytest.mark.parametrize(
    ("contents", "status"), [(b"not a workbook", 400), (b"PK\x03\x04invalid", 400), (b"x" * (2**21 + 1), 413)]
)
def test_rooms_schedule_xlsx_rejects_invalid_uploads(
    schedule_client: tuple[TestClient, str], contents: bytes, status: int
) -> None:
    client, url = schedule_client
    result = client.post(f"{url}/xlsx", data={"kind": "rooms"}, files={"file": ("rooms.xlsx", contents)})
    assert result.status_code == status, result.text


def test_rooms_schedule_xlsx_rejects_renamed_macro_workbook(schedule_client: tuple[TestClient, str]) -> None:
    client, url = schedule_client
    output = BytesIO()
    with ZipFile(BytesIO(_xlsx_rooms())) as source, ZipFile(output, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "[Content_Types].xml":
                content = content.replace(
                    b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
                    b"application/vnd.ms-excel.sheet.macroEnabled.main+xml",
                )
            target.writestr(name, content)
    result = client.post(
        f"{url}/xlsx", data={"kind": "rooms"}, files={"file": ("rooms.xlsx", output.getvalue())}
    )
    assert result.status_code == 400, result.text


def _cyrillic_font() -> str:
    for path in (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ):
        if path.is_file():
            font = TTFont("ScheduleCyrillic", str(path))
            pdfmetrics.registerFont(font)
            return font.fontName
    pytest.skip("No Cyrillic TrueType font available")


def _pdf_tables(*pages: list[tuple[str, ...]], font: str = "Helvetica", grid: bool = True) -> bytes:
    output = BytesIO()
    canvas = Canvas(output)
    for rows in pages:
        if rows:
            style = [("FONTNAME", (0, 0), (-1, -1), font)]
            if grid:
                style.append(("GRID", (0, 0), (-1, -1), 1, black))
            table = Table(rows, colWidths=[160] * len(rows[0]), style=style)
            _, height = table.wrapOn(canvas, 500, 700)
            table.drawOn(canvas, 40, 750 - height)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def _post_pdf(schedule_client: tuple[TestClient, str], contents: bytes, kind: str = "rooms") -> Response:
    client, url = schedule_client
    return client.post(f"{url}/pdf", data={"kind": kind}, files={"file": ("schedule.pdf", contents)})


@pytest.mark.parametrize("localized", [False, True])
def test_rooms_schedule_pdf_matches_csv_across_pages(
    schedule_client: tuple[TestClient, str], localized: bool
) -> None:
    client, url = schedule_client
    header = (
        ("Номер помещения", "Наименование", "Площадь, м²") if localized else ("number", "name", "area_m2")
    )
    font = _cyrillic_font() if localized else "Helvetica"
    data = _pdf_tables(
        [header, ("Office 101", "Office\nEast", "12,5")],
        [header, ("102", "Office West", "29.5")],
        [("WC", "", "4"), ("201", "Lobby", "40")],
        font=font,
    )
    csv_result = client.post(
        url,
        json={
            "kind": "rooms",
            "schedule_csv": (
                "number,name,area_m2\nOffice 101,Office East,12.5\n102,Office West,29.5\n"
                "WC,,4\n201,Lobby,40\n"
            ),
        },
    )
    response = _post_pdf(schedule_client, data)
    assert response.status_code == csv_result.status_code == 200, response.text
    assert response.json() == csv_result.json()


def test_rooms_schedule_pdf_falls_back_to_text_tables(schedule_client: tuple[TestClient, str]) -> None:
    data = _pdf_tables(
        [("number", "name", "area_m2"), ("101", "Hall", "12.5"), ("102", "", "29.5"), ("103", "Lobby", "35")],
        grid=False,
    )
    result = _post_pdf(schedule_client, data)
    assert result.status_code == 200, result.text
    assert result.json()[1]["key"] == "102"
    assert result.json()[1]["status"] == "pass"


def test_rooms_schedule_pdf_keeps_page_and_row_in_parse_errors(
    schedule_client: tuple[TestClient, str],
) -> None:
    header = ("number", "name", "area_m2")
    data = _pdf_tables([header, ("102", "Office West", "29.5")], [header, ("WC", "", "bad")])
    result = _post_pdf(schedule_client, data)
    assert result.status_code == 422, result.text
    assert "page 2 row 2: area_m2 must be a number" in result.json()["error"]["message"]


@pytest.mark.parametrize(
    ("contents", "status"), [(b"not a PDF", 400), (b"%PDF-invalid", 400), (b"x" * (5 * 2**20 + 1), 413)]
)
def test_rooms_schedule_pdf_rejects_invalid_uploads(
    schedule_client: tuple[TestClient, str], contents: bytes, status: int
) -> None:
    result = _post_pdf(schedule_client, contents)
    assert result.status_code == status, result.text


def test_rooms_schedule_pdf_requires_a_text_layer(schedule_client: tuple[TestClient, str]) -> None:
    result = _post_pdf(schedule_client, _pdf_tables([]))
    assert result.status_code == 422, result.text
    assert "no text layer; OCR is not supported" in result.json()["error"]["message"]


def test_rooms_schedule_pdf_caps_page_count(schedule_client: tuple[TestClient, str]) -> None:
    result = _post_pdf(schedule_client, _pdf_tables(*([[]] * 51)))
    assert result.status_code == 422, result.text
    assert "50 pages" in result.json()["error"]["message"]


def test_rooms_schedule_pdf_caps_extracted_text(
    schedule_client: tuple[TestClient, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("axiom.schedules._MAX_PDF_TEXT", 30)
    result = _post_pdf(
        schedule_client, _pdf_tables([("number", "name", "area_m2"), ("102", "Office West", "29.5")])
    )
    assert result.status_code == 422, result.text
    assert "exceeds 8 MiB of extracted text" in result.json()["error"]["message"]
