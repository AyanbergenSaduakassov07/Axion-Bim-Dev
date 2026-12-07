"""ISO 7817-1 LOIN files on standards packs (G-14): structure and source keys are validated."""

from dataclasses import replace

import pytest

from axiom.standards import list_packs
from axiom.standards.loin import pack_loin


@pytest.mark.parametrize("pack", [p for p in list_packs() if p.loin], ids=lambda p: p.id)
def test_every_declared_loin_is_valid_and_covers_every_ids_specification(pack):
    loin = pack_loin(pack)
    assert loin["objects"] and all(o["object"] and o["alphanumeric"] for o in loin["objects"])


def test_loin_rejects_an_unknown_source_key(tmp_path):
    pack = next(p for p in list_packs() if p.loin)
    bad = tmp_path / "loin.yaml"
    text = pack.loin.read_text(encoding="utf-8")
    bad.write_text(text.replace("gosexpertiza-qa-lod]", "nowhere]"))
    with pytest.raises(ValueError, match="nowhere"):
        pack_loin(replace(pack, loin=bad))


def test_loin_requires_every_geometry_facet(tmp_path):
    pack = next(p for p in list_packs() if p.loin)
    bad = tmp_path / "loin.yaml"
    text = pack.loin.read_text(encoding="utf-8")
    bad.write_text("\n".join(line for line in text.splitlines() if "appearance:" not in line))
    with pytest.raises(ValueError, match="appearance"):
        pack_loin(replace(pack, loin=bad))


def test_kz_loin_lists_annex_d_lod_per_object_and_rejects_an_empty_stage(tmp_path):
    pack = next(p for p in list_packs() if p.id == "kz-itz-template-buildings")
    rows = pack_loin(pack)["geometry"]["by_object"]
    room = next(r for r in rows if r["object"] == "Помещение")
    assert room["table"] == "Д.1" and "высота" in room["lod"]["РП/РД"]
    bad = tmp_path / "loin.yaml"
    text = pack.loin.read_text(encoding="utf-8")
    bad.write_text(text.replace('РП/РД: "Точная площадь, положение, высота"', "РП/РД:"))
    with pytest.raises(ValueError, match="by_object"):
        pack_loin(replace(pack, loin=bad))
