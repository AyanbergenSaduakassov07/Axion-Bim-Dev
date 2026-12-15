import json

from typer.testing import CliRunner

from axiom.cli import app
from axiom.rules.passport import REVIEW_PREFIXES

runner = CliRunner()


def test_inspect_json_reports_metadata_and_profile(ifc_path):
    result = runner.invoke(app, ["inspect", str(ifc_path("missing_material")), "--json"])
    assert result.exit_code == 0, result.output
    out = json.loads(result.output)
    assert out["meta"]["schema_name"] == "IFC4"
    assert out["profile"]["by_class"]["IfcColumn"]["missing"]["material"] == 2


def test_inspect_text_mentions_counts(ifc_path):
    result = runner.invoke(app, ["inspect", str(ifc_path("clean"))])
    assert result.exit_code == 0, result.output
    assert "IfcColumn" in result.output and "16 elements" in result.output


def test_inspect_missing_file_fails_cleanly(tmp_path):
    result = runner.invoke(app, ["inspect", str(tmp_path / "nope.ifc")])
    assert result.exit_code != 0


def test_inspect_corrupt_ifc_fails_cleanly(tmp_path):
    bad = tmp_path / "corrupt.ifc"
    bad.write_bytes(
        b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
        b"#1=IFCCARTESIANPOINT((0.15,0.07,0.0" + b"\x00" * 64
    )
    result = runner.invoke(app, ["inspect", str(bad)])
    assert result.exit_code == 2
    assert "not a readable IFC file" in result.output
    assert "Traceback" not in result.output


