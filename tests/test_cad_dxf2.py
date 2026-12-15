"""CAD-to-BIM slice 2 fixtures built as DXF drawings."""

import math
from pathlib import Path

import pytest
from ezdxf.document import Drawing
from ezdxf.filemanagement import new as new_dxf

from axiom.cad.dxf_plan import CadPlan, CadPlanError, read_dxf_plan
from axiom.cad.to_ifc import plan_to_ifc


def _drawing(units: int = 6) -> Drawing:
    doc = new_dxf("R2018")
    doc.header["$INSUNITS"] = units
    doc.layers.add("A-WALL")
    return doc


def _read(doc: Drawing, path: Path) -> CadPlan:
    doc.saveas(path)
    return read_dxf_plan(path)


def _line(doc: Drawing, start: tuple[float, float], end: tuple[float, float]) -> None:
    doc.modelspace().add_line(start, end, dxfattribs={"layer": "A-WALL"})


def test_parallel_lines_use_only_the_overlap(tmp_path: Path) -> None:
    doc = _drawing(4)
    _line(doc, (0, 0), (5000, 0))
    _line(doc, (7000, 200), (1000, 200))
    plan = _read(doc, tmp_path / "overlap.dxf")
    (wall,) = plan.walls
    assert wall.thickness == pytest.approx(0.2)
    assert math.dist(wall.start, wall.end) == pytest.approx(4)
    assert sorted((wall.start, wall.end)) == [(1, 0.1), (5, 0.1)]
    assert plan.warnings == ("part of a LINE on layer A-WALL has no partner face: not a wall",)


def test_unpaired_line_warns_and_edges_are_used_once(tmp_path: Path) -> None:
    doc = _drawing()
    for y in (0, 0.2, 0.4):
        _line(doc, (0, y), (5, y))
    plan = _read(doc, tmp_path / "unpaired.dxf")
    assert len(plan.walls) == 1
    assert plan.warnings == ("unsupported entity: LINE on layer A-WALL",)


def test_crossing_wall_pairs_stay_separate(tmp_path: Path) -> None:
    doc = _drawing()
    _line(doc, (0, 0), (5, 0))
    _line(doc, (2, -2), (2, 2))
    _line(doc, (0, 0.2), (5, 0.2))
    _line(doc, (2.3, -2), (2.3, 2))
    plan = _read(doc, tmp_path / "crossing.dxf")
    assert sorted(w.thickness for w in plan.walls) == pytest.approx([0.2, 0.3])
    assert plan.warnings == ()


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ((0, 0.2), (5, 0.27), 1),
        ((0, 0.2), (5, 0.30), 0),
        ((0, 0.04), (5, 0.04), 0),
        ((0, 0.61), (5, 0.61), 0),
        ((4.6, 0.2), (6, 0.2), 0),
    ],
)
def test_line_pair_limits(
    tmp_path: Path, start: tuple[float, float], end: tuple[float, float], expected: int
) -> None:
    doc = _drawing()
    _line(doc, (0, 0), (5, 0))
    _line(doc, start, end)
    assert len(_read(doc, tmp_path / "limits.dxf").walls) == expected


