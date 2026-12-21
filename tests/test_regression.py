from pathlib import Path

import pytest

from axiom.extract import extract
from axiom.findings import Finding, identity_key
from axiom.ids import run_ids
from axiom.revision import classify, diff, impact
from axiom.revision.regression import HistoryFinding
from axiom.rules.engine import run_rules
from tests.conftest import load_expected

GOLDEN = load_expected("revisions")
STRUCTURAL = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"
REVS = ("rev1", "rev2", "rev3")


def _events(evs) -> dict:
    out: dict[str, dict[str, str]] = {}
    for e in evs:
        if e.event != "persistent":
            out.setdefault(e.rule_id, {})[e.element_name] = e.event
    return out


@pytest.fixture(scope="module")
def revs(ifc_path):
    snaps = {r: extract(ifc_path(r)) for r in REVS}
    rules = {r: run_rules(snaps[r], model_id=1).findings for r in REVS}
    ids_ = {r: run_ids(ifc_path(r), STRUCTURAL, model_id=1).findings for r in REVS}
    return snaps, rules, ids_


@pytest.mark.parametrize("i", [1, 2])
@pytest.mark.parametrize(("source", "key"), [(1, "events"), (2, "ids_events")])
def test_events_match_golden(revs, i, source, key):
    snaps, findings = revs[0], revs[source]
    history = [findings[r] for r in REVS[:i]]
    d = diff(snaps[REVS[i - 1]], snaps[REVS[i]])
    got = _events(classify(findings[REVS[i]], history, d))
    assert got == GOLDEN[f"{REVS[i - 1]}_{REVS[i]}"][key]


def _f(key: str, gid: str = "g1", actual: str = "x") -> Finding:
    return Finding(
        identity_key=key, rule_id="R", rule_version="1", status="fail", severity="high", category="material",
        dimension="material", issue_key="i", global_id=gid, step_id=1, ifc_class="IfcWall", element_name="W",
        expected=None, actual=actual, message="m", evidence={},
    )  # fmt: skip


def test_changed_when_actual_differs():
    (e,) = classify([_f("k", actual="new")], [[_f("k", actual="old")]])
    assert e.event == "changed"


@pytest.mark.parametrize(("gap", "expected"), [(False, "persistent"), (True, "recurring")])
def test_classify_rekeys_all_history_for_applied_aliases(revs, gap, expected):
    snaps, rules = revs[:2]
    base = snaps["rev1"]
    old = next(f for f in rules["rev1"] if (f.rule_id, f.element_name) == ("MAT-001", "C2"))
    prior = HistoryFinding(model_id=1, **old.model_dump())
    base_id = next(e.global_id for e in base.elements if e.name == "C2")
    head_id = "reexported"
    elements = tuple(
        e.model_copy(update={"global_id": head_id}) if e.global_id == base_id else e for e in base.elements
    )
    head = base.model_copy(update={"elements": elements})
    head_key = identity_key(prior.model_id, prior.rule_id, head_id, prior.issue_key)
    current = old.model_copy(update={"global_id": head_id, "identity_key": head_key})
    history = [[prior], []] if gap else [[prior]]
    d = diff(base, head, {base_id: head_id})

    (event,) = classify([current], history, d, aliases=d.applied_aliases)

    assert (event.event, event.global_id, event.identity_key, event.note) == (
        expected,
        head_id,
        head_key,
        None,
    )
    assert (prior.global_id, prior.identity_key) == (old.global_id, old.identity_key)


def test_rejected_alias_and_none_leave_events_unchanged(revs):
    snaps, rules = revs[:2]
    base, head = snaps["rev1"], snaps["rev2"]
    history = [rules["rev1"]]
    current = rules["rev2"]
    base_id = next(e.global_id for e in base.elements if e.name == "C2")
    baseline = diff(base, head)
    rejected = diff(base, head, {base_id: "missing-head-id"})

    assert rejected.applied_aliases == {}
    expected = classify(current, history, baseline)
    assert classify(current, history, baseline, aliases=None) == expected
    assert classify(current, history, rejected, aliases=rejected.applied_aliases) == expected


def test_first_audit_is_all_new_and_empty_history_ok():
    assert [e.event for e in classify([_f("k")], [])] == ["new"]


