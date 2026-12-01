"""P15 Task 2: missing inputs are insufficient_data, kept with their reason; completeness is explicit."""

import pytest
from sqlalchemy import update

from axiom.extract import extract
from axiom.findings import CheckStatus
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import audit_runs
from axiom.rules import RuleMeta, Scope, builtin_rules, run_rules
from axiom.rules.bsi import BSI_RULES
from axiom.rules.bsi_georef import BSI_GEOREF_RULES
from axiom.rules.bsi_psets import BSI_PSET_RULES
from axiom.rules.bsi_representation import BSI_REPRESENTATION_RULES
from axiom.rules.bsi_semantics import BSI_SEMANTICS_RULES
from axiom.rules.engine import CheckResult
from axiom.score import ScoringConfig, compute_mhi
from axiom.score.completeness import rule_completeness
from axiom.services import audits, projects, revisions

CFG = ScoringConfig(
    version="t1",
    weights={"geometry": 0.5, "spatial": 0.5},
    rules={"GEO-*": "geometry", "SPA-*": "spatial"},
)
BUILTIN = {r.meta.id: r for r in builtin_rules()}


def _run(snap, *ids):
    return run_rules(snap, model_id=1, rules=[BUILTIN[i] for i in ids])


def _no_storeys(snap):
    elements = tuple(e.model_copy(update={"storey_global_id": None, "container_global_id": None})
                     for e in snap.elements)  # fmt: skip
    return snap.model_copy(update={"spatial": (), "elements": elements})


# --- scoring ---------------------------------------------------------------------------------------


def test_known_answer_four_pass_two_insufficient_scores_100_with_two_thirds_coverage():
    counts = {"GEO-001": {"pass": 4}, "SPA-001": {"insufficient_data": 2}}
    r = compute_mhi(counts, (), CFG)
    assert r.score == 100
    assert r.coverage == pytest.approx(66.6667, abs=1e-4)
    assert r.dimensions["spatial"].insufficient_data == 2 and r.dimensions["spatial"].score is None
    c = rule_completeness(counts, ["GEO-001", "SPA-001"])
    assert c["complete"] is False and c["unresolved_rule_ids"] == ["SPA-001"]


# --- completeness ----------------------------------------------------------------------------------


def test_every_required_rule_with_a_verdict_is_complete():
    c = rule_completeness({"A": {"pass": 3, "fail": 1}, "B": {"warning": 2}}, ["A", "B"])
    assert c == {
        "complete": True,
        "required_rule_ids": ["A", "B"],
        "unresolved_rule_ids": [],
        "reasons": [],
        "counts": {"A": {"pass": 3, "fail": 1}, "B": {"warning": 2}},
    }


def test_explicit_not_applicable_is_complete_but_missing_or_empty_results_are_not():
    c = rule_completeness({"NA": {"not_applicable": 1}, "EMPTY": {}}, ["NA", "EMPTY", "ABSENT"])
    assert c["complete"] is False
    assert c["unresolved_rule_ids"] == ["ABSENT", "EMPTY"]
    assert {"rule_id": "ABSENT", "code": "not_run"} in c["reasons"]
    assert {"rule_id": "EMPTY", "code": "no_result"} in c["reasons"]


@pytest.mark.parametrize("status", ["error", "not_evaluated", "insufficient_data"])
def test_any_unresolved_result_makes_the_rule_incomplete(status):
    c = rule_completeness({"A": {"pass": 9, status: 1}}, ["A"])
    assert c["complete"] is False
    assert c["reasons"] == [{"rule_id": "A", "code": status, "n": 1}]


def test_rules_outside_the_required_set_do_not_count():
    assert rule_completeness({"A": {"pass": 1}, "X": {"error": 1}}, ["A"])["complete"] is True


# --- engine and built-in rules ---------------------------------------------------------------------


def test_element_rule_with_no_matching_elements_records_explicit_not_applicable(ifc_path):
    meta = RuleMeta(
        "TST-002", "1", "t", "metadata", "low", "naming", Scope.ELEMENT, ("IfcFlowTerminal",), "x"
    )
    out = run_rules(extract(ifc_path("clean")), model_id=1, rules=[(meta, lambda el, ctx: None)])
    assert out.counts["TST-002"] == {"not_applicable": 1}
    assert out.findings == ()


