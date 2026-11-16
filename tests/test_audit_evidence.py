from dataclasses import replace

from sqlalchemy import update

from axiom.audit_evidence import build_manifest, content_hash, source_fingerprint
from axiom.extract import extract
from axiom.quantities.plausibility import META
from axiom.repo import tables
from axiom.repo.db import get_engine, migrate
from axiom.rules.engine import run_rules
from axiom.rules.provenance import RuleSource, builtin_provenance
from axiom.score import load_config
from axiom.services import audits, projects, revisions


def test_content_hash_is_canonical_and_changes_with_values():
    assert content_hash({"b": 2, "a": 1}) == content_hash({"a": 1, "b": 2})
    assert content_hash({"a": 1}) != content_hash({"a": 2})


def test_source_fingerprint_tracks_content_not_location(tmp_path):
    left, right = tmp_path / "left", tmp_path / "right"
    for root in (left, right):
        root.mkdir()
        (root / "rule.py").write_text("VERSION = 1\n")
    assert source_fingerprint(left) == source_fingerprint(right)
    (right / "rule.py").write_text("VERSION = 2\n")
    assert source_fingerprint(left) != source_fingerprint(right)


def test_unknown_rule_source_is_not_inferred_and_heuristics_are_labeled():
    assert builtin_provenance("CUSTOM-001") == {}
    assert RuleSource().kind == "unknown"
    assert builtin_provenance("GEO-003")["source"].kind == "heuristic"
    assert META.source.kind == "heuristic"
    assert META.source.clause is None


def test_manifest_records_effective_rules_and_full_config(ifc_path):
    snap = extract(ifc_path("clean"))
    out, cfg = run_rules(snap, 1), load_config()
    runtime = {"source_sha256": "a" * 64, "lock_sha256": None, "dependencies": {}}
    first = build_manifest(snap.meta, out, cfg, runtime, ids_hash=None)
    assert first == build_manifest(snap.meta, out, cfg, runtime, ids_hash=None)
    changed_cfg = cfg.model_copy(update={"weights": dict(reversed(list(cfg.weights.items())))})
    assert first == build_manifest(snap.meta, out, changed_cfg, runtime, ids_hash=None)
    changed_cfg = cfg.model_copy(update={"rules": {**cfg.rules, "TST-*": next(iter(cfg.weights))}})
    assert first["sha256"] != build_manifest(snap.meta, out, changed_cfg, runtime, ids_hash=None)["sha256"]
    with_geometry = replace(out, rules=(*out.rules, META))
    second = build_manifest(snap.meta, with_geometry, cfg, runtime, ids_hash=None)
    assert first["sha256"] != second["sha256"]
    assert "QTO-002" in {r["id"] for r in second["rules"]}
    assert all(r["source"]["kind"] != "unknown" and r["required_inputs"] for r in first["rules"])
    changed_build = {**runtime, "source_sha256": "b" * 64}
    assert first["sha256"] != build_manifest(snap.meta, out, cfg, changed_build, ids_hash=None)["sha256"]
    assert first["sha256"] != build_manifest(snap.meta, out, cfg, runtime, ids_hash="c" * 64)["sha256"]
    assert "created_at" not in first


def test_persisted_provenance_and_legacy_unknown(tmp_path, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'audit.db'}")
    migrate(engine)
    model = projects.ensure_model(engine, "Demo", "Model")
    revision = revisions.ingest(engine, model, ifc_path("rev3"), files_dir=tmp_path / "files").revision_id
    first, second = audits.run_audit(engine, revision), audits.run_audit(engine, revision)
    a, b = (audits.load_audit_summary(engine, run.audit_run_id) for run in (first, second))
    assert a["evidence_manifest"] == b["evidence_manifest"]
    assert audits.load_findings(engine, first.audit_run_id) == first.findings
    assert {f.identity_key for f in first.findings} == {f.identity_key for f in second.findings}
    manifest = a["evidence_manifest"]
    assert manifest["dependencies"]["ifcopenshell"]
    assert len(manifest["build"]["source_sha256"]) == 64
    with engine.begin() as conn:
        stored = conn.execute(
            tables.audit_runs.select().where(tables.audit_runs.c.id == first.audit_run_id)
        ).one()
        legacy = {k: v for k, v in stored.summary_json.items() if k != "evidence_manifest"}
        conn.execute(
            update(tables.audit_runs)
            .where(tables.audit_runs.c.id == first.audit_run_id)
            .values(summary_json=legacy)
        )
    assert audits.load_audit_summary(engine, first.audit_run_id)["evidence_manifest"] is None


def test_manifest_preserves_first_match_scoring_pattern_order(ifc_path):
    snap = extract(ifc_path("clean"))
    out, cfg = run_rules(snap, 1), load_config()
    dimensions = list(cfg.weights)
    rules = {"GEO-*": dimensions[0], "GEO-001": dimensions[1]}
    first = cfg.model_copy(update={"rules": rules})
    second = cfg.model_copy(update={"rules": dict(reversed(list(rules.items())))})
    runtime = {"source_sha256": "a" * 64, "lock_sha256": None, "dependencies": {}}
    assert first.dimension_of("GEO-001") != second.dimension_of("GEO-001")
    a = build_manifest(snap.meta, out, first, runtime, ids_hash=None)
    b = build_manifest(snap.meta, out, second, runtime, ids_hash=None)
    assert a["scoring_config_sha256"] != b["scoring_config_sha256"]
    assert a["sha256"] != b["sha256"]