def test_audit_writes_json_report_with_reproducibility(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    out = tmp_path / "report.json"
    result = runner.invoke(
        app,
        ["audit", str(ifc_path("missing_material")), "--stage", "design", "--json", str(out), "--findings"],
    )
    assert result.exit_code == 0, result.output
    assert "MAT-001" in result.output and "C2" in result.output
    report = json.loads(out.read_text())
    assert report["reproducibility"]["ruleset_version"]
    assert sorted(
        f["element_name"] for f in report["findings"] if not f["rule_id"].startswith(REVIEW_PREFIXES)
    ) == ["C2", "C3"]
    assert any(f["rule_id"] == "AX-TEP-STOREYS" and f["status"] == "warning" for f in report["findings"])
    assert report["counts"]["MAT-001"] == {"pass": 8, "fail": 2}
    assert (tmp_path / "data" / "axiom.db").exists()


def test_audit_with_ids_shows_expected_vs_actual(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    ids = "examples/ids/structural-basic.ids"
    result = runner.invoke(
        app, ["audit", str(ifc_path("missing_props")), "--stage", "design", "--ids", ids, "--findings"]
    )
    assert result.exit_code == 0, result.output
    assert "IDS:STR-WALL" in result.output and "W3" in result.output
    assert "expected: FireRating data shall be provided in the dataset Pset_WallCommon" in result.output
    assert "actual: The property set does not contain the required property" in result.output


def test_audit_with_invalid_ids_fails_cleanly(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    bad = tmp_path / "bad.ids"
    bad.write_text("<ids/>")
    result = runner.invoke(app, ["audit", str(ifc_path("clean")), "--stage", "design", "--ids", str(bad)])
    assert result.exit_code == 2
    assert "invalid IDS" in result.output


def test_audit_prints_mhi_table_and_gate(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    out = tmp_path / "r.json"
    result = runner.invoke(
        app, ["audit", str(ifc_path("duplicate_guid")), "--stage", "design", "--json", str(out)]
    )
    assert result.exit_code == 0, result.output
    assert "MHI" in result.output and "model_consistency" in result.output
    assert "BLOCKED" in result.output
    assert json.loads(out.read_text())["mhi"]["blocked"] is True


def test_compare_three_revisions_reports_events_and_mhi_delta(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    files = [str(ifc_path(r)) for r in ("rev1", "rev2", "rev3")]
    out = tmp_path / "cmp.json"
    ids = "examples/ids/structural-basic.ids"
    result = runner.invoke(app, ["compare", *files, "--ids", ids, "--json", str(out)])
    assert result.exit_code == 0, result.output
    assert "revision 2 -> 3" in result.output and "recurring" in result.output and "MHI" in result.output
    report = json.loads(out.read_text())
    assert [c["summary"]["changes"] for c in report] == [
        {"added": 1, "removed": 1, "modified": 4},
        {"modified": 2},
    ]
    events = {(e["rule_id"], e["element_name"]): e["event"] for e in report[1]["events"]}
    assert events[("IDS:STR-WALL", "W1")] == "new" and events[("MAT-001", "C2")] == "recurring"
    assert any(c["path"] == "pset:Pset_WallCommon.FireRating" for c in report[0]["changes"])


def test_compare_needs_two_files(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    result = runner.invoke(app, ["compare", str(ifc_path("rev1"))])
    assert result.exit_code == 2


def test_audit_auto_compares_with_previous_revision(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    runner.invoke(app, ["audit", str(ifc_path("rev1")), "--stage", "design", "--model", "S"])
    result = runner.invoke(app, ["audit", str(ifc_path("rev2")), "--stage", "design", "--model", "S"])
    assert result.exit_code == 0, result.output
    assert "vs revision 1" in result.output and "resolved 2" in result.output


def test_quantities_by_class_with_geometry_and_delta(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    out = tmp_path / "q.json"
    args = [
        "quantities",
        str(ifc_path("rev2")),
        "--against",
        str(ifc_path("rev1")),
        "--geometry",
        "--json",
        str(out),
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "IfcBeam" in result.output and "geometry" in result.output and "+6" in result.output
    height = next(line for line in result.output.splitlines() if "Qto_WallBaseQuantities.Height" in line)
    assert height.split()[3:] == ["3.0000", "m", "5", "0"]
    report = json.loads(out.read_text())
    beams = {(r["quantity"], r["method"]): r["total"] for r in report["rows"] if r["group"] == "IfcBeam"}
    assert beams[("Length", "qto")] == 30.0 and round(beams[("Volume", "geometry")], 6) == 4.5
    delta = {(d["group"], d["quantity"]): (d["old"], d["new"]) for d in report["delta"]}
    assert delta[("IfcWall", "Length")] == (33.0, 30.0)


def test_quantities_rejects_unknown_grouping(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    result = runner.invoke(app, ["quantities", str(ifc_path("clean")), "--by", "colour"])
    assert result.exit_code == 2 and "unknown grouping" in result.output


def test_report_renders_stored_audit_with_comparison(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    for name in ("rev1", "rev2"):
        assert (
            runner.invoke(app, ["audit", str(ifc_path(name)), "--stage", "design", "--model", "m"]).exit_code
            == 0
        )
    out = tmp_path / "r.html"
    result = runner.invoke(app, ["report", "2", "--format", "html", "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "Changes since revision 1" in out.read_text()
    as_json = runner.invoke(app, ["report", "2"])
    assert json.loads(as_json.output)["comparison"]["head"]["seq"] == 2
    missing = runner.invoke(app, ["report", "99"])
    assert missing.exit_code == 2 and "not found" in missing.output
    bcf = tmp_path / "issues.bcf"
    assert runner.invoke(app, ["report", "1", "--format", "bcf", "--out", str(bcf)]).exit_code == 0
    assert bcf.read_bytes().startswith(b"PK")  # zip archive
    no_out = runner.invoke(app, ["report", "1", "--format", "bcf"])
    assert no_out.exit_code == 2 and "--out" in no_out.output


def test_audit_gate_flag_exits_nonzero_unless_the_delivery_would_be_accepted(ifc_path, tmp_path, monkeypatch):
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    plain = runner.invoke(app, ["audit", str(ifc_path("clean")), "--stage", "design"])
    assert plain.exit_code == 0 and "delivery decision: undecided (ids_not_evaluated)" in plain.output
    gated = runner.invoke(app, ["audit", str(ifc_path("clean")), "--stage", "design", "--gate"])
    assert gated.exit_code == 1 and "delivery decision: undecided" in gated.output
