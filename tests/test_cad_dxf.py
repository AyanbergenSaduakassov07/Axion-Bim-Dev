"""CAD-to-BIM slice 1: DXF plan to IFC."""

from pathlib import Path

import ifcopenshell
import pytest
from ezdxf.filemanagement import new as new_dxf
from typer.testing import CliRunner

from axiom.cad.dxf_plan import CadPlanError, read_dxf_plan
from axiom.cad.to_ifc import plan_to_ifc
from axiom.cli import app


def _rect(x: float, y: float, w: float, h: float) -> list[tuple[float, float]]:
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _dxf(path: Path, units: int = 4, walls: bool = True) -> Path:
    doc = new_dxf("R2018")
    doc.header["$INSUNITS"] = units
    doc.layers.add("A-WALL")
    doc.layers.add("A-ROOM")
    msp = doc.modelspace()
    if walls:  # 5 m x 4 m room, 200 mm walls, drawn in mm
        for rect in (
            _rect(0, 0, 5000, 200),
            _rect(0, 3800, 5000, 200),
            _rect(0, 200, 200, 3600),
            _rect(4800, 200, 200, 3600),
        ):
            msp.add_lwpolyline(rect, close=True, dxfattribs={"layer": "A-WALL"})
    msp.add_lwpolyline(_rect(200, 200, 4600, 3600), close=True, dxfattribs={"layer": "A-ROOM"})
    msp.add_text("Класс 101", dxfattribs={"layer": "A-ROOM", "insert": (2500, 2000)})
    doc.saveas(path)
    return path


def test_plan_and_ifc(tmp_path: Path) -> None:
    plan = read_dxf_plan(_dxf(tmp_path / "a.dxf"))
    assert len(plan.walls) == 4
    assert [s.label for s in plan.spaces] == ["Класс 101"]
    model = plan_to_ifc(plan, "a")
    assert len(model.by_type("IfcWall")) == 4
    (space,) = model.by_type("IfcSpace")
    area = next(
        p.AreaValue
        for r in space.IsDefinedBy
        for p in r.RelatingPropertyDefinition.Quantities
        if p.Name == "NetFloorArea"
    )
    assert area == pytest.approx(4.6 * 3.6, rel=0.01)


def test_unknown_units_need_override(tmp_path: Path) -> None:
    path = _dxf(tmp_path / "u.dxf", units=0)
    with pytest.raises(CadPlanError, match="unit"):
        read_dxf_plan(path)
    assert len(read_dxf_plan(path, unit_scale=0.001).walls) == 4


def test_non_rectangular_wall_is_warned_and_skipped(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    doc.header["$INSUNITS"] = 6
    doc.layers.add("WALLS")
    doc.modelspace().add_lwpolyline(
        [(0, 0), (4, 0), (4, 1), (1, 1), (0, 3)], close=True, dxfattribs={"layer": "WALLS"}
    )
    doc.saveas(tmp_path / "w.dxf")
    plan = read_dxf_plan(tmp_path / "w.dxf")
    assert plan.walls == ()
    assert any("not a thin rectangle" in w for w in plan.warnings)


def test_cli_round_trip(tmp_path: Path) -> None:
    out = tmp_path / "out.ifc"
    result = CliRunner().invoke(app, ["cad-to-ifc", str(_dxf(tmp_path / "c.dxf")), str(out)])
    assert result.exit_code == 0, result.output
    assert len(ifcopenshell.open(str(out)).by_type("IfcWall")) == 4


def test_cli_clean_error_on_unknown_units(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app, ["cad-to-ifc", str(_dxf(tmp_path / "d.dxf", units=0)), str(tmp_path / "o.ifc")]
    )
    assert result.exit_code == 2
    assert "Traceback" not in result.output
