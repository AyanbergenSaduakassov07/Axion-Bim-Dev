"""Known-answer room programme checks using a generated IFC with three spaces."""

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.unit
import pytest
from typer.testing import CliRunner, Result

from axiom.cli import app
from axiom.rooms import room_spaces

HEADER = "match,count_min,count_max,area_min_m2,area_max_m2\n"


def _model(area_prefix: str | None = None) -> ifcopenshell.file:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Room programme fixture")
    length = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI")
    area = ifcopenshell.api.unit.add_si_unit(model, unit_type="AREAUNIT", prefix=area_prefix)
    ifcopenshell.api.unit.assign_unit(model, units=[length, area])
    scale = 1_000_000 if area_prefix == "MILLI" else 1
    for name, long_name, quantities in (
        ("Office 101", "Office East", {"NetFloorArea": 12.5, "GrossFloorArea": 20.0}),
        ("102", "Office West", {"GrossFloorArea": 29.5}),
        ("WC", None, {}),
    ):
        space = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name=name)
        space.LongName = long_name
        if quantities:
            qto = ifcopenshell.api.pset.add_qto(model, product=space, name="Qto_SpaceBaseQuantities")
            ifcopenshell.api.pset.edit_qto(
                model, qto=qto, properties={key: value * scale for key, value in quantities.items()}
            )
    return model


@pytest.fixture
def room_model() -> ifcopenshell.file:
    return _model()


def _run_rooms(tmp_path: Path, model: ifcopenshell.file, programme: str, *options: str) -> Result:
    model_path = tmp_path / "rooms.ifc"
    model.write(model_path)
    programme_path = tmp_path / "programme.csv"
    programme_path.write_text(programme, encoding="utf-8")
    return CliRunner().invoke(app, ["rooms", str(model_path), "--programme", str(programme_path), *options])


@pytest.mark.parametrize("area_prefix", [None, "MILLI"])
def test_rooms_match_each_space_once_and_convert_project_area_units(
    tmp_path: Path, area_prefix: str | None
) -> None:
    model = _model(area_prefix)
    first, second, _ = model.by_type("IfcSpace")
    result = _run_rooms(tmp_path, model, HEADER + "Office*,2,2,42,42\n", "--json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [
        {
            "match": "Office*",
            "count_min": 2,
            "count_max": 2,
            "area_min_m2": 42,
            "area_max_m2": 42,
            "count": 2,
            "area_m2": 42,
            "global_ids": sorted([first.GlobalId, second.GlobalId]),
            "status": "pass",
        }
    ]


@pytest.mark.parametrize(
    ("row", "expected", "exit_code"),
    [
        ("Office*,3,,,", (2, 42, "fail"), 1),
        ("Office*,,1,,", (2, 42, "fail"), 1),
        ("Office*,,,43,", (2, 42, "fail"), 1),
        ("Office*,,,,41", (2, 42, "fail"), 1),
        ("Office 101,1,1,,", (1, 12.5, "pass"), 0),
        ("office*,0,0,,", (0, 0, "pass"), 0),
        ("WC,1,1,1,5", (1, None, "not_evaluated"), 1),
        ("WC,1,1,,", (1, None, "pass"), 0),  # count-only row needs no area
        ("*,4,,1,", (3, None, "fail"), 1),
        ("Office 101,,,12.5000000001,", (1, 12.5, "pass"), 0),  # float noise
    ],
)
def test_rooms_row_verdict(
    tmp_path: Path,
    room_model: ifcopenshell.file,
    row: str,
    expected: tuple[int, float | None, str],
    exit_code: int,
) -> None:
    result = _run_rooms(tmp_path, room_model, HEADER + row + "\n", "--json")

    assert result.exit_code == exit_code, result.output
    (data,) = json.loads(result.stdout)
    assert (data["count"], data["area_m2"], data["status"]) == expected
    assert len(data["global_ids"]) == expected[0]


def test_rooms_table_shows_full_verdicts_and_global_ids(
    tmp_path: Path, room_model: ifcopenshell.file, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    result = _run_rooms(tmp_path, room_model, HEADER + "Office*,2,,42,\nWC,1,,1,\n")

    assert result.exit_code == 1, result.output
    for cell in ("Office*", "Count", "Area", "42", "pass", "not_evaluated"):
        assert cell in result.stdout
    for space in room_model.by_type("IfcSpace"):
        assert space.GlobalId in result.stdout


@pytest.mark.parametrize(
    ("programme", "message"),
    [
        (HEADER.replace("count_min", "min_count") + "Office*,2,,,\n", "header"),
        (HEADER + "Office*,two,,,\n", "count_min"),
        (HEADER + "Office*,3,2,,\n", "count_min"),
        (HEADER + "Office*,,,43,42\n", "area_min_m2"),
        (HEADER + "Office*,,,NaN,\n", "area_min_m2"),
        (HEADER + "Office*,2\n", "line 2"),
        (HEADER + '"Office*,2,,,\n', "line 2"),
    ],
)
def test_rooms_rejects_invalid_csv(
    tmp_path: Path, room_model: ifcopenshell.file, programme: str, message: str
) -> None:
    result = _run_rooms(tmp_path, room_model, programme, "--json")

    assert result.exit_code == 2, result.output
    assert not result.stdout
    assert "programme" in result.stderr and message in result.stderr


def test_rooms_rejects_invalid_ifc(tmp_path: Path) -> None:
    model_path = tmp_path / "broken.ifc"
    model_path.write_text("not an IFC file", encoding="utf-8")
    programme_path = tmp_path / "programme.csv"
    programme_path.write_text(HEADER + "Office*,2,,,\n", encoding="utf-8")

    result = CliRunner().invoke(app, ["rooms", str(model_path), "--programme", str(programme_path), "--json"])

    assert result.exit_code == 2, result.output
    assert not result.stdout
    assert "IFC" in result.stderr


def test_room_spaces_skip_revit_area_scheme_zones() -> None:
    model = _model()
    zone = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name="BTA zone")
    pset = ifcopenshell.api.pset.add_pset(model, product=zone, name="Pset_SpaceCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Category": "Areas"})
    assert [s.Name for s in room_spaces(model)] == ["Office 101", "102", "WC"]
