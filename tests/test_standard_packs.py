"""Standards packs: every IDS loads, every specification has provenance, every property exists in IFC."""

from pathlib import Path

import ifcopenshell.util.pset
import pytest
import yaml

from axiom.ids import load_ids

PACKS = Path(__file__).resolve().parents[1] / "standards"
IDS_FILES = sorted(PACKS.rglob("*.ids"))


def _sources(ids_path: Path) -> dict:
    return yaml.safe_load((ids_path.parent / "sources.yaml").read_text(encoding="utf-8"))


def test_packs_exist():
    assert IDS_FILES


@pytest.mark.parametrize("ids_path", IDS_FILES, ids=lambda p: p.name)
def test_every_specification_has_provenance(ids_path):
    src = _sources(ids_path)
    for spec in load_ids(ids_path).specifications:
        entry = src["specifications"][spec.identifier]
        assert entry["definition"] in src["sources"]
        assert entry["requirement"] in {"verified", "customer_choice", "pending_source"}
        if entry["requirement"] == "verified":
            assert entry.get("clause"), f"{spec.identifier}: verified needs a clause number"


@pytest.mark.parametrize("ids_path", IDS_FILES, ids=lambda p: p.name)
def test_properties_are_defined_in_every_declared_ifc_version(ids_path):
    for spec in load_ids(ids_path).specifications:
        for version in spec.ifcVersion:
            # ifcopenshell names the IDS schema IFC4X3_ADD2 as IFC4X3
            templates = ifcopenshell.util.pset.PsetQto(version.replace("IFC4X3_ADD2", "IFC4X3"))
            for req in spec.requirements:
                if type(req).__name__ != "Property":
                    continue
                pset = templates.get_by_name(req.propertySet)
                assert pset, f"{spec.identifier}: {req.propertySet} missing in {version}"
                prop = {t.Name: t.PrimaryMeasureType for t in pset.HasPropertyTemplates}
                assert prop.get(req.baseName, "").upper() == req.dataType, (
                    f"{spec.identifier}: {req.propertySet}.{req.baseName} {req.dataType} not in {version}"
                )
