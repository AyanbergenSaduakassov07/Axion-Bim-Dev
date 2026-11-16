import hashlib
import json

import pytest
from bcf.v2.bcfxml import BcfXml as BcfXml21
from bcf.v3.bcfxml import BcfXml as BcfXml30

from scripts.bcf_verification_bundle import build_bundle
from tests.fixtures.factory import stable_guid


def test_bundle_contains_known_models_topics_and_pending_external_results(tmp_path):
    destination = tmp_path / "bundle"
    build_bundle(destination)
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["external_verification"] == "pending"
    assert manifest["synthetic_only"] is True
    for name, sha in manifest["sha256"].items():
        assert hashlib.sha256((destination / name).read_bytes()).hexdigest() == sha
    expected = {
        "r1": {("MAT-001", "C2"), ("MAT-001", "C3"), ("CLS-001", "W1")},
        "r2": {("MAT-001", "C2"), ("CLS-001", "W1")},
    }
    for revision, names in expected.items():
        topics = manifest["revisions"][revision]["topics"]
        assert {(topic["rule_id"], topic["element_name"]) for topic in topics} == names
        for version, loader in (("21", BcfXml21), ("30", BcfXml30)):
            archive = loader.load(destination / f"{revision}-bcf{version}.bcf")
            assert set(archive.topics) == {topic["topic_guid"] for topic in topics}
            for topic in topics:
                imported = archive.topics[topic["topic_guid"]]
                (viewpoint,) = imported.viewpoints.values()
                assert viewpoint.get_selected_guids() == [stable_guid(topic["element_name"])]
                assert viewpoint.visualization_info.perspective_camera is not None
                component = viewpoint.visualization_info.components.selection.component[0]
                assert component.authoring_tool_id == f"AXIOM-TEST-{topic['element_name']}"
                if topic["element_name"] == "C2":
                    assert imported.topic.assigned_to == "Synthetic reviewer"
                    assert str(imported.topic.due_date).startswith("2030-01-01")
                    comments = imported.markup.comment if version == "21" else imported.topic.comments.comment
                    assert any("Synthetic handoff note" in comment.comment for comment in comments)
    ids = [
        {(t["rule_id"], t["element_name"]): t["topic_guid"] for t in manifest["revisions"][rev]["topics"]}
        for rev in ("r1", "r2")
    ]
    assert ids[0][("MAT-001", "C2")] == ids[1][("MAT-001", "C2")]
    observations = json.loads((destination / "observations.json").read_text())
    assert observations["target_application"] is None
    assert all(value == "pending" for value in observations["checks"].values())
    assert not list(destination.rglob("*.db"))


def test_bundle_refuses_to_overwrite_existing_directory(tmp_path):
    existing = tmp_path / "existing"
    existing.mkdir()
    marker = existing / "keep.txt"
    marker.write_text("keep")
    with pytest.raises(FileExistsError):
        build_bundle(existing)
    assert marker.read_text() == "keep"


def test_bundle_rejects_repository_output_without_creating_it():
    from scripts.bcf_verification_bundle import ROOT  # noqa: PLC0415

    destination = ROOT / "do-not-create-bcf-output"
    with pytest.raises(ValueError, match="outside"):
        build_bundle(destination)
    assert not destination.exists()


def test_failed_generation_leaves_no_partial_bundle(tmp_path, monkeypatch):
    def fail(*_args):
        raise ValueError("synthetic generation failure")

    monkeypatch.setattr("scripts.bcf_verification_bundle._revision", fail)
    destination = tmp_path / "failed"
    with pytest.raises(ValueError, match="synthetic generation failure"):
        build_bundle(destination)
    assert not destination.exists()
    assert not list(tmp_path.glob("axiom-bcf-*"))
