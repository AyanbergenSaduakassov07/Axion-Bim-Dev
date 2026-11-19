"""P17 §3 gate: stale proposals reject, source bytes intact, unrelated elements survive, undo evidence."""

from __future__ import annotations

from pathlib import Path

import pytest

from axiom.edit.operations import SetProperty
from axiom.edit.writer import PreconditionError
from axiom.repo.db import get_engine, migrate
from axiom.services import edits, projects, revisions
from axiom.services.edits import EditConflict

PSET, PROP = "Pset_WallCommon", "FireRating"


@pytest.fixture
def model(tmp_path, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files = tmp_path / "files"
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    base = revisions.ingest(engine, model_id, ifc_path("rev2"), files_dir=files).revision_id
    return engine, files, model_id, base


def _w5(engine, revision_id):
    return next(e for e in revisions.load_snapshot(engine, revision_id).elements if e.name == "W5")


def _fire(element) -> object:
    return next((p.value for p in element.properties if (p.pset, p.name) == (PSET, PROP)), None)


def _op(engine, revision_id, value="REI120", expected="REI90") -> SetProperty:
    w5 = _w5(engine, revision_id)
    return SetProperty(
        kind="set_property", step_id=w5.step_id, global_id=w5.global_id,
        pset=PSET, name=PROP, value=value, expected=expected,
    )  # fmt: skip


def _hashes(files: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in files.glob("*.ifc")}


def _others(engine, revision_id) -> dict:
    return {
        (e.global_id, e.name): e.model_dump(exclude={"step_id"})
        for e in revisions.load_snapshot(engine, revision_id).elements
        if e.name != "W5"
    }


def _applied(engine, files, model_id, base):
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)
    return edits.apply(engine, files, action.id)


def test_apply_writes_new_revision_and_keeps_source(model):
    engine, files, model_id, base = model
    before = _hashes(files)
    done = _applied(engine, files, model_id, base)
    assert done.state == "applied", done.error_detail
    assert done.result_revision_id != base and revisions.revision_seq(engine, done.result_revision_id) == 2
    assert done.audit_run_id and done.comparison_id and done.approved_at and done.applied_at
    assert _fire(_w5(engine, done.result_revision_id)) == "REI120"
    assert _others(engine, done.result_revision_id) == _others(engine, base)
    assert {k: v for k, v in _hashes(files).items() if k in before} == before


def test_undo_restores_values_as_new_revision(model):
    engine, files, model_id, base = model
    done = _applied(engine, files, model_id, base)
    before = _hashes(files)
    inverse = edits.undo(engine, done.id, proposed_by="user")
    assert inverse.undo_of == done.id and inverse.preview["after"] == "REI90"
    edits.approve(engine, inverse.id, preview_digest=inverse.preview_digest)
    undone = edits.apply(engine, files, inverse.id)
    assert undone.state == "applied", undone.error_detail
    assert revisions.revision_seq(engine, undone.result_revision_id) == 3
    assert _fire(_w5(engine, undone.result_revision_id)) == "REI90"
    assert _others(engine, undone.result_revision_id) == _others(engine, base)
    assert edits.get(engine, done.id) == done  # history row untouched
    assert {k: v for k, v in _hashes(files).items() if k in before} == before


def test_newer_revision_makes_proposal_stale(model, ifc_path):
    engine, files, model_id, base = model
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="copilot")
    revisions.ingest(engine, model_id, ifc_path("rev3"), files_dir=files)
    with pytest.raises(EditConflict) as e:
        edits.approve(engine, action.id, preview_digest=action.preview_digest)
    assert e.value.code == "stale" and edits.get(engine, action.id).state == "stale"


def test_approved_proposal_goes_stale_before_apply(model, ifc_path):
    engine, files, model_id, base = model
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    edits.approve(engine, action.id, preview_digest=action.preview_digest)
    revisions.ingest(engine, model_id, ifc_path("rev3"), files_dir=files)
    with pytest.raises(EditConflict, match="newer revision"):
        edits.apply(engine, files, action.id)


def test_undo_rejected_once_head_moved(model, ifc_path):
    engine, files, model_id, base = model
    done = _applied(engine, files, model_id, base)
    revisions.ingest(engine, model_id, ifc_path("rev3"), files_dir=files)
    with pytest.raises(EditConflict) as e:
        edits.undo(engine, done.id, proposed_by="user")
    assert e.value.code == "stale"


def test_approval_binds_digest_and_apply_needs_approval(model):
    engine, files, model_id, base = model
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="copilot")
    with pytest.raises(EditConflict) as e:
        edits.approve(engine, action.id, preview_digest="0" * 64)
    assert e.value.code == "digest_mismatch"
    with pytest.raises(EditConflict, match="not approved"):
        edits.apply(engine, files, action.id)
    assert edits.get(engine, action.id).state == "proposed"


def test_stale_value_is_rejected_without_a_row(model):
    engine, files, model_id, base = model
    with pytest.raises(PreconditionError):
        edits.propose(engine, files, model_id, _op(engine, base, expected="REI60"), proposed_by="user")
    assert edits.list_actions(engine, model_id) == []


def test_reject_is_terminal(model):
    engine, files, model_id, base = model
    action = edits.propose(engine, files, model_id, _op(engine, base), proposed_by="user")
    assert edits.reject(engine, action.id).state == "rejected"
    with pytest.raises(EditConflict):
        edits.approve(engine, action.id, preview_digest=action.preview_digest)


def test_unknown_action_is_key_error(model):
    engine, *_ = model
    with pytest.raises(KeyError):
        edits.get(engine, 999)


def _approved(engine, files, model_id, base, value):
    action = edits.propose(engine, files, model_id, _op(engine, base, value=value), proposed_by="user")
    return edits.approve(engine, action.id, preview_digest=action.preview_digest)


def _interleave(monkeypatch, target_id, during):
    """Run `during` after `target_id` passed its freshness check, before it ingests (Codex race probe)."""
    original = edits._output_bytes

    def hooked(engine, files_dir, action):
        data = original(engine, files_dir, action)
        if action.id == target_id:
            during()
        return data

    monkeypatch.setattr(edits, "_output_bytes", hooked)


def test_concurrent_apply_from_same_base_leaves_loser_stale(model, monkeypatch):
    engine, files, model_id, base = model
    a = _approved(engine, files, model_id, base, "REI120")
    b = _approved(engine, files, model_id, base, "REI150")
    _interleave(monkeypatch, a.id, lambda: edits.apply(engine, files, b.id))
    with pytest.raises(EditConflict) as err:
        edits.apply(engine, files, a.id)
    assert err.value.code == "stale"
    assert edits.get(engine, b.id).state == "applied"
    assert edits.get(engine, a.id).state == "stale"
    with engine.connect() as conn:
        assert edits.repo.head_revision(conn, model_id).seq == 2  # no third revision from a stale base


def test_double_apply_of_one_action_keeps_first_result(model, monkeypatch):
    engine, files, model_id, base = model
    a = _approved(engine, files, model_id, base, "REI120")
    _interleave(monkeypatch, a.id, lambda: monkeypatch.undo() or edits.apply(engine, files, a.id))
    with pytest.raises(EditConflict) as err:
        edits.apply(engine, files, a.id)
    assert err.value.code == "invalid_state"
    done = edits.get(engine, a.id)
    assert done.state == "applied" and revisions.revision_seq(engine, done.result_revision_id) == 2