def test_uncertain_identity_overrides_everything(ifc_path):
    a = extract(ifc_path("clean"))
    d = diff(a, a)
    unstable = type(d)(d.changes, True, ("IfcWall",), frozenset())
    evs = classify([_f("k1")], [[_f("k2")]], unstable)
    assert sorted(e.event for e in evs) == ["uncertain", "uncertain"]


def test_removal_is_withdrawn_not_resolved(ifc_path):
    a = extract(ifc_path("rev1"))
    gid = next(e.global_id for e in a.elements if e.name == "W6")
    (e,) = classify([], [[_f("k", gid=gid)]], diff(a, extract(ifc_path("rev2"))))
    assert e.event == "withdrawn" and e.note == "element_removed"


def test_rule_checked_on_one_side_only_is_uncertain_not_resolved_or_new():
    gone = classify([], [[_f("k")]], evaluated=({"R"}, set()))
    assert [(e.event, e.note) for e in gone] == [("uncertain", "rule_not_evaluated_in_head")]
    fresh = classify([_f("k")], [[]], evaluated=(set(), {"R"}))
    assert [(e.event, e.note) for e in fresh] == [("uncertain", "rule_not_evaluated_in_base")]


def test_impact_links_events_to_the_changes_on_their_element(revs):
    snaps, rules = revs[0], revs[1]
    d = diff(snaps["rev1"], snaps["rev2"])
    links = impact(d, classify(rules["rev2"], [rules["rev1"]], d))
    by_name = {(i.element_name, i.rule_id): (i.event, i.paths) for i in links}
    assert by_name == {
        ("C2", "MAT-001"): ("resolved", ("material",)),
        ("C3", "MAT-001"): ("resolved", ("material",)),
    }


def test_rule_whose_version_changed_gives_uncertain_not_resolved_or_new():
    # CLS-001 v1 -> v2 stopped flagging parts: that is the rule changing, not the model being fixed
    gone = classify([], [[_f("k")]], version_changed={"R"})
    assert [(e.event, e.note) for e in gone] == [("uncertain", "rule_version_changed")]
    fresh = classify([_f("k")], [[]], version_changed={"R"})
    assert [(e.event, e.note) for e in fresh] == [("uncertain", "rule_version_changed")]
    (same,) = classify([_f("k")], [[_f("k")]], version_changed={"R"})
    assert same.event == "persistent"  # identical output under both versions is still a fact


def test_removed_element_is_withdrawn_even_when_the_rule_version_changed(ifc_path):
    a = extract(ifc_path("rev1"))
    gid = next(e.global_id for e in a.elements if e.name == "W6")
    d = diff(a, extract(ifc_path("rev2")))
    (e,) = classify([], [[_f("k", gid=gid)]], d, version_changed={"R"})
    assert (e.event, e.note) == ("withdrawn", "element_removed")


def test_step_ids_in_evidence_do_not_make_a_finding_changed():
    old = _f("k").model_copy(
        update={"evidence": {"layer": "express", "step_ids": [1], "examples": ["#1=IfcWall(...)"]}}
    )
    new = _f("k").model_copy(
        update={"evidence": {"layer": "express", "step_ids": [9], "examples": ["#9=IfcWall(...)"]}}
    )
    moved = _f("k").model_copy(update={"evidence": {"layer": "schema", "step_ids": [9]}})

    assert [e.event for e in classify([new], [[old]])] == ["persistent"]
    assert [e.event for e in classify([moved], [[old]])] == ["changed"]


def _folded(*ids: str) -> Finding:
    return _f("fold", gid=None).model_copy(
        update={"status": "insufficient_data", "evidence": {"count": len(ids), "element_ids": list(ids)}}
    )


def test_folded_unresolved_row_blocks_only_its_elements():
    # fail on g1 fixed while rule R is unresolved only on g2/g3: g1 was evaluated, so it is resolved
    (e,) = classify([_folded("g2", "g3")], [[_f("k", gid="g1")]])
    assert e.event == "resolved"
    # a new fail on g2 (listed in the fold in base) stays uncertain, one on g1 is new
    events = classify([_f("n1", gid="g1"), _f("n2", gid="g2")], [[_folded("g2", "g3")]])
    assert {e.identity_key: e.event for e in events if e.identity_key.startswith("n")} == {
        "n1": "new",
        "n2": "uncertain",
    }
