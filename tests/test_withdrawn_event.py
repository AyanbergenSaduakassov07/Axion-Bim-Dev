import json
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

import ifcopenshell
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from axiom.api import create_app
from axiom.cli import app
from axiom.config import Settings
from axiom.copilot.tools import TOOLS, Scope, run_tool
from axiom.extract import extract
from axiom.findings import identity_key
from axiom.i18n import token
from axiom.repo.scope import project_of
from axiom.revision import classify, diff
from axiom.revision.regression import HistoryFinding
from tests.fixtures.factory import SPECS, build, stable_guid


class ComparisonRun(NamedTuple):
    settings: Settings
    output: str
    report: dict


@pytest.fixture(scope="module")
def revision_files(
    ifc_path: Callable[[str], Path], tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Path]:
    head = tmp_path_factory.mktemp("withdrawn-ifc") / "head.ifc"
    build(replace(SPECS["rev1"], removed=frozenset({"C2"}))).write(str(head))
    return ifc_path("rev1"), head


@pytest.fixture(scope="module")
def comparison_run(
    revision_files: tuple[Path, Path], tmp_path_factory: pytest.TempPathFactory
) -> ComparisonRun:
    data = tmp_path_factory.mktemp("withdrawn-comparison")
    db_url = f"sqlite:///{data / 'axiom.db'}"
    report = data / "comparison.json"
    result = CliRunner().invoke(
        app,
        ["compare", *map(str, revision_files), "--json", str(report)],
        env={"AXIOM_DATA_DIR": str(data), "AXIOM_DB_URL": db_url},
    )
    assert result.exit_code == 0, result.output
    return ComparisonRun(
        Settings(data_dir=data, db_url=db_url), result.output, json.loads(report.read_text())[0]
    )


def _material_finding(guid: str) -> HistoryFinding:
    return HistoryFinding(
        model_id=1,
        identity_key=identity_key(1, "MAT-001", guid, "material"),
        rule_id="MAT-001",
        rule_version="1",
        status="fail",
        severity="high",
        category="material",
        dimension="material_completeness",
        issue_key="material",
        global_id=guid,
        step_id=None,
        ifc_class="IfcColumn",
        element_name="C2",
        expected="material",
        actual=None,
        message="Column has no material",
        evidence={},
    )


@pytest.mark.parametrize("head_rules", [frozenset(), frozenset({"MAT-001"})])
def test_proven_element_removal_withdraws_finding_even_if_rule_was_skipped(
    revision_files: tuple[Path, Path], head_rules: frozenset[str]
) -> None:
    changes = diff(*map(extract, revision_files))
    previous = _material_finding(stable_guid("C2"))
    (event,) = classify([], [[previous]], changes, evaluated=({"MAT-001"}, set(head_rules)))
    assert (event.event, event.global_id, event.note) == ("withdrawn", previous.global_id, "element_removed")


def test_confirmed_reexport_preserves_persistent_and_resolved_paths(
    revision_files: tuple[Path, Path], tmp_path: Path
) -> None:
    base, _ = revision_files
    model = ifcopenshell.open(str(base))
    old_id, new_id = stable_guid("C2"), stable_guid("reexport C2")
    model.by_guid(old_id).GlobalId = new_id
    head = tmp_path / "reexport.ifc"
    model.write(str(head))
    changes = diff(extract(base), extract(head), {old_id: new_id})
    assert changes.applied_aliases == {old_id: new_id}

    history = [[_material_finding(old_id)]]
    (persistent,) = classify([_material_finding(new_id)], history, changes, aliases=changes.applied_aliases)
    (resolved,) = classify([], history, changes, aliases=changes.applied_aliases)
    assert (persistent.event, persistent.global_id) == ("persistent", new_id)
    assert (resolved.event, resolved.global_id, resolved.note) == ("resolved", new_id, None)


def test_cli_prints_withdrawn_separately(comparison_run: ComparisonRun) -> None:
    assert "resolved 0, withdrawn 1" in comparison_run.output
    event_row = next(line.split() for line in comparison_run.output.splitlines() if "MAT-001" in line)
    assert event_row == ["withdrawn", "MAT-001", "C2", "element", "removed"]


def test_api_exposes_withdrawn_event_and_count(comparison_run: ComparisonRun) -> None:
    api = create_app(comparison_run.settings, run_jobs=False)
    path = f"/api/v1/comparisons/{comparison_run.report['comparison_id']}"
    with TestClient(api) as client:
        comparison = client.get(path)
        events = client.get(f"{path}/events")
    assert comparison.status_code == events.status_code == 200
    rows = events.json()
    assert comparison.json()["summary_json"]["events"] == dict(Counter(e["event"] for e in rows))
    assert {
        (e["rule_id"], e["element_name"], e["event"], e["note"]) for e in rows if e["rule_id"] == "MAT-001"
    } == {
        ("MAT-001", "C2", "withdrawn", "element_removed"),
        ("MAT-001", "C3", "persistent", None),
    }


def test_api_schema_advertises_withdrawn() -> None:
    api = create_app(Settings(data_dir=Path("unused"), db_url="sqlite://"), run_jobs=False)
    field = api.openapi()["components"]["schemas"]["FindingEventOut"]["properties"]["event"]
    assert "withdrawn" in field.get("enum", [])


def test_copilot_can_filter_withdrawn_separately(comparison_run: ComparisonRun) -> None:
    api = create_app(comparison_run.settings, run_jobs=False)
    report = comparison_run.report
    project_id = project_of(api.state.engine, "comparison", report["comparison_id"])
    scope = Scope(api.state.engine, project_id)
    args = {
        "base_revision_id": report["base_revision_id"],
        "head_revision_id": report["head_revision_id"],
        "limit": 10,
        "offset": 0,
    }
    tool = next(t for t in TOOLS if t["name"] == "finding_events")
    assert "withdrawn" in tool["input_schema"]["properties"]["event"]["enum"]
    counts = run_tool(scope, "compare_summary", args)["events"]
    assert counts["withdrawn"] == 1 and counts.get("resolved", 0) == 0
    withdrawn = run_tool(scope, "finding_events", args | {"event": "withdrawn", "rule_id": "MAT-001"})
    resolved = run_tool(scope, "finding_events", args | {"event": "resolved", "rule_id": "MAT-001"})
    assert [(e["event"], e["element_name"]) for e in withdrawn["items"]] == [("withdrawn", "C2")]
    assert resolved["items"] == []


@pytest.mark.parametrize("lang, label", [("en", "withdrawn"), ("ru", "снято"), ("kk", "қайтарып алынды")])
def test_withdrawn_display_label(lang: str, label: str) -> None:
    assert token(lang, "withdrawn") == label