def test_unresolved_results_are_kept_as_findings_with_their_reason(ifc_path):
    def needs_input(el, ctx):
        return CheckResult(CheckStatus.INSUFFICIENT_DATA, "input:absent", evidence={"missing_inputs": ["X"]})

    meta = RuleMeta("TST-003", "1", "t", "metadata", "low", "naming", Scope.ELEMENT, ("IfcColumn",), "x")
    out = run_rules(extract(ifc_path("clean")), model_id=1, rules=[(meta, needs_input)])
    assert out.counts["TST-003"] == {"insufficient_data": 4}
    assert {(f.status, f.issue_key, tuple(f.evidence["missing_inputs"])) for f in out.findings} == {
        ("insufficient_data", "input:absent", ("X",))
    }


def test_containment_without_any_storey_or_facility_is_insufficient_data(ifc_path):
    out = _run(_no_storeys(extract(ifc_path("clean"))), "SPA-001")
    assert set(out.counts["SPA-001"]) == {"insufficient_data"}
    f = out.findings[0]
    assert f.issue_key == "storey:none_in_model"
    assert f.evidence["missing_inputs"] == ["IfcBuildingStorey or IfcFacility"]


def test_storey_rules_without_storeys_are_explicitly_not_applicable(ifc_path):
    out = _run(_no_storeys(extract(ifc_path("clean"))), "SPA-002")
    assert out.counts["SPA-002"] == {"not_applicable": 1}


def test_storey_without_elevation_is_insufficient_data(ifc_path):
    snap = extract(ifc_path("clean"))
    spatial = tuple(n.model_copy(update={"elevation_m": None}) if n.ifc_class == "IfcBuildingStorey" else n
                    for n in snap.spatial)  # fmt: skip
    out = _run(snap.model_copy(update={"spatial": spatial}), "SPA-002")
    assert set(out.counts["SPA-002"]) == {"insufficient_data"}
    assert all(f.evidence["missing_inputs"] == ["IfcBuildingStorey.Elevation"] for f in out.findings)


def test_placement_outliers_without_placements_are_insufficient_data(ifc_path):
    snap = extract(ifc_path("clean"))
    snap = snap.model_copy(update={"elements": tuple(e.model_copy(update={"origin_m": None})
                                                     for e in snap.elements)})  # fmt: skip
    out = _run(snap, "GEO-003")
    assert set(out.counts["GEO-003"]) == {"insufficient_data"}
    assert {f.issue_key for f in out.findings} == {"placement:too_few_placed"}


def test_model_rules_on_an_empty_model_state_their_applicability(ifc_path):
    snap = extract(ifc_path("clean")).model_copy(update={"elements": (), "spatial": ()})
    out = _run(snap, "GEO-002", "GEO-003")
    assert out.counts == {"GEO-002": {"not_applicable": 1}, "GEO-003": {"not_applicable": 1}}


def test_missing_required_property_is_still_a_fail(ifc_path):
    out = _run(extract(ifc_path("missing_material")), "MAT-001")
    assert {f.status for f in out.findings} == {"fail"}


# --- audit service ---------------------------------------------------------------------------------


