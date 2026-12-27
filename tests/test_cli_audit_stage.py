from pathlib import Path

import click
import ifcopenshell
import ifcopenshell.api
import pytest
from typer.testing import CliRunner

from axiom.cli import app
from axiom.repo.db import get_engine
from axiom.services.gate import audit_gate

runner = CliRunner()


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv("AXIOM_DATA_DIR", str(data))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    return data


@pytest.mark.parametrize(
    ("options", "error"),
    [([], "Missing option"), (["--stage", ""], "Invalid value"), (["--stage", "invalid"], "Invalid value")],
)
def test_audit_requires_an_explicit_stage(ifc_path, data_dir: Path, options: list[str], error: str) -> None:
    result = runner.invoke(app, ["audit", str(ifc_path("clean")), *options])

    assert result.exit_code == 2, result.output
    output = click.unstyle(result.output)  # rich colours the help box on CI runners
    assert "--stage" in output and error in output
    assert not data_dir.exists()


@pytest.mark.parametrize(
    ("choice", "stored", "blocks"),
    [
        ("concept", "concept", False),
        ("design", "design", False),
        ("construction", "working", True),
        ("handover", "as_built", True),
    ],
)
def test_audit_persists_the_stage_used_by_the_gate(
    ifc_path, data_dir: Path, choice: str, stored: str, blocks: bool
) -> None:
    result = runner.invoke(app, ["audit", str(ifc_path("clean")), "--stage", choice])

    assert result.exit_code == 0, result.output
    assert "stage_unset" not in result.output
    gate = audit_gate(get_engine(f"sqlite:///{data_dir / 'axiom.db'}"), 1)
    assert gate["stage"] == stored
    assert gate["schema_blocks"] is blocks


def test_audit_unknown_stage_clears_design_and_reports_strict_gate(
    ifc_path, data_dir: Path, tmp_path: Path
) -> None:
    model = ifcopenshell.open(str(ifc_path("clean")))
    wall = model.by_type("IfcWall")[0]
    quantities = ifcopenshell.api.run("pset.add_qto", model, product=wall, name="Qto_WallBaseQuantities")
    quantities.MethodOfMeasurement = "BaseQuantities"
    quantities.Quantities = [
        model.createIfcQuantityLength("Length", None, None, 1.0),
        model.createIfcQuantityLength("Length", None, None, 2.0),
    ]
    path = tmp_path / "where-rule.ifc"
    model.write(str(path))

    design = runner.invoke(app, ["audit", str(path), "--stage", "design"])
    assert design.exit_code == 0, design.output
    assert "schema_report_only=1" in design.output
    assert "blocking_findings=" not in design.output

    unknown = runner.invoke(app, ["audit", str(path), "--stage", "unknown"])
    assert unknown.exit_code == 0, unknown.output
    assert "revision 1 (already ingested)" in unknown.output
    assert "delivery decision: rejected (blocking_findings=1" in unknown.output
    assert "stage_unset" in unknown.output
    assert "schema_report_only=" not in unknown.output
    gate = audit_gate(get_engine(f"sqlite:///{data_dir / 'axiom.db'}"), 2)
    assert gate["stage"] is None
    assert gate["schema_blocks"] is True
