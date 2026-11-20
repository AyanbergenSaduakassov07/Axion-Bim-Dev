from dataclasses import replace
from pathlib import Path

import pytest

from axiom.copilot.tools import TOOLS, Scope, ToolError, run_tool
from axiom.repo.db import get_engine, migrate
from axiom.services import edits, projects, revisions


@pytest.fixture
def edit_model(tmp_path: Path, ifc_path) -> tuple[Scope, int, dict]:
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files_dir = tmp_path / "files"
    project_id = projects.create_project(engine, "Demo")
    model_id = projects.create_model(engine, project_id, "Structure")
    revisions.ingest(engine, model_id, ifc_path("rev1"), files_dir=files_dir)
    head_id = revisions.ingest(engine, model_id, ifc_path("rev2"), files_dir=files_dir).revision_id
    w5 = next(e for e in revisions.load_snapshot(engine, head_id).elements if e.name == "W5")
    return (
        Scope(engine, project_id, files_dir=files_dir),
        head_id,
        {
            "model_id": model_id,
            "kind": "set_property",
            "step_id": w5.step_id,
            "global_id": w5.global_id,
            "pset": "Pset_WallCommon",
            "name": "FireRating",
            "value": "REI120",
            "expected": "REI90",
            "system": None,
            "identification": None,
            "expected_identification": None,
        },
    )


def test_only_preview_and_propose_are_exposed_as_edit_tools() -> None:
    names = {tool["name"] for tool in TOOLS}
    assert {"preview_edit", "propose_edit"} <= names
    assert not {"approve_edit", "apply_edit", "undo_edit", "approve", "apply", "undo", "reject_edit"} & names
    assert not any(verb in name for name in names for verb in ("approve", "apply", "undo"))


def test_preview_edit_uses_head_and_stores_no_action(edit_model: tuple[Scope, int, dict]) -> None:
    scope, head_id, args = edit_model
    assert run_tool(scope, "preview_edit", args) == {
        "model_id": args["model_id"],
        "base_revision_id": head_id,
        "preview": {
            "step_id": args["step_id"],
            "global_id": args["global_id"],
            "path": "property:Pset_WallCommon.FireRating",
            "before": "REI90",
            "after": "REI120",
        },
    }
    assert edits.list_actions(scope.engine, args["model_id"]) == []


def test_element_tools_return_step_ids_for_edit_targets(edit_model: tuple[Scope, int, dict]) -> None:
    scope, head_id, args = edit_model
    detail = run_tool(scope, "element_detail", {"revision_id": head_id, "global_id": args["global_id"]})
    page = run_tool(
        scope,
        "query_elements",
        {"revision_id": head_id, "ifc_class": None, "search": "W5", "limit": 1, "offset": 0},
    )
    assert page["items"] == [detail]
    assert detail["step_id"] == args["step_id"] and detail["global_id"] == args["global_id"]


def test_propose_edit_requires_human_approval_with_its_digest(edit_model: tuple[Scope, int, dict]) -> None:
    scope, head_id, args = edit_model
    result = run_tool(scope, "propose_edit", args)
    action = edits.get(scope.engine, result["action_id"])
    assert result == {
        "action_id": action.id,
        "state": "proposed",
        "base_revision_id": head_id,
        "preview": action.preview,
        "preview_digest": action.preview_digest,
        "note": "A person must approve this in Axiom before it is applied.",
    }
    assert action.state == "proposed" and action.proposed_by == "copilot"
    assert action.base_revision_id == head_id and action.preview["after"] == "REI120"
    with pytest.raises(edits.EditConflict) as error:
        edits.approve(scope.engine, action.id, preview_digest="0" * 64)
    assert error.value.code == "digest_mismatch"
    assert edits.get(scope.engine, action.id).state == "proposed"
    approved = edits.approve(scope.engine, action.id, preview_digest=result["preview_digest"])
    assert approved.state == "approved"


def test_preview_edit_accepts_classification_fields(edit_model: tuple[Scope, int, dict]) -> None:
    scope, _, args = edit_model
    args = args | {
        "kind": "set_classification",
        "pset": None,
        "name": None,
        "value": None,
        "expected": None,
        "system": "Demo Classifications",
        "identification": "WALL",
    }
    diff = run_tool(scope, "preview_edit", args)["preview"]
    assert diff["before"] is None and diff["after"] == "WALL"
    assert diff["path"] == "classification:Demo Classifications"


@pytest.mark.parametrize("tool", ["preview_edit", "propose_edit"])
def test_edit_tools_reject_out_of_project_or_invalid_edits(
    edit_model: tuple[Scope, int, dict], tool: str
) -> None:
    scope, _, args = edit_model
    other_id = projects.create_project(scope.engine, "Other")
    with pytest.raises(ToolError, match="not found"):
        run_tool(replace(scope, project_id=other_id), tool, args)
    with pytest.raises(ToolError, match="edits are not available in this session"):
        run_tool(Scope(scope.engine, scope.project_id), tool, args)
    with pytest.raises(ToolError, match="expected 'REI60', found 'REI90'"):
        run_tool(scope, tool, args | {"expected": "REI60"})
    with pytest.raises(ToolError, match="invalid edit operation"):
        run_tool(scope, tool, args | {"value": None})
    assert edits.list_actions(scope.engine, args["model_id"]) == []
