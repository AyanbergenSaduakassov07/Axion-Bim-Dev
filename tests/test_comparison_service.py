from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import pytest

from axiom.repo import comparisons as comparison_repo
from axiom.repo.db import get_engine, migrate
from axiom.services import audits, auth, comparisons, projects, revisions

IDS = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"


@pytest.fixture
def audited(tmp_path, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files = tmp_path / "files"
    model_id = projects.ensure_model(engine, "Demo", "Structure")

    def _audit(source: str | Path, ids: Path | None = IDS, model: int = model_id) -> int:
        path = ifc_path(source) if isinstance(source, str) else source
        rev = revisions.ingest(engine, model, path, files_dir=files).revision_id
        audits.run_audit(engine, rev, ids_path=ids, files_dir=files)
        return rev

    return engine, _audit


def _events(result) -> dict:
    return {(e.rule_id, e.element_name): e.event for e in result.events if e.event != "persistent"}


def test_three_revisions_detect_recurring_and_persist(audited):
    engine, audit = audited
    r1, r2, r3 = audit("rev1"), audit("rev2"), audit("rev3")
    result = comparisons.compare(engine, r2, r3)
    assert _events(result) == {
        ("MAT-001", "C2"): "recurring",
        ("IDS:STR-COL", "C2"): "recurring",
        ("IDS:STR-WALL", "W1"): "new",
    }
    assert comparisons.load_events(engine, result.comparison_id) == result.events
    s = result.summary
    assert s["changes"] == {"modified": 2} and s["events"]["recurring"] == 2
    assert s["mhi"]["delta"] == pytest.approx(s["mhi"]["head"] - s["mhi"]["base"]) and s["mhi"]["delta"] < 0
    assert not s["ids_mismatch"] and not s["ruleset_mismatch"] and r1 < r2
    assert s["changes_by_class"] == {"IfcColumn": {"modified": 1}, "IfcWall": {"modified": 1}}
    assert s["mhi"]["dimensions"]["material_completeness"] < 0
    assert {"element_name": "C2", "rule_id": "MAT-001", "event": "recurring", "paths": ["material"]} in [
        {k: i[k] for k in ("element_name", "rule_id", "event", "paths")} for i in s["impact"]
    ]


def test_compare_with_previous_uses_the_prior_revision(audited):
    engine, audit = audited
    first = audit("rev1")
    assert comparisons.compare_with_previous(engine, first) is None
    result = comparisons.compare_with_previous(engine, audit("rev2"))
    assert result.base_revision_id == first
    assert _events(result)[("MAT-001", "C3")] == "resolved"


def test_ids_mismatch_is_flagged(audited):
    engine, audit = audited
    result = comparisons.compare(engine, audit("rev1", ids=None), audit("rev2"))
    assert result.summary["ids_mismatch"]


def test_unaudited_or_cross_model_compare_is_rejected(audited, ifc_path, tmp_path):
    engine, audit = audited
    other = projects.ensure_model(engine, "Demo", "Other")
    with pytest.raises(ValueError, match="same model"):
        comparisons.compare(engine, audit("rev1"), audit("rev2", model=other))
    bare = revisions.ingest(engine, other, ifc_path("rev3"), files_dir=tmp_path / "files").revision_id
    with pytest.raises(ValueError, match="no audit"):
        comparisons.compare(engine, audit("rev1", model=other), bare)


def test_ids_used_on_one_side_gives_uncertain_events(audited):
    engine, audit = audited
    audit("rev1")
    result = comparisons.compare(engine, audit("rev2", ids=None), audit("rev3"))
    events = {(e.rule_id, e.element_name): (e.event, e.note) for e in result.events}
    assert events[("IDS:STR-WALL", "W1")] == ("uncertain", "rule_not_evaluated_in_base")
    assert events[("MAT-001", "C2")][0] == "recurring"


def test_confirmed_identity_is_applied_only_to_the_same_revision_pair(audited, ifc_path, tmp_path):
    engine, audit = audited
    base_id = audit("rev1")
    model = ifcopenshell.open(str(ifc_path("rev1")))
    element = next(e for e in model.by_type("IfcColumn") if e.Name == "C2")
    old_guid = element.GlobalId
    new_guid = ifcopenshell.guid.new()
    element.GlobalId = new_guid
    head_path = tmp_path / "reexport.ifc"
    model.write(str(head_path))
    head_id = audit(head_path)

    first = comparisons.compare(engine, base_id, head_id)
    assert first.summary["changes"] == {"added": 1, "removed": 1}
    assert first.summary["identity"] == {"suggested": 1, "confirmed": 0, "ambiguous": 0}
    assert {
        (e.event, e.global_id, e.note)
        for e in first.events
        if e.rule_id == "MAT-001" and e.element_name == "C2"
    } == {
        ("new", new_guid, None),
        ("withdrawn", old_guid, "element_removed"),
    }
    (match,) = comparisons.list_matches(engine, first.comparison_id)
    assert (match["base_global_id"], match["head_global_id"], match["status"]) == (
        old_guid, new_guid, "suggested"
    )  # fmt: skip

    comparisons.decide_match(engine, first.comparison_id, match["id"], "confirm", None)
    confirmed = comparisons.compare(engine, base_id, head_id)
    assert confirmed.summary["changes"] == {"modified": 1}
    assert confirmed.summary["identity"] == {"suggested": 0, "confirmed": 1, "ambiguous": 0}
    assert [(change.path, change.global_id) for change in confirmed.diff.changes] == [("identity", new_guid)]
    (material_event,) = (e for e in confirmed.events if e.rule_id == "MAT-001" and e.element_name == "C2")
    assert (material_event.event, material_event.global_id, material_event.note) == (
        "persistent",
        new_guid,
        None,
    )
    assert comparisons.load_events(engine, confirmed.comparison_id) == confirmed.events
    (copy,) = comparisons.list_matches(engine, confirmed.comparison_id)
    assert {**copy, "id": match["id"], "status": "suggested", "decided_at": None} == match
    assert copy["status"] == "confirmed" and copy["id"] != match["id"]

    element.Description = "A separate delivery"
    model.write(str(head_path))
    separate = comparisons.compare(engine, base_id, audit(head_path))
    assert separate.summary["identity"]["confirmed"] == 0
    assert separate.summary["changes"] == {"added": 1, "removed": 1}

    comparisons.decide_match(engine, confirmed.comparison_id, copy["id"], "clear", None)
    cleared = comparisons.compare(engine, base_id, head_id)
    assert cleared.summary["identity"] == first.summary["identity"]
    assert cleared.diff == first.diff
    assert cleared.events == first.events
    (pending,) = comparisons.list_matches(engine, cleared.comparison_id)
    comparisons.decide_match(engine, cleared.comparison_id, pending["id"], "reject", None)
    assert comparisons.compare(engine, base_id, head_id).diff == first.diff
    assert comparisons.list_matches(engine, cleared.comparison_id)[0]["status"] == "rejected"


def test_rejected_identity_survives_recompare_until_cleared(audited, ifc_path, tmp_path):
    engine, audit = audited
    user_id = auth.create_user(engine, "Reviewer")
    base_id = audit("rev1")
    model = ifcopenshell.open(str(ifc_path("rev1")))
    element = next(e for e in model.by_type("IfcColumn") if e.Name == "C2")
    old_guid = element.GlobalId
    new_guid = ifcopenshell.guid.new()
    element.GlobalId = new_guid
    head_path = tmp_path / "reexport.ifc"
    model.write(str(head_path))
    head_id = audit(head_path)

    first = comparisons.compare(engine, base_id, head_id)
    (match,) = comparisons.list_matches(engine, first.comparison_id)
    rejection = comparisons.decide_match(engine, first.comparison_id, match["id"], "reject", user_id)

    repeated = comparisons.compare(engine, base_id, head_id)
    (copied,) = comparisons.list_matches(engine, repeated.comparison_id)
    assert (copied["base_global_id"], copied["head_global_id"]) == (old_guid, new_guid)
    assert copied["id"] != rejection["id"]
    assert {**copied, "id": rejection["id"]} == rejection
    assert repeated.summary["identity"] == {"suggested": 0, "confirmed": 0, "ambiguous": 0}
    with engine.connect() as conn:
        (row,) = comparison_repo.list_matches(conn, repeated.comparison_id)
        assert row.decided_by == user_id

    comparisons.decide_match(engine, repeated.comparison_id, copied["id"], "clear", user_id)
    cleared = comparisons.compare(engine, base_id, head_id)
    (suggested,) = comparisons.list_matches(engine, cleared.comparison_id)
    assert {**suggested, "id": match["id"]} == match
