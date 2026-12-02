"""Pack resolver: status filter, draft label, stage filter, pack hash (P23/T6)."""

import shutil
from pathlib import Path

import yaml

from axiom.standards import list_packs, pack_refs, resolve, standards_root


def _root(tmp_path: Path, *statuses: str) -> Path:
    shutil.copytree(standards_root(), tmp_path / "s")
    root = tmp_path / "s"
    base = yaml.safe_load((root / "index.yaml").read_text())["packs"][0]
    packs = [{**base, "id": f"p{i}", "status": s} for i, s in enumerate(statuses)]
    (root / "index.yaml").write_text(yaml.safe_dump({"packs": packs}))
    return root


def test_kz_building_design_resolves_the_draft_kz_packs():
    pack, mep = resolve("KZ", "building", "design")
    assert (pack.ref, pack.status, pack.draft) == ("kz-itz-template-buildings@0.2", "draft", True)
    assert (mep.ref, mep.title, mep.draft) == ("kz-itz-template-mep@0.1", "KZ ИТЗ ИС", True)


def test_no_selection_or_other_jurisdiction_resolves_nothing():
    assert resolve(None, None) == [] and resolve("KZ", None) == []
    assert resolve("DE", "building") == [] and resolve("KZ", "bridge") == []


def test_stage_filters_but_unstaged_revision_keeps_the_pack():
    assert resolve("KZ", "building", "concept") == []
    assert len(resolve("KZ", "building", None)) == 2


def test_only_draft_and_verified_resolve(tmp_path):
    root = _root(tmp_path, "draft", "verified", "pending_source", "retired")
    assert [p.id for p in resolve("KZ", "building", root=root)] == ["p0", "p1"]
    assert len(list_packs(root)) == 4


def test_pack_hash_covers_ids_and_sources_yaml(tmp_path):
    root = _root(tmp_path, "draft")
    before = resolve("KZ", "building", root=root)[0].hash  # read now: the property reads files lazily
    assert len(before) == 64 and before == resolve("KZ", "building", root=root)[0].hash
    sources = root / "kz" / "sources.yaml"
    sources.write_text(sources.read_text() + "\n# edited\n")
    assert resolve("KZ", "building", root=root)[0].hash != before
    ids = root / "kz" / "itz-template-buildings.ids"
    changed = resolve("KZ", "building", root=root)[0].hash
    ids.write_text(ids.read_text() + "\n")
    assert resolve("KZ", "building", root=root)[0].hash != changed


def test_pack_refs_record_id_version_status_hash():
    ref, _mep = pack_refs(resolve("KZ", "building"))
    assert ref.as_dict()["id"] == "kz-itz-template-buildings" and ref.version == "0.2"
    assert ref.status == "draft" and len(ref.sha256) == 64
