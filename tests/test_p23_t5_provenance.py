"""P23 T5: provenance reaches findings, reports, BCF and certificates; advisory criticals do not block."""

import io
import zipfile
from pathlib import Path

from axiom.certificate import digest
from axiom.findings import Finding
from axiom.repo.db import get_engine, migrate
from axiom.report import render
from axiom.report.sources import source_view
from axiom.score import ScoringConfig, compute_mhi
from axiom.services import audits, projects, reports, revisions
from axiom.services.certificates import certificate_sources
from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture

IDS = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"
CFG = ScoringConfig(version="t", weights={"geometry": 1.0}, rules={"*": "geometry"})


def _critical(rule_id: str) -> Finding:
    return Finding(
        identity_key=f"k-{rule_id}", rule_id=rule_id, rule_version="1", status="fail", severity="critical",
        category="geometry", dimension="geometry", issue_key="x", global_id=None, step_id=None,
        ifc_class=None, element_name=None, expected=None, actual=None, message="m", evidence={},
    )  # fmt: skip


def test_advisory_criticals_do_not_block_but_ifc_spec_and_unknown_kinds_do():
    counts = {"GEO-001": {"fail": 1}, "GEO-002": {"fail": 1}, "NEW-1": {"fail": 1}}
    findings = (_critical("GEO-001"), _critical("GEO-002"), _critical("NEW-1"))
    kinds = {"GEO-001": "project_rule", "GEO-002": "ifc_spec"}
    r = compute_mhi(counts, findings, CFG, rule_kinds=kinds)
    assert r.blocking == ("k-GEO-002", "k-NEW-1") and r.blocked
    only_advisory = compute_mhi({"GEO-001": {"fail": 1}}, findings[:1], CFG, rule_kinds=kinds)
    assert only_advisory.blocking == () and not only_advisory.blocked


def test_source_labels_and_unknown_stays_unrecorded():
    guidance = source_view({"kind": "project_rule", "reference": "Axiom named material requirement"})
    assert guidance["label"] == "Axiom guidance · Axiom named material requirement"
    ids = source_view({"kind": "ids", "reference": "SPEC-1", "edition": "1.0"}, "client.ids")
    assert ids["label"] == "IDS client.ids · specification SPEC-1 · edition 1.0"
    spec = source_view({"kind": "ifc_spec", "reference": "IfcRoot", "clause": "WR1"})
    assert spec["label"] == "IFC specification · IfcRoot · clause WR1"
    assert source_view({"kind": "unknown", "reference": None}) is None and source_view(None) is None


def test_certificate_sources_are_sorted_unique_verdict_only_and_move_the_digest():
    rule = lambda rid, **s: {"id": rid, "source": {"kind": "ifc_spec", "reference": "R", **s}}  # noqa: E731
    summary = {
        "rules": [rule("B", edition="2"), rule("A", edition="1"), rule("A2", edition="1"), rule("C"),
                  {"id": "U"}, rule("N", edition="9")],
        "counts": {"A": {"pass": 1}, "A2": {"fail": 1}, "B": {"pass": 1}, "C": {"warning": 1},
                   "U": {"pass": 1}, "N": {"not_applicable": 4}},
    }  # fmt: skip
    got = certificate_sources(summary)
    assert [(s["kind"], s["edition"]) for s in got] == [
        ("ifc_spec", None),
        ("ifc_spec", "1"),
        ("ifc_spec", "2"),
        ("unknown", None),
    ]
    assert got[-1] == {"kind": "unknown", "reference": None, "edition": None, "clause": None}
    changed = {**summary, "rules": [rule("B", edition="3"), *summary["rules"][1:]]}
    assert digest({"sources": got}) != digest({"sources": certificate_sources(changed)})


