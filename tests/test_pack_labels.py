"""Pack labels on findings and audit-time pack versions (P23 T29: P6, P11)."""

import shutil

import yaml

from axiom.report.sources import source_view
from axiom.standards import resolver
from tests.test_api import V1, _model, _upload, _wait, client  # noqa: F401 - client is a fixture

KZ = {"jurisdiction": "KZ", "object_type": "building"}
PACKS = [{"id": "kz-itz-template-buildings", "version": "0.1", "title": "KZ ИТЗ"}]


def test_pack_rule_label_names_pack_version_and_clause():
    src = {
        "kind": "ids",
        "reference": "kz-itz-template-buildings@0.1 [draft] KZ-WALL",
        "edition": "1.0",
        "clause": "7.7; табл. Е.1 п. 1",
    }
    view = source_view(src, "Structural basic", PACKS)
    assert view["label"] == "KZ ИТЗ 0.1 · specification KZ-WALL · clause 7.7; табл. Е.1 п. 1"


def test_ids_rule_without_pack_keeps_ids_label():
    src = {"kind": "ids", "reference": "SPEC-1"}
    assert (
        source_view(src, "Structural basic", PACKS)["label"] == "IDS Structural basic · specification SPEC-1"
    )


def _pack_changed(tmp_path, monkeypatch, version="0.3"):
    """The parent process (API reads) sees the pack file as `version` with edited content."""
    root = tmp_path / "standards"
    shutil.copytree(resolver.standards_root(), root)
    index = yaml.safe_load((root / "index.yaml").read_text(encoding="utf-8"))
    index["packs"][0]["version"] = version
    (root / "index.yaml").write_text(yaml.safe_dump(index, allow_unicode=True), encoding="utf-8")
    with (root / "kz" / "sources.yaml").open("a", encoding="utf-8") as fh:
        fh.write("# edited\n")
    monkeypatch.setattr(resolver, "standards_root", lambda: root)


def _audited(c, ifc_path):
    mid = _model(c)
    pid = c.get(f"{V1}/models/{mid}").json()["project_id"]
    c.put(f"{V1}/projects/{pid}/standards", json=KZ)
    c.put(
        f"{V1}/projects/{pid}/gate-policy",
        json={"min_score": 0, "block_severity": "critical", "require_ids": False},
    )
    return _upload(c, mid, ifc_path("rev1"))["result"]


def test_stored_audit_keeps_pack_version_after_pack_changes(client, ifc_path, tmp_path, monkeypatch):  # noqa: F811
    c = client
    aid = _audited(c, ifc_path)["audit_run_id"]
    _pack_changed(tmp_path, monkeypatch)

    pack, _mep = c.get(f"{V1}/audits/{aid}").json()["packs"]
    assert (pack["id"], pack["version"], pack["current_version"], pack["outdated"]) == (
        "kz-itz-template-buildings", "0.2", "0.3", True,
    )  # fmt: skip
    assert pack["title"] == "KZ ИТЗ"
    labels = {
        f["source"]["label"]
        for f in c.get(f"{V1}/audits/{aid}/findings").json()
        if "kz-itz-template-buildings@" in f["source"]["reference"]
    }
    assert labels and all(label.startswith("KZ ИТЗ 0.2 · ") for label in labels)


def test_reaudit_records_a_new_audit_of_the_same_revision(client, ifc_path):  # noqa: F811
    c = client
    result = _audited(c, ifc_path)
    r = c.post(f"{V1}/revisions/{result['revision_id']}/audits")
    assert r.status_code == 202
    new = _wait(c, r.json()["job_id"])["result"]
    assert new["revision_id"] == result["revision_id"] and new["audit_run_id"] != result["audit_run_id"]
    pack, _mep = c.get(f"{V1}/audits/{new['audit_run_id']}").json()["packs"]
    assert (pack["version"], pack["outdated"]) == ("0.2", False)
    assert c.get(f"{V1}/revisions/{result['revision_id']}").json()["latest_audit_id"] == new["audit_run_id"]


def test_reaudit_unknown_revision_is_404(client):  # noqa: F811
    assert client.post(f"{V1}/revisions/999/audits").status_code == 404