@pytest.mark.parametrize(
    ("layer", "kind", "ifc_class", "height", "sill"),
    [("А-ДВЕРЬ", "door", "IfcDoor", 2.1, 0), ("A-GLAZ", "window", "IfcWindow", 1.5, 0.9)],
)
def test_opening_uses_nearest_wall_and_transformed_block_width(
    tmp_path: Path, *, layer: str, kind: str, ifc_class: str, height: float, sill: float
) -> None:
    doc = _drawing(4)
    _line(doc, (0, 0), (4000, 4000))
    _line(doc, (0, 200), (4000, 4200))
    _line(doc, (0, 500), (4000, 4500))
    _line(doc, (0, 700), (4000, 4700))
    block = doc.blocks.new("Opening")
    block.add_lwpolyline([(0, 0), (500, 0), (500, 200), (0, 200)], close=True)
    doc.modelspace().add_blockref(
        block.name, (1000, 1600), dxfattribs={"layer": layer, "rotation": 45, "xscale": 2}
    )
    plan = _read(doc, tmp_path / "opening.dxf")
    (opening,) = plan.openings
    assert (opening.kind, opening.wall_index) == (kind, 1)
    assert opening.offset_along_wall == pytest.approx(0.95 * math.sqrt(2))
    assert opening.width == pytest.approx(1)
    assert plan.warnings == ()

    model = plan_to_ifc(plan, "Opening")
    (filler,) = model.by_type(ifc_class)
    (hole,) = model.by_type("IfcOpeningElement")
    assert filler.OverallWidth == pytest.approx(1)
    assert filler.OverallHeight == pytest.approx(height)
    assert hole.ObjectPlacement.RelativePlacement.Location.Coordinates[2] == pytest.approx(sill)
    assert hole.VoidsElements[0].RelatingBuildingElement == model.by_type("IfcWall")[1]
    assert hole.HasFillings[0].RelatedBuildingElement == filler


def test_mirrored_insert_uses_world_coordinates_and_outline_wall(tmp_path: Path) -> None:
    doc = _drawing()
    doc.modelspace().add_lwpolyline(
        [(-5, 0), (0, 0), (0, 0.2), (-5, 0.2)], close=True, dxfattribs={"layer": "A-WALL"}
    )
    block = doc.blocks.new("Opening")
    block.add_line((0, 0), (0.8, 0))
    doc.modelspace().add_blockref(
        block.name, (2, 0.1), dxfattribs={"layer": "A-DOOR", "extrusion": (0, 0, -1)}
    )
    plan = _read(doc, tmp_path / "mirrored.dxf")
    (opening,) = plan.openings
    assert opening.offset_along_wall == pytest.approx(2)
    assert opening.width == pytest.approx(0.8)
    assert plan.warnings == ()


@pytest.mark.parametrize(("layer", "kind"), [("A-DOOR", "door"), ("ОКНО", "window")])
def test_opening_beyond_wall_endpoint_warns(tmp_path: Path, layer: str, kind: str) -> None:
    doc = _drawing()
    _line(doc, (0, 0), (5, 0))
    _line(doc, (0, 0.2), (5, 0.2))
    block = doc.blocks.new("Opening")
    block.add_line((0, 0), (1, 0))
    doc.modelspace().add_blockref(block.name, (6, 0.1), dxfattribs={"layer": layer})
    plan = _read(doc, tmp_path / "far.dxf")
    assert plan.openings == ()
    assert any(kind in warning and "no wall within 0.5 m" in warning for warning in plan.warnings)


@pytest.mark.parametrize(("layer", "width"), [("Door", 0.9), ("Window", 1.2)])
def test_empty_block_uses_warned_default_width(tmp_path: Path, layer: str, width: float) -> None:
    doc = _drawing()
    _line(doc, (0, 0), (5, 0))
    _line(doc, (0, 0.2), (5, 0.2))
    block = doc.blocks.new("Empty")
    doc.modelspace().add_blockref(block.name, (1, 0.1), dxfattribs={"layer": layer})
    plan = _read(doc, tmp_path / "empty.dxf")
    (opening,) = plan.openings
    assert opening.width == pytest.approx(width)
    assert any("block width" in warning and f"{width} m" in warning for warning in plan.warnings)


def test_too_many_wall_lines_raise_but_other_layers_do_not(tmp_path: Path) -> None:
    doc = _drawing()
    for i in range(2001):
        doc.modelspace().add_line((0, i), (1, i), dxfattribs={"layer": "HATCH"})
    assert read_dxf_plan(_saved(doc, tmp_path / "hatch.dxf")).walls == ()
    for i in range(2001):
        _line(doc, (0, i), (1, i))
    with pytest.raises(CadPlanError, match="^too many LINE entities$"):
        _read(doc, tmp_path / "many.dxf")


