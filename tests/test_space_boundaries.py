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
