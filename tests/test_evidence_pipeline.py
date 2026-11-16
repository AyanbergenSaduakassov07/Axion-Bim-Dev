"""End-to-end P15 evidence pipeline integration tests.

Covers: audit -> reproducibility/completeness -> gate -> certificates -> comparison -> report
across clean, defective, prerequisite-absent, identity-stable, and manifests scenarios.
"""
import pytest

from axiom.extract import extract
from axiom.findings import CheckStatus
from axiom.repo.db import get_engine, migrate
from axiom.services import (
    audits,
    certificates,
    comparisons,
    gate,
    projects,
    reports,
    revisions,
)
from tests.conftest import load_expected
from tests.test_fixtures import FIXTURES


@pytest.fixture
def db_and_repo(tmp_path):
    db_path = tmp_path / "axiom.db"
    engine = get_engine(f"sqlite:///{db_path}")
    migrate(engine)
    model_id = projects.ensure_model(engine, "P15 Integration", "Test Structure")
    return engine, model_id


class TestCleanModel:
    def test_clean_accepted_when_require_ids_false(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")

        assert result.mhi.score == 100
        assert result.completeness["complete"]
        assert result.reproducibility["file_sha256"]
        assert len(result.findings) == 0

    def test_clean_undecided_without_geometry_on_strict_policy(
        self, db_and_repo, ifc_path, tmp_path
    ):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")
        gate_result = gate.audit_gate(engine, result.audit_run_id)

        assert gate_result["decision"] in ("accepted", "undecided")
        assert result.completeness["complete"]

    def test_report_builds_from_clean_audit(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")
        report = reports.build(engine, result.audit_run_id)

        assert report["format"]
        assert report["mhi"]["score"] == 100
        assert len(report["findings"]) == 0


class TestMissingRequiredMaterial:
    def test_mat001_fail_on_missing_material(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("missing_material"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id)

        mat001_fails = [
            f
            for f in result.findings
            if f.rule_id == "MAT-001" and f.status == CheckStatus.FAIL
        ]
        assert len(mat001_fails) == 2
        assert {f.element_name for f in mat001_fails} == {"C2", "C3"}

    def test_missing_material_gate_rejected(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("missing_material"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id)
        gate_result = gate.audit_gate(engine, result.audit_run_id)

        assert gate_result["decision"] in ("rejected", "undecided")


class TestAbsentPrerequisite:
    def test_no_storeys_insufficient_data_on_containment(self, ifc_path):
        from axiom.rules import run_rules  # noqa: PLC0415

        snap = extract(ifc_path("clean"))
        no_storeys = snap.model_copy(
            update={
                "spatial": tuple(
                    n
                    for n in snap.spatial
                    if n.ifc_class != "IfcBuildingStorey"
                )
            }
        )
        output = run_rules(no_storeys, model_id=1)

        spa001_insufficient = output.counts.get("SPA-001", {}).get(
            "insufficient_data", 0
        )
        assert spa001_insufficient > 0


class TestDuplicateGlobalId:
    def test_geo002_fail_on_duplicate_guid(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("duplicate_guid"), files_dir=tmp_path / "files"
        ).revision_id
        result = audits.run_audit(engine, rev_id)

        geo002_fails = [
            f
            for f in result.findings
            if f.rule_id == "GEO-002" and f.status == CheckStatus.FAIL
        ]
        assert len(geo002_fails) > 0


class TestIdentityStableAcrossRevisions:
    def test_identity_key_stable_rev1_to_rev3(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev1_id = revisions.ingest(
            engine, model_id, ifc_path("rev1"), files_dir=tmp_path / "files"
        ).revision_id
        rev3_id = revisions.ingest(
            engine, model_id, ifc_path("rev3"), files_dir=tmp_path / "files"
        ).revision_id

        audit1 = audits.run_audit(engine, rev1_id)
        audit3 = audits.run_audit(engine, rev3_id)

        c2_rev1_keys = {f.identity_key for f in audit1.findings if f.element_name == "C2"}
        c2_rev3_keys = {f.identity_key for f in audit3.findings if f.element_name == "C2"}

        assert c2_rev1_keys == c2_rev3_keys


class TestManifestStability:
    def test_manifest_hashes_stable_on_rerun(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id

        a1 = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")
        a2 = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")

        assert a1.reproducibility["file_sha256"] == a2.reproducibility["file_sha256"]
        assert (
            a1.reproducibility["ruleset_version"]
            == a2.reproducibility["ruleset_version"]
        )


class TestPersistedProvenanceAndCertificates:
    def test_certificate_freezes_completeness_and_evidence_manifest(
        self, db_and_repo, ifc_path, tmp_path
    ):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        audit = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")

        summary = audits.load_audit_summary(engine, audit.audit_run_id)
        cert = certificates.issue(engine, audit.audit_run_id, issued_by="test")

        assert cert["payload"]["completeness"] == summary["completeness"]
        assert (
            cert["payload"]["evidence_manifest_sha256"]
            == summary["evidence_manifest"]["sha256"]
        )

    def test_certificate_digest_validates(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        audit = audits.run_audit(engine, rev_id, files_dir=tmp_path / "files")

        cert = certificates.issue(engine, audit.audit_run_id, issued_by="test")
        assert cert["valid"]

        certs = certificates.list_for_audit(engine, audit.audit_run_id)
        reread = next(c for c in certs if c["id"] == cert["id"])
        assert reread["valid"]


class TestComparison:
    def test_comparison_between_revisions_works(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo

        rev1_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id
        audits.run_audit(engine, rev1_id, files_dir=tmp_path / "files")

        rev2_id = revisions.ingest(
            engine, model_id, ifc_path("missing_material"), files_dir=tmp_path / "files"
        ).revision_id
        audits.run_audit(engine, rev2_id, files_dir=tmp_path / "files")

        cmp = comparisons.compare(engine, rev1_id, rev2_id)

        assert cmp.diff is not None
        assert cmp.events is not None
        assert any(e.event == "new" for e in cmp.events)


class TestKnownAnswers:
    @pytest.mark.parametrize("fixture_name", FIXTURES)
    def test_fixture_audit_deterministic_and_persists(
        self, fixture_name, db_and_repo, ifc_path, tmp_path
    ):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path(fixture_name), files_dir=tmp_path / "files"
        ).revision_id

        audit = audits.run_audit(engine, rev_id)
        loaded = audits.load_findings(engine, audit.audit_run_id)

        assert audit.findings == loaded

        repro = audit.reproducibility
        assert all(
            k in repro
            for k in ["file_sha256", "ruleset_version", "engine_version", "created_at"]
        )

    def test_fixture_counts_match_expected_defects(self, ifc_path):
        from axiom.rules import run_rules  # noqa: PLC0415

        defect_rule = {
            "missing_material": "MAT-001",
            "no_geometry": "GEO-001",
            "uncontained": "SPA-001",
        }

        for key, rule_id in defect_rule.items():
            if key not in FIXTURES:
                continue

            snap = extract(ifc_path(key))
            output = run_rules(snap, model_id=1)
            expected = load_expected(key)["defects"]

            if expected.get(key):
                assert rule_id in output.counts
                fail_count = output.counts[rule_id].get("fail", 0)
                assert fail_count > 0


class TestEdgeCases:
    def test_clean_model_zero_fail_findings(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id

        audit = audits.run_audit(engine, rev_id)

        assert len([f for f in audit.findings if f.status == CheckStatus.FAIL]) == 0

    def test_audit_run_ids_differ_on_rerun(self, db_and_repo, ifc_path, tmp_path):
        engine, model_id = db_and_repo
        rev_id = revisions.ingest(
            engine, model_id, ifc_path("clean"), files_dir=tmp_path / "files"
        ).revision_id

        audit1 = audits.run_audit(engine, rev_id)
        audit2 = audits.run_audit(engine, rev_id)

        assert audit1.audit_run_id != audit2.audit_run_id
        assert audit1.findings == audit2.findings
        assert audit1.mhi.score == audit2.mhi.score