def _saved(doc: Drawing, path: Path) -> Path:
    doc.saveas(path)
    return path


def _wall5(doc: Drawing, reverse: bool = False) -> None:
    a, b = ((5, 0), (0, 0)) if reverse else ((0, 0), (5, 0))
    _line(doc, a, b)
    _line(doc, (a[0], 0.2), (b[0], 0.2))


def _door(doc: Drawing, at: tuple[float, float], rotation: float = 0, layer: str = "A-DOOR") -> None:
    if "Door" not in doc.blocks:
        doc.blocks.new("Door").add_line((0, 0), (0.9, 0))  # swings from the insert point to +0.9 m
    doc.modelspace().add_blockref("Door", at, dxfattribs={"layer": layer, "rotation": rotation})


@pytest.mark.parametrize(
    ("reverse", "at", "rotation", "start"),
    [(True, (1, 0), 0, 3.1), (False, (1.9, 0), 180, 1.0), (False, (1, 0), 0, 1.0)],
)
def test_opening_covers_the_drawn_block_whatever_the_direction(
    tmp_path: Path, *, reverse: bool, at: tuple[float, float], rotation: float, start: float
) -> None:
    doc = _drawing()
    doc.layers.add("A-DOOR")
    _wall5(doc, reverse)
    _door(doc, at, rotation)
    (opening,) = _read(doc, tmp_path / "dir.dxf").openings
    assert opening.offset_along_wall == pytest.approx(start)
    assert opening.width == pytest.approx(0.9)


def test_door_in_a_wall_gap_bridges_the_broken_faces(tmp_path: Path) -> None:
    doc = _drawing()
    doc.layers.add("A-DOOR")
    for y in (0, 0.2):
        _line(doc, (0, y), (2, y))
        _line(doc, (2.9, y), (5, y))
    _door(doc, (2, 0))
    plan = _read(doc, tmp_path / "gap.dxf")
    (wall,) = plan.walls
    (opening,) = plan.openings
    assert math.dist(wall.start, wall.end) == pytest.approx(5)
    assert (opening.offset_along_wall, opening.width) == pytest.approx((2, 0.9))
    assert len(plan_to_ifc(plan, "gap").by_type("IfcDoor")) == 1


def test_door_that_overruns_its_wall_warns_and_is_skipped(tmp_path: Path) -> None:
    doc = _drawing()
    doc.layers.add("A-DOOR")
    _wall5(doc)
    _door(doc, (4.6, 0))
    plan = _read(doc, tmp_path / "overrun.dxf")
    assert plan.openings == ()
    assert any("does not fit" in w for w in plan.warnings)


def test_one_broken_face_keeps_both_wall_pieces(tmp_path: Path) -> None:
    doc = _drawing()
    _line(doc, (0, 0), (10, 0))
    _line(doc, (0, 0.2), (4, 0.2))
    _line(doc, (5, 0.2), (10, 0.2))
    plan = _read(doc, tmp_path / "t.dxf")
    assert sorted(round(math.dist(w.start, w.end), 6) for w in plan.walls) == [4, 5]
    assert plan.warnings == ("part of a LINE on layer A-WALL has no partner face: not a wall",)


def test_odd_block_width_and_duplicate_inserts_do_not_break_the_import(tmp_path: Path) -> None:
    doc = _drawing()
    doc.layers.add("A-GLAZ")
    _wall5(doc)
    doc.blocks.new("Tiny").add_line((0, 0), (0.2, 0))
    doc.modelspace().add_blockref("Tiny", (1, 0), dxfattribs={"layer": "A-GLAZ"})
    _door(doc, (3, 0), layer="A-GLAZ")
    _door(doc, (3, 0), layer="A-GLAZ")
    plan = _read(doc, tmp_path / "odd.dxf")
    assert len(plan.openings) == 1
    assert any("outside" in w for w in plan.warnings)
    assert any("overlaps another opening" in w for w in plan.warnings)
    assert len(plan_to_ifc(plan, "odd").by_type("IfcWindow")) == 1
