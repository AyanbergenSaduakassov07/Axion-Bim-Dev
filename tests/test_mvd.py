"""G-17 known answers for MVD-001: the header declares a final buildingSMART view for the file's schema."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell
import pytest

from axiom.rules.mvd import run_mvd


def _model(path: Path, schema: str, description: tuple[str, ...]) -> Path:
    f = ifcopenshell.file(schema=schema)
    f.header.file_description.description = description
    f.write(str(path))
    return path


@pytest.mark.parametrize(
    ("schema", "description", "status", "issue"),
    [
        ("IFC4", ("ViewDefinition [ReferenceView_V1.2]",), "pass", None),
        ("IFC4", ("ViewDefinition[referenceview_v1.2]", "Option [Filter: x]"), "pass", None),
        ("IFC2X3", ("ViewDefinition [CoordinationView_V2.0, QuantityTakeOffAddOnView]",), "pass", None),
        ("IFC4X3_ADD2", ("ViewDefinition [ReferenceView]",), "pass", None),
        ("IFC4", ("ViewDefinition [DesignTransferView_V1.0]",), "warning", "mvd:not_final"),
        ("IFC2X3", ("ViewDefinition [CoordinationView]",), "warning", "mvd:not_final"),
        ("IFC4", ("ViewDefinition [CoordinationView_V2.0]",), "warning", "mvd:unregistered"),  # wrong schema
        ("IFC4", ("ViewDefinition [ReferenceView_V1.2, Bogus]",), "warning", "mvd:unregistered"),
        ("IFC4", ("Comment [exported]",), "warning", "mvd:undeclared"),
        ("IFC4", ("",), "warning", "mvd:undeclared"),
    ],
)
def test_declared_mvd(
    tmp_path: Path, schema: str, description: tuple, status: str, issue: str | None
) -> None:
    out = run_mvd(_model(tmp_path / "m.ifc", schema, description), model_id=1)
    assert out.counts["MVD-001"] == {status: 1}
    assert [f.issue_key for f in out.findings] == ([issue] if issue else [])


def _rv12(path: Path, *entities: tuple[str, dict]) -> Path:
    f = ifcopenshell.file(schema="IFC4")
    f.header.file_description.description = ("ViewDefinition [ReferenceView_V1.2]",)
    for name, attrs in entities:
        f.create_entity(name, **attrs)
    f.write(str(path))
    return path


def test_rv12_scope_warns_once_with_counts_for_out_of_scope_types(tmp_path: Path) -> None:
    rect = ("IfcRectangleProfileDef", {"ProfileType": "AREA", "XDim": 1.0, "YDim": 1.0})
    path = _rv12(tmp_path / "m.ifc", ("IfcWall", {"GlobalId": "0" * 22}), rect, rect)
    out = run_mvd(path, model_id=1)
    assert out.counts["MVD-002"] == {"warning": 1}
    [finding] = [f for f in out.findings if f.rule_id == "MVD-002"]
    assert finding.actual == "IfcRectangleProfileDef x2"


def test_rv12_scope_passes_in_scope_types_and_skips_other_views(tmp_path: Path) -> None:
    wall = ("IfcWall", {"GlobalId": "0" * 22})
    assert run_mvd(_rv12(tmp_path / "a.ifc", wall), model_id=1).counts["MVD-002"] == {"pass": 1}
    dtv = _model(tmp_path / "b.ifc", "IFC4", ("ViewDefinition [DesignTransferView_V1.0]",))
    assert run_mvd(dtv, model_id=1).counts["MVD-002"] == {"not_applicable": 1}