@pytest.fixture
def audit_env(tmp_path, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    files = tmp_path / "files"
    rev = revisions.ingest(engine, model_id, ifc_path("clean"), files_dir=files).revision_id
    return engine, rev, files


def test_audit_freezes_the_required_set_and_its_completeness(audit_env):
    engine, rev, files = audit_env
    run = audits.run_audit(engine, rev, files_dir=files)
    c = audits.load_audit_summary(engine, run.audit_run_id)["completeness"]
    assert c["complete"] is True
    assert set(c["required_rule_ids"]) == set(BUILTIN) | {"IFC-SCHEMA"} | {
        m.id
        for m, _ in (
            *BSI_RULES,
            *BSI_GEOREF_RULES,
            *BSI_SEMANTICS_RULES,
            *BSI_PSET_RULES,
            *BSI_REPRESENTATION_RULES,
        )
    }
    assert run.completeness == c


def test_audit_without_the_ifc_file_is_incomplete_because_schema_was_not_evaluated(audit_env):
    engine, rev, _ = audit_env
    run = audits.run_audit(engine, rev)
    assert run.completeness["complete"] is False
    assert {"rule_id": "IFC-SCHEMA", "code": "not_evaluated", "n": 1} in run.completeness["reasons"]


def test_legacy_summary_reads_completeness_as_unknown(audit_env):
    engine, rev, files = audit_env
    run = audits.run_audit(engine, rev, files_dir=files)
    with engine.begin() as conn:
        summary = audits.load_audit_summary(engine, run.audit_run_id)
        legacy = {k: v for k, v in summary.items() if k not in ("completeness", "scoring_config")}
        conn.execute(
            update(audit_runs).where(audit_runs.c.id == run.audit_run_id).values(summary_json=legacy)
        )
    assert audits.load_audit_summary(engine, run.audit_run_id)["completeness"] is None


def test_insufficient_data_finding_round_trips_through_persistence(audit_env, ifc_path, tmp_path):
    import ifcopenshell  # noqa: PLC0415

    engine, _, files = audit_env
    f = ifcopenshell.open(str(ifc_path("clean")))
    for storey in f.by_type("IfcBuildingStorey"):
        storey.Elevation = None
    f.write(str(no_elevation := tmp_path / "no_elevation.ifc"))
    model_id = projects.ensure_model(engine, "Demo", "Other")
    rev = revisions.ingest(engine, model_id, no_elevation, files_dir=files).revision_id
    run = audits.run_audit(engine, rev, files_dir=files)
    stored = [f for f in audits.load_findings(engine, run.audit_run_id) if f.status == "insufficient_data"]
    assert stored and stored[0].evidence["missing_inputs"]
    assert run.completeness["complete"] is False


# --- GEO-001 body by RepresentationIdentifier (Task 2a) --------------------------------------------


def _column(ifc_path, **update):
    snap = extract(ifc_path("clean"))
    c1 = next(e for e in snap.elements if e.name == "C1")
    els = tuple(e.model_copy(update=update) if e is c1 else e for e in snap.elements)
    out = _run(snap.model_copy(update={"elements": els}), "GEO-001")
    return [f for f in out.findings if f.element_name == "C1"]


def test_extracted_elements_record_body_identifiers(ifc_path):
    c1 = next(e for e in extract(ifc_path("clean")).elements if e.name == "C1")
    assert "Body" in c1.representation_identifiers


def test_axis_only_representation_has_no_body(ifc_path):
    (f,) = _column(ifc_path, representation_identifiers=("Axis",), representation_types=("Curve3D",))
    assert (f.status, f.issue_key) == ("fail", "geometry:no_body")


def test_named_non_body_representation_fails_even_with_a_solid_type(ifc_path):
    (f,) = _column(ifc_path, representation_identifiers=("Box",), representation_types=("BoundingBox",))
    assert (f.status, f.issue_key) == ("fail", "geometry:no_body")


def test_unnamed_solid_representation_falls_back_to_the_type_check(ifc_path):
    assert _column(ifc_path, representation_identifiers=(), representation_types=("SweptSolid",)) == []


def test_legacy_snapshot_without_identifiers_is_insufficient_data(ifc_path):
    (f,) = _column(ifc_path, representation_identifiers=None)
    assert (f.status, f.issue_key) == ("insufficient_data", "geometry:identifiers_unknown")
    assert f.evidence["missing_inputs"] == ["IfcShapeRepresentation.RepresentationIdentifier"]


def test_insufficient_data_findings_state_expected_and_actual(ifc_path):
    (f, *_) = _run(_no_storeys(extract(ifc_path("clean"))), "SPA-001").findings
    assert (f.expected, f.actual) == ("IfcBuildingStorey or IfcFacility present", "absent")


def test_reingesting_a_legacy_revision_backfills_representation_identifiers(audit_env, ifc_path):
    from axiom.repo.tables import elements  # noqa: PLC0415

    engine, rev, files = audit_env
    with engine.begin() as conn:
        conn.execute(
            update(elements).where(elements.c.revision_id == rev).values(representation_identifiers=None)
        )
    model_id = projects.ensure_model(engine, "Demo", "Structure")
    again = revisions.ingest(engine, model_id, ifc_path("clean"), files_dir=files)
    assert (again.revision_id, again.created) == (rev, False)
    snap = revisions.load_snapshot(engine, rev)
    assert all(e.representation_identifiers is not None for e in snap.elements)
    assert "Body" in next(e for e in snap.elements if e.name == "C1").representation_identifiers
