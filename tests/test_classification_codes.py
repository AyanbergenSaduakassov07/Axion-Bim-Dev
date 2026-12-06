"""G-15 known answers: Uniclass 2015 and OmniClass code format; other systems are not judged."""

from __future__ import annotations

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