def _audited(tmp_path, ifc_path, ids: Path):
    engine = get_engine(f"sqlite:///{tmp_path / 'axiom.db'}")
    migrate(engine)
    files = tmp_path / "files"
    model = projects.ensure_model(engine, "Demo", "Structure")
    rev = revisions.ingest(engine, model, ifc_path("rev1"), files_dir=files).revision_id
    return engine, audits.run_audit(engine, rev, ids_path=ids, files_dir=files).audit_run_id


def test_ids_version_mismatch_is_persisted_and_rendered(tmp_path, ifc_path):
    old = tmp_path / "old.ids"
    old.write_text(
        IDS.read_text(encoding="utf-8").replace("IFC2X3 IFC4 IFC4X3_ADD2", "IFC2X3"), encoding="utf-8"
    )
    engine, aid = _audited(tmp_path, ifc_path, old)
    reason = audits.load_audit_summary(engine, aid)["ids_version_mismatch"]
    assert reason.startswith("IDS targets IFC2X3; model is IFC4")
    report = reports.build(engine, aid)
    assert report["ids_version_mismatch"] == reason and reason in render(report, "html")
    ok_engine, ok = (
        _audited(tmp_path / "ok", ifc_path, IDS) if (tmp_path / "ok").mkdir() is None else (None, None)
    )
    assert audits.load_audit_summary(ok_engine, ok)["ids_version_mismatch"] is None


def test_findings_report_and_bcf_carry_source(tmp_path, ifc_path):
    engine, aid = _audited(tmp_path, ifc_path, IDS)
    report = reports.build(engine, aid)
    labels = {f["rule_id"]: (f["source"] or {}).get("label") for f in report["findings"]}
    assert labels["MAT-001"] == "Axiom guidance · Axiom named material requirement"
    ids_labels = [v for k, v in labels.items() if k.startswith("IDS:")]
    assert ids_labels and all(v.startswith("IDS file · specification ") for v in ids_labels)
    html = render(report, "html")
    assert "Axiom guidance · Axiom named material requirement" in html
    z = zipfile.ZipFile(io.BytesIO(render(report, "bcf")))
    assert any(b"Source: Axiom guidance" in z.read(n) for n in z.namelist() if n.endswith(".bcf"))


def test_api_finding_rows_and_certificate_expose_sources(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    pid = c.get(f"{V1}/models/{mid}").json()["project_id"]
    c.put(
        f"{V1}/projects/{pid}/gate-policy",
        json={"min_score": 50, "block_severity": "critical", "require_ids": False},
    )
    aid = _upload(c, mid, ifc_path("rev1"))["result"]["audit_run_id"]
    rows = c.get(f"{V1}/audits/{aid}/findings").json()
    mat = next(f for f in rows if f["rule_id"] == "MAT-001")
    assert mat["source"]["kind"] == "project_rule" and mat["source"]["label"].startswith("Axiom guidance")
    cert = c.post(f"{V1}/audits/{aid}/certificates", json={"issued_by": "t"}).json()
    kinds = {s["kind"] for s in cert["payload"]["sources"]}
    assert "project_rule" in kinds and cert["payload"]["ids_files"] == [] and cert["valid"]


def test_kz_design_code_rules_are_labelled_draft_until_a_specialist_reviews_them():
    # P25 exit gate 6: a KZ rule nobody has verified must say so wherever its source is shown
    from axiom.rules.kz_fire import common as fire  # noqa: PLC0415
    from axiom.rules.kz_mgn import _meta as mgn_meta  # noqa: PLC0415

    for meta in (fire._meta("KZ-FIRE-X", "n", "5.2.4", (), ()), mgn_meta("KZ-MGN-X", "n", "4.1", (), ())):
        assert meta.source.review == "draft"
    kz = {"kind": "project_rule", "reference": "СП РК 2.02-101-2022", "clause": "5.2.4", "review": "draft"}
    view = source_view(kz)
    assert view["label"].endswith("draft, not verified by a specialist")
    assert view["review"] == "draft"
    assert "draft" not in source_view({"kind": "ifc_spec", "reference": "ISO 16739"})["label"]
