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
