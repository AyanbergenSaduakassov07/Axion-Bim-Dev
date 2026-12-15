"""CAD-to-BIM storeys: taken only from layer names, never guessed."""

from pathlib import Path

import pytest
from ezdxf.document import Drawing
from ezdxf.filemanagement import new as new_dxf

from axiom.cad.dxf_plan import CadPlanError, _layer_level, read_dxf_levels, read_dxf_plan
from axiom.cad.to_ifc import levels_to_ifc


def _room(doc: Drawing, layer: str, x0: float = 0.0) -> None:
    doc.layers.add(layer) if layer not in doc.layers else None
    pts = [(x0, 0), (x0 + 4, 0), (x0 + 4, 3), (x0, 3)]
    doc.modelspace().add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def _wall(doc: Drawing, layer: str) -> None:
    if layer not in doc.layers:
        doc.layers.add(layer)
    doc.modelspace().add_lwpolyline(
        [(0, 0), (6, 0), (6, 0.2), (0, 0.2)], close=True, dxfattribs={"layer": layer}
    )


def _save(doc: Drawing, path: Path) -> Path:
    doc.header["$INSUNITS"] = 6
    doc.saveas(path)
    return path


@pytest.mark.parametrize(
    ("layer", "level"),
    [
        ("A-WALL-L2", 2),
        ("WALL_LEVEL03", 3),
        ("ROOM-2F", 2),
        ("Стены 2 этаж", 2),
        ("стены этаж 4", 4),
        ("A-WALL", None),
        ("A-WALL-FIRE", None),
        ("WALL-LAYER", None),
    ],
)
def test_layer_level(layer: str, level: int | None) -> None:
    assert _layer_level(layer) == level


def test_two_storeys_become_two_ifc_storeys(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    for layer in ("A-WALL-L1", "A-WALL-L2"):
        _wall(doc, layer)
    _room(doc, "A-ROOM-L1")
    _room(doc, "A-ROOM-L2")
    plans = read_dxf_levels(_save(doc, tmp_path / "two.dxf"))
    assert [(len(p.walls), len(p.spaces)) for p in plans] == [(1, 1), (1, 1)]
    model = levels_to_ifc(plans, "two")
    assert len(model.by_type("IfcBuildingStorey")) == 2
    assert len(model.by_type("IfcWall")) == 2


def test_unmarked_geometry_beside_several_storeys_is_refused(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _wall(doc, "A-WALL-L1")
    _wall(doc, "A-WALL-L2")
    doc.layers.add("A-DOOR")
    block = doc.blocks.new("D")
    block.add_lwpolyline([(0, 0), (0.9, 0), (0.9, 0.1), (0, 0.1)], close=True)
    doc.modelspace().add_blockref("D", (1, 0), dxfattribs={"layer": "A-DOOR"})
    with pytest.raises(CadPlanError, match="no marker on: A-DOOR"):
        read_dxf_levels(_save(doc, tmp_path / "mixed.dxf"))


def test_unmarked_labels_reach_every_storey(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _room(doc, "A-ROOM-L1")
    _room(doc, "A-ROOM-L2")
    doc.layers.add("A-ROOM-TEXT")
    doc.modelspace().add_text("Hall", dxfattribs={"layer": "A-ROOM-TEXT", "insert": (2, 1.5)})
    plans = read_dxf_levels(_save(doc, tmp_path / "labels.dxf"))
    assert [p.spaces[0].label for p in plans] == ["Hall", "Hall"]


@pytest.mark.parametrize("layer", ["A-WALL-F30", "A-WALL-F90", "S-COLS-F1", "A-WALL-150"])
def test_fire_rating_and_thickness_codes_are_not_storeys(layer: str) -> None:
    assert _layer_level(layer) is None


def test_markers_on_annotation_layers_do_not_make_storeys(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _wall(doc, "A-WALL")
    for layer in ("A-ANNO-L1", "A-ANNO-L2"):
        doc.layers.add(layer)
    assert len(read_dxf_levels(_save(doc, tmp_path / "anno.dxf"))) == 1


def test_huge_minsert_is_refused(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    doc.layers.add("A-DOOR")
    doc.blocks.new("D")
    doc.modelspace().add_blockref(
        "D", (0, 0), dxfattribs={"layer": "A-DOOR", "row_count": 1000, "column_count": 1000}
    )
    with pytest.raises(CadPlanError, match="too many door/window"):
        read_dxf_levels(_save(doc, tmp_path / "huge.dxf"))


def test_one_marker_beside_unmarked_layers_is_read_as_one_storey(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _wall(doc, "A-WALL")
    _wall(doc, "A-WALL-L2")
    (plan,) = read_dxf_levels(_save(doc, tmp_path / "half.dxf"))
    assert any("only some layers carry a storey marker" in w for w in plan.warnings)


def test_single_or_unmarked_drawing_is_one_storey(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _wall(doc, "A-WALL-L3")
    path = _save(doc, tmp_path / "one.dxf")
    assert len(read_dxf_levels(path)) == 1
    assert len(read_dxf_plan(path).walls) == 1


def test_read_dxf_plan_refuses_several_storeys(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    _wall(doc, "A-WALL-L1")
    _wall(doc, "A-WALL-L2")
    with pytest.raises(CadPlanError, match="2 storeys"):
        read_dxf_plan(_save(doc, tmp_path / "multi.dxf"))


def test_minsert_array_places_each_copy(tmp_path: Path) -> None:
    doc = new_dxf("R2018")
    doc.layers.add("A-DOOR")
    _wall(doc, "A-WALL")
    block = doc.blocks.new("D")
    block.add_lwpolyline([(0, 0), (0.9, 0), (0.9, 0.1), (0, 0.1)], close=True)
    doc.modelspace().add_blockref(
        "D", (1, 0), dxfattribs={"layer": "A-DOOR", "row_count": 1, "column_count": 3, "column_spacing": 1.5}
    )
    (plan,) = read_dxf_levels(_save(doc, tmp_path / "minsert.dxf"))
    assert len(plan.openings) == 3
