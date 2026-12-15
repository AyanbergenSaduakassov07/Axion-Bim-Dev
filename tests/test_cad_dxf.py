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


def _plan_of(tmp_path: Path, build, units: int = 6):  # type: ignore[no-untyped-def]
    doc = new_dxf("R2018")
    doc.header["$INSUNITS"] = units
    for layer in ("A-WALL", "A-ROOM", "A-AREA", "A-DOOR", "A-WALL-DEMO"):
        doc.layers.add(layer)
    build(doc.modelspace())
    doc.saveas(tmp_path / "p.dxf")
    return read_dxf_plan(tmp_path / "p.dxf")


def test_rotated_wall_centre_line_and_thickness(tmp_path: Path) -> None:
    import math  # noqa: PLC0415

    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    pts = [(0, 0), (10 * c, 10 * s), (10 * c - 0.2 * s, 10 * s + 0.2 * c), (-0.2 * s, 0.2 * c)]
    plan = _plan_of(tmp_path, lambda m: m.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-WALL"}))
    (wall,) = plan.walls
    assert wall.thickness == pytest.approx(0.2)
    assert math.dist(wall.start, wall.end) == pytest.approx(10)


def test_mirrored_polyline_is_placed_in_world_coordinates(tmp_path: Path) -> None:
    def build(m) -> None:  # type: ignore[no-untyped-def]
        m.add_lwpolyline(
            _rect(0, 0, 5, 0.2), close=True, dxfattribs={"layer": "A-WALL", "extrusion": (0, 0, -1)}
        )

    (wall,) = _plan_of(tmp_path, build).walls
    assert max(wall.start[0], wall.end[0]) <= 1e-9  # mirrored to x in [-5, 0]


@pytest.mark.parametrize(
    "pts", [[(0, 0), (10, 0), (11, 0.2), (1, 0.2)], [(0, 0), (1, 0), (0.8, 5), (0.2, 5)]]
)
def test_skewed_or_trapezoid_outline_is_not_a_wall(tmp_path: Path, pts: list[tuple[float, float]]) -> None:
    plan = _plan_of(tmp_path, lambda m: m.add_lwpolyline(pts, close=True, dxfattribs={"layer": "A-WALL"}))
    assert plan.walls == ()
    assert plan.warnings


def test_repeated_closing_point_still_a_wall(tmp_path: Path) -> None:
    pts = [*_rect(0, 0, 5, 0.2), (0, 0)]
    plan = _plan_of(tmp_path, lambda m: m.add_lwpolyline(pts, dxfattribs={"layer": "A-WALL"}))
    assert len(plan.walls) == 1


def test_labels_only_from_room_layers_and_mtext_is_plain(tmp_path: Path) -> None:
    def build(m) -> None:  # type: ignore[no-untyped-def]
        m.add_lwpolyline(_rect(0, 0, 4, 4), close=True, dxfattribs={"layer": "A-ROOM"})
        m.add_text("D12", dxfattribs={"layer": "A-DOOR", "insert": (1, 1)})
        m.add_mtext("Kitchen\\PRoom 12", dxfattribs={"layer": "A-ROOM", "insert": (2, 2)})

    (space,) = _plan_of(tmp_path, build).spaces
    assert space.label == "Kitchen\nRoom 12"


def test_wrapping_zone_polygon_is_not_double_counted(tmp_path: Path) -> None:
    def build(m) -> None:  # type: ignore[no-untyped-def]
        m.add_lwpolyline(_rect(0, 0, 10, 10), close=True, dxfattribs={"layer": "A-AREA"})
        m.add_lwpolyline(_rect(2, 2, 3, 3), close=True, dxfattribs={"layer": "A-ROOM"})

    plan = _plan_of(tmp_path, build)
    assert len(plan.spaces) == 1
    assert any("zone" in w for w in plan.warnings)


def test_arc_edge_is_flattened_not_chorded(tmp_path: Path) -> None:
    def build(m) -> None:  # type: ignore[no-untyped-def]
        m.add_lwpolyline(
            [(0, 0, 0, 0, 1), (4, 0, 0, 0, 0)], format="xyseb", close=True, dxfattribs={"layer": "A-ROOM"}
        )

    (space,) = _plan_of(tmp_path, build).spaces
    assert len(space.points) > 4  # semicircle approximated by segments


def test_skipped_entities_are_reported(tmp_path: Path) -> None:
    def build(m) -> None:  # type: ignore[no-untyped-def]
        m.add_arc((0, 0), 1, 0, 90, dxfattribs={"layer": "A-WALL"})
        m.add_lwpolyline(_rect(0, 0, 5, 0.2), close=True, dxfattribs={"layer": "A-WALL-DEMO"})

    plan = _plan_of(tmp_path, build)
    assert plan.walls == ()  # demolition layer is excluded
    assert "unsupported entity: ARC on layer A-WALL" in plan.warnings


def test_non_finite_unit_scale_rejected(tmp_path: Path) -> None:
    path = _dxf(tmp_path / "n.dxf")
    with pytest.raises(CadPlanError, match="finite"):
        read_dxf_plan(path, unit_scale=float("nan"))


def test_far_from_origin_is_shifted_and_wrong_units_are_a_clean_error(tmp_path: Path) -> None:
    plan = _plan_of(
        tmp_path,
        lambda m: m.add_lwpolyline(
            _rect(500000, 5600000, 5, 0.2), close=True, dxfattribs={"layer": "A-WALL"}
        ),
    )
    model = plan_to_ifc(plan, "far")
    assert "x=500000.000" in model.by_type("IfcProject")[0].Description
    wrong = _dxf(tmp_path / "m.dxf", units=6)  # mm drawing declared as metres: 5000 m span
    result = CliRunner().invoke(app, ["cad-to-ifc", str(wrong), str(tmp_path / "w.ifc")])
    assert result.exit_code == 2
    assert "check the drawing units" in result.output
    assert "Traceback" not in result.output
