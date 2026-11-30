from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from axiom.cli import _print_audit_summary, app
from axiom.findings import CheckStatus

runner = CliRunner()


def _audit(ifc, tmp_path, monkeypatch, *args):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    result = runner.invoke(app, ["audit", str(ifc), "--stage", "design", *args])
    assert result.exit_code == 0, result.output
    return result.output


def test_default_audit_is_a_summary(ifc_path, tmp_path, monkeypatch):
    out = _audit(ifc_path("missing_material"), tmp_path, monkeypatch)
    assert "findings: 2" in out and "MHI" in out and "delivery decision" in out
    assert "top rules by open findings" in out and "MAT-001" in out
    assert "C2" not in out and "--findings" in out


def test_summary_caps_the_rule_list_at_ten(capsys):
    findings = [SimpleNamespace(rule_id=f"R{i:02}", severity="high") for i in range(15) for _ in range(i + 1)]
    _print_audit_summary(SimpleNamespace(findings=findings, counts={f"R{i:02}": {} for i in range(15)}))
    out = capsys.readouterr().out
    assert "showing 10 of 15" in out and "R14" in out and "R04" not in out


def test_findings_flag_prints_full_table_with_separated_headers(ifc_path, tmp_path, monkeypatch):
    out = _audit(ifc_path("missing_material"), tmp_path, monkeypatch, "--findings")
    header = next(line for line in out.splitlines() if line.startswith("rule"))
    assert header.split() == ["rule", *(s.value for s in CheckStatus)]
    assert "C2" in out and "MAT-001" in out


def test_ids_version_mismatch_is_printed(ifc_path, tmp_path, monkeypatch):
    ids = tmp_path / "old.ids"
    text = Path("examples/ids/structural-basic.ids").read_text(encoding="utf-8")
    ids.write_text(text.replace("IFC2X3 IFC4 IFC4X3_ADD2", "IFC2X3"), encoding="utf-8")
    out = _audit(ifc_path("clean"), tmp_path, monkeypatch, "--ids", str(ids))
    assert "IDS targets IFC2X3; model is IFC4 — no requirement was checked" in out
