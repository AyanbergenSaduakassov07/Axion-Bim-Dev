from pathlib import Path

import ifcopenshell
import ifcopenshell.util.pset
import pytest

from axiom.ids import ids_version_mismatch, load_ids, run_ids

EXAMPLES = sorted((Path(__file__).parent.parent / "examples" / "ids").glob("*.ids"))
STRUCTURAL = Path(__file__).parent.parent / "examples" / "ids" / "structural-basic.ids"
ALL_VERSIONS = {"IFC2X3", "IFC4", "IFC4X3_ADD2"}


def _ids_for(tmp_path: Path, version: str) -> Path:
    text = STRUCTURAL.read_text(encoding="utf-8")
    text = text.replace('ifcVersion="IFC2X3 IFC4 IFC4X3_ADD2"', f'ifcVersion="{version}"')
    out = tmp_path / "v.ids"
    out.write_text(text, encoding="utf-8")
    return out


def test_all_specs_for_other_version_explain_the_mismatch(tmp_path):
    model = tmp_path / "old.ifc"
    ifcopenshell.file(schema="IFC2X3").write(str(model))
    reason = ids_version_mismatch(model, _ids_for(tmp_path, "IFC4"))
    assert reason == "IDS targets IFC4; model is IFC2X3 — no requirement was checked"


def test_no_mismatch_when_the_model_version_is_declared(ifc_path, tmp_path):
    assert ids_version_mismatch(ifc_path("clean"), STRUCTURAL) is None


def test_mismatch_leaves_specs_not_applicable_with_reason(ifc_path, tmp_path):
    out = run_ids(ifc_path("clean"), _ids_for(tmp_path, "IFC2X3"), model_id=1)
    assert all(c == {"not_applicable": 1} for c in out.counts.values())
    assert ids_version_mismatch(ifc_path("clean"), _ids_for(tmp_path, "IFC2X3")) == (
        "IDS targets IFC2X3; model is IFC4 — no requirement was checked"
    )


@pytest.mark.parametrize("ids_path", EXAMPLES, ids=lambda p: p.name)
def test_example_ids_declare_every_version_and_properties_exist_in_each(ids_path):
    for spec in load_ids(ids_path).specifications:
        assert set(spec.ifcVersion) == ALL_VERSIONS, spec.identifier
        for version in spec.ifcVersion:
            templates = ifcopenshell.util.pset.PsetQto(version.replace("IFC4X3_ADD2", "IFC4X3"))
            for req in spec.requirements:
                if type(req).__name__ != "Property":
                    continue
                pset = templates.get_by_name(req.propertySet)
                assert pset, f"{spec.identifier}: {req.propertySet} missing in {version}"
                names = {t.Name for t in pset.HasPropertyTemplates}
                assert req.baseName in names, f"{spec.identifier}: {req.baseName} not in {version}"


def test_example_wall_spec_covers_standard_case():
    wall = next(s for s in load_ids(STRUCTURAL).specifications if s.identifier == "STR-WALL")
    assert set(wall.applicability[0].name.options["enumeration"]) == {"IFCWALL", "IFCWALLSTANDARDCASE"}
