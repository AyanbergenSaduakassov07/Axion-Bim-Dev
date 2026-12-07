import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import pytest

from axiom.authoring import AuthoringError, Building
from axiom.rules.mvd import run_mvd

ROOM = [
    {"type": "slab", "x": 0, "y": 0, "width": 10, "depth": 8},
    {"type": "wall", "id": "s", "from": [0, 0], "to": [10, 0], "external": True, "thickness": 0.3},
    {"type": "wall", "from": [10, 0], "to": [10, 8], "external": True, "thickness": 0.3},
    {"type": "door", "host": "s", "offset": 2, "fire_rating": "EI30"},
    {"type": "window", "host": "s", "offset": 5, "width": 2},
    {"type": "space", "name": "101", "long_name": "Open office", "x": 0, "y": 0, "width": 10, "depth": 8},
    {"type": "column", "x": 5, "y": 4},
    {"type": "beam", "from": [0, 4], "to": [10, 4]},
    {"type": "furniture", "kind": "desk", "x": 1, "y": 1, "rotation": 90},
    {"type": "stair", "x": 7, "y": 1, "direction": 90},
]


def _model(b: Building) -> ifcopenshell.file:
    return ifcopenshell.file.from_string(b.to_bytes().decode())


def test_builds_storeys_with_every_element_type_and_valid_geometry(tmp_path) -> None:
    b = Building("Office", [4.2, 3.6], crs="EPSG:32642")
    b.add(0, ROOM)
    assert b.copy_storey(0, [1]) == len(ROOM)
    m = _model(b)
    storeys = m.by_type("IfcBuildingStorey")
    assert [s.Elevation for s in storeys] == [0.0, 4.2]
    for cls, n in (("IfcWall", 4), ("IfcDoor", 2), ("IfcWindow", 2), ("IfcSpace", 2), ("IfcStair", 2)):
        assert len(m.by_type(cls)) == n, cls
    door = m.by_type("IfcDoor")[0]
    assert (
        door.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement.Name
        == "External wall"
    )
    assert ifcopenshell.util.element.get_pset(door, "Pset_DoorCommon")["FireRating"] == "EI30"
    space = m.by_type("IfcSpace")[0]
    assert ifcopenshell.util.element.get_pset(space, "Qto_SpaceBaseQuantities")[
        "NetFloorArea"
    ] == pytest.approx(80)
    assert ifcopenshell.util.element.get_container(m.by_type("IfcDoor")[1]).Name == "Level 02"
    stair = ifcopenshell.util.element.get_pset(m.by_type("IfcStair")[0], "Pset_StairCommon")
    assert stair["NumberOfRiser"] * stair["RiserHeight"] == pytest.approx(4.2, abs=1e-3)

    # Axiom's audit flagged these on the first agent-built office (SPS005 GEM111 MAT-001 QTO-001 GRF003)
    assert all(not o.ContainedInStructure for o in m.by_type("IfcOpeningElement"))
    # G-17: Axiom output declares IFC4 Reference View 1.2 and keeps to its entity types
    ifc = tmp_path / "office.ifc"
    ifc.write_bytes(b.to_bytes())
    assert run_mvd(ifc, model_id=1).counts == {"MVD-001": {"pass": 1}, "MVD-002": {"pass": 1}}
    for e in m.by_type("IfcColumn") + m.by_type("IfcSlab") + m.by_type("IfcWall"):
        assert ifcopenshell.util.element.get_material(e), e.is_a()
    assert ifcopenshell.util.element.get_pset(m.by_type("IfcColumn")[0], "Qto_ColumnBaseQuantities")[
        "NetVolume"
    ]
    assert m.by_type("IfcProjectedCRS")[0].Name == "EPSG:32642"
    window_items = m.by_type("IfcWindow")[0].Representation.Representations[0].Items
    assert window_items[0].StyledByItem, "windows carry a glass colour for the viewer"

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    upper = m.by_type("IfcStair")[1]
    zs = ifcopenshell.geom.create_shape(settings, upper).geometry.verts[2::3]
    assert min(zs) == pytest.approx(4.2, abs=1e-3)  # second storey placed at its elevation
    for product in m.by_type("IfcElement"):
        assert ifcopenshell.geom.create_shape(settings, product).geometry.verts, product.is_a()


def test_refuses_bad_specs_with_a_clear_message() -> None:
    b = Building("Office", [3.6])
    with pytest.raises(AuthoringError, match="host wall"):
        b.add(0, [{"type": "door", "host": "nope", "offset": 1}])
    with pytest.raises(AuthoringError, match="unknown element type"):
        b.add(0, [{"type": "lift"}])
    with pytest.raises(AuthoringError, match="storey index"):
        b.add(3, [])
    with pytest.raises(AuthoringError, match="thickness"):
        b.add(0, [{"type": "wall", "from": [0, 0], "to": [5, 0], "thickness": 9}])
