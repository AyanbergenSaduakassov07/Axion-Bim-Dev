"""G-33 known answers: an opening needs a host; a door or window should fill an opening."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell
import ifcopenshell.api

from axiom.findings import CheckStatus
from axiom.rules.openings import run_openings


def _model(path: Path) -> Path:
    f = ifcopenshell.api.run("project.create_file", version="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")

    def make(ifc_class: str, name: str):
        return ifcopenshell.api.run("root.create_entity", f, ifc_class=ifc_class, name=name)

    wall, hosted, _orphan = (
        make("IfcWall", "W"),
        make("IfcOpeningElement", "O1"),
        make("IfcOpeningElement", "O2"),
    )
    window, _door = make("IfcWindow", "Win"), make("IfcDoor", "Loose door")
    ifcopenshell.api.run("feature.add_feature", f, feature=hosted, element=wall)
    ifcopenshell.api.run("feature.add_filling", f, opening=hosted, element=window)
    f.write(str(path))
    return path


def test_orphan_opening_fails_and_unhosted_door_warns(tmp_path: Path) -> None:
    out = run_openings(_model(tmp_path / "o.ifc"), model_id=1)
    assert out.counts["OPN-001"] == {"pass": 1, "fail": 1}
    assert out.counts["OPN-002"] == {"pass": 1, "warning": 1}
    by_rule = {(f.rule_id, f.status) for f in out.findings}
    assert by_rule == {("OPN-001", CheckStatus.FAIL), ("OPN-002", CheckStatus.WARNING)}
    assert {m.id for m in out.rules} == {"OPN-001", "OPN-002"}
