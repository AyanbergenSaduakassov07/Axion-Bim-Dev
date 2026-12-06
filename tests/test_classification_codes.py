"""G-15 known answers: Uniclass 2015 and OmniClass code format; other systems are not judged."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell.api
import pytest

from axiom.rules.classification_codes import run_classification_codes


def _model(path: Path, system: str, codes: list[str]) -> Path:
    f = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="P")
    source = ifcopenshell.api.classification.add_classification(f, classification=system)
    for code in codes:
        wall = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name=code)
        ifcopenshell.api.classification.add_reference(
            f, products=[wall], identification=code, name=code, classification=source
        )
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcSlab", name="Unclassified")
    f.write(str(path))
    return path


@pytest.mark.parametrize(
    ("system", "codes", "counts"),
    [
        ("Uniclass 2015", ["Ss_25_10_30", "Pr_20_93_52_14", "EF_25_10"], {"pass": 3, "not_applicable": 1}),
        (
            "Uniclass",
            ["Ss-25-10", "ss_25_10", "Ss_2510", "Ss_25_10_30_35_40"],
            {"warning": 4, "not_applicable": 1},
        ),
        ("OmniClass Table 23", ["23-13 11 11", "21-02 10"], {"pass": 2, "not_applicable": 1}),
        ("OmniClass", ["23.13.11", "50-10 10"], {"warning": 2, "not_applicable": 1}),
        ("КСИ", ["anything"], {"not_applicable": 2}),
    ],
)
def test_code_format(tmp_path: Path, system: str, codes: list[str], counts: dict) -> None:
    out = run_classification_codes(_model(tmp_path / "c.ifc", system, codes), model_id=1)
    assert out.counts["CLS-002"] == counts
    assert len(out.findings) == counts.get("warning", 0)
    assert all(f.rule_id == "CLS-002" for f in out.findings)


@pytest.mark.parametrize("has_cache", [True, False])
def test_uniclass_dictionary_lookup(tmp_path: Path, has_cache: bool) -> None:
    uri = "https://identifier.buildingsmart.org/uri/nbs/uniclass2015/1"
    fetched_at = "2026-12-06T12:00:00+00:00"
    cache_dir = tmp_path / "bsdd"
    if has_cache:
        cache_dir.mkdir()
        (cache_dir / "uniclass.json").write_text(
            json.dumps({"dictionary_uri": uri, "fetched_at": fetched_at, "codes": ["Ss_25_10_30"]})
        )
    path = _model(tmp_path / "c.ifc", "Uniclass 2015", ["Ss_25_10_30", "Ss_99_99", "invalid"])
    out = run_classification_codes(path, model_id=1, cache_dir=cache_dir)
    assert out.counts["CLS-003"] == (
        {"pass": 1, "warning": 1, "not_applicable": 2} if has_cache else {"not_applicable": 4}
    )
    warnings = [f for f in out.findings if f.rule_id == "CLS-003"]
    if has_cache:
        (warning,) = warnings
        assert warning.actual == "Ss_99_99"
        assert f"not in {uri} as of {fetched_at}" in warning.message
    else:
        assert not warnings


def test_omniclass_cache_matches_by_name(tmp_path: Path) -> None:
    (tmp_path / "table-23.json").write_text(
        json.dumps(
            {
                "dictionary_uri": "urn:csi:table-23",
                "name": "OmniClass Table 23",
                "fetched_at": "2026-12-06T12:00:00+00:00",
                "codes": ["23-13 11 11"],
            }
        )
    )
    path = _model(tmp_path / "c.ifc", "OMNICLASS", ["23-13 11 11"])
    out = run_classification_codes(path, model_id=1, cache_dir=tmp_path)
    assert out.counts["CLS-003"] == {"pass": 1, "not_applicable": 1}
