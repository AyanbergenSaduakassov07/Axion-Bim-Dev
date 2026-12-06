"""G-33 known answers for SPB-001: a space without boundaries warns only when the export writes any."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.rules.space_boundaries import run_space_boundaries


def _model(path: Path, bounded: int, unbounded: int) -> Path:
    f = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="P")
    wall = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="W")
    for i in range(bounded + unbounded):
        space = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSpace", name=str(i))
        if i < bounded:
            f.createIfcRelSpaceBoundary(
                ifcopenshell.guid.new(), None, None, None, space, wall, None, "PHYSICAL", "EXTERNAL"
            )
    f.write(str(path))
    return path


@pytest.mark.parametrize(
    ("bounded", "unbounded", "counts"),
    [
        (2, 0, {"pass": 2}),
        (1, 2, {"pass": 1, "warning": 2}),
        (0, 2, {"not_applicable": 2}),  # no boundaries exported at all
        (0, 0, {"not_applicable": 1}),  # no spaces
    ],
)
def test_space_boundaries(tmp_path: Path, bounded: int, unbounded: int, counts: dict) -> None:
    out = run_space_boundaries(_model(tmp_path / "s.ifc", bounded, unbounded), model_id=1)
    assert out.counts["SPB-001"] == counts
    assert [f.rule_id for f in out.findings] == ["SPB-001"] * counts.get("warning", 0)


def _face(f, origin, axis, ref, pts, *, holes=()):
    poly = lambda ps: f.createIfcPolyline([f.createIfcCartesianPoint(p) for p in (*ps, ps[0])])  # noqa: E731
    place = f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint(origin), f.createIfcDirection(axis), f.createIfcDirection(ref)
    )
    plane = f.createIfcCurveBoundedPlane(f.createIfcPlane(place), poly(pts), [poly(h) for h in holes])
    return f.createIfcConnectionSurfaceGeometry(plane, None)


def _box(path: Path, *, roof: bool = True, curved: bool = False) -> Path:
    """A 4 x 3 x 2.5 m room with outward faces; each face polygon is drawn counter-clockwise."""
    f = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="P")
    space = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSpace", name="Room")
    wall = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="W")
    rect = lambda a, b: [(0.0, 0.0), (a, 0.0), (a, b), (0.0, b)]  # noqa: E731
    door = [(1.0, 0.0), (1.0, 2.0), (1.9, 2.0), (1.9, 0.0)]  # hole drawn clockwise, as exporters do
    faces = [
        _face(f, (0.0, 3.0, 0.0), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0), rect(4, 3)),  # floor, local y = -Y
        _face(f, (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), rect(4, 2.5), holes=[door]),
        _face(f, (1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), rect(0.9, 2)),  # the door fills it
        _face(f, (4.0, 3.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), rect(4, 2.5)),
        _face(f, (0.0, 3.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), rect(3, 2.5)),
        _face(f, (4.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), rect(3, 2.5)),
    ]
    if roof:
        faces.append(_face(f, (0.0, 0.0, 2.5), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), rect(4, 3)))
    if curved:  # a boundary without polygon geometry cannot be summed
        faces.append(None)
    for geometry in faces:
        f.createIfcRelSpaceBoundary(
            ifcopenshell.guid.new(), None, None, None, space, wall, geometry, "PHYSICAL", "EXTERNAL"
        )
    f.write(str(path))
    return path


@pytest.mark.parametrize(
    ("kwargs", "counts"),
    [
        ({}, {"pass": 1}),  # closed: the door boundary fills the hole cut from the wall
        ({"roof": False}, {"warning": 1}),  # gap 12 m2 against 47 m2 of faces present
        ({"curved": True}, {"not_applicable": 1}),
    ],
)
def test_space_closure(tmp_path: Path, kwargs: dict, counts: dict) -> None:
    out = run_space_boundaries(_box(tmp_path / "b.ifc", **kwargs), model_id=1)
    assert out.counts["SPB-002"] == counts
    warned = [f for f in out.findings if f.rule_id == "SPB-002"]
    assert len(warned) == counts.get("warning", 0)
    if warned:
        assert warned[0].evidence["open_share"] == pytest.approx(12 / 47, abs=1e-3)
