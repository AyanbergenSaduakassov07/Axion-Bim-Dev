"""ISO 19650 container ID check (P23 T26): known answers from the CDBB National Annex guidance."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from axiom.cli import app
from axiom.services.standards import NAMING_RULE_ID, run_naming
from axiom.standards import list_packs
from axiom.standards.naming import check_container_id, load_profile

PROFILE = load_profile(Path(__file__).resolve().parents[1] / "standards" / "iso19650" / "uk-na-guidance.yaml")


def _bad(name: str) -> dict[str, str]:
    return {r.field: r.status for r in check_container_id(name, PROFILE) if r.status != "pass"}


@pytest.mark.parametrize("name", ["NEWP-ABC-XX-ZZ-SP-S-0001", "123456-ORG-A1-ZZ-M3-A-0001.ifc"])
def test_guidance_examples_pass(name):
    assert _bad(name) == {}


def test_guidance_own_example_mo_is_not_in_its_type_table():
    # The guidance's worked example uses type "MO", absent from Table 1.4; types are open: a warning.
    assert _bad("123456-ORG-A1-ZZ-MO-A-0001") == {"type": "warning"}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("NEWP-ABC-XX-ZZ-SP-0001", {"fields": "fail"}),
        ("NEWP-ABC-XX-ZZ-SP-S-001", {"number": "fail"}),
        ("NEWP-ABC-XX-ZZ-SP-J-0001", {"role": "warning"}),
        ("NEWP_ABC_XX_ZZ_SP_S_0001", {"fields": "fail"}),
        ("NEWP-ABC-XXX-ZZ-SP-S-0001", {"volume_system": "fail"}),
        ("NEWP-ABC-XX-ZZ-SP-S-00A1", {"number": "fail"}),
    ],
)
def test_wrong_names_fail_on_the_right_field(name, expected):
    assert _bad(name) == expected


def test_cli_exits_1_on_a_fail():
    runner = CliRunner()
    assert runner.invoke(app, ["naming", "NEWP-ABC-XX-ZZ-SP-S-0001"]).exit_code == 0
    bad = runner.invoke(app, ["naming", "NEWP-ABC-XX-ZZ-SP-S-001"])
    assert bad.exit_code == 1
    assert "number" in bad.output


def test_audit_rule_reports_only_with_a_naming_pack():
    pack = next(p for p in list_packs() if p.naming)
    assert run_naming([], "anything", 1) is None
    ok = run_naming([pack], "NEWP-ABC-XX-ZZ-SP-S-0001", 1)
    assert ok.findings == () and ok.counts[NAMING_RULE_ID] == {"pass": 8}
    bad = run_naming([pack], "Revit STR model", 1)
    assert [f.issue_key for f in bad.findings] == ["name:fields"]
    assert bad.findings[0].status == "warning"
    assert "5.1.7" in bad.rules[0].source.reference
