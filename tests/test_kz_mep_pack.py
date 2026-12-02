"""KZ ИТЗ ИС pack (СП РК 1.02-114 Прил. Е, табл. Е.3–Е.6): known answers on a small IFC4 MEP model."""

from pathlib import Path

import ifcopenshell.api
import pytest

from axiom.ids import run_ids

MEP_IDS = Path(__file__).resolve().parents[1] / "standards" / "kz-mep" / "itz-template-mep.ids"


def _api(f, usecase: str, **kw):
    return ifcopenshell.api.run(usecase, f, **kw)


def _mep_model(path: Path) -> Path:
    f = _api(None, "project.create_file", version="IFC4")
    _api(f, "root.create_entity", ifc_class="IfcProject", name="P")
    system = _api(f, "system.add_system", ifc_class="IfcDistributionSystem")
    system.Name = "В1 Водопровод хозяйственно-питьевой"
    steel = _api(f, "material.add_material", name="Сталь ст20")

    pipe_type = _api(f, "root.create_entity", ifc_class="IfcPipeSegmentType", name="Труба 57х3,5")
    pset = _api(f, "pset.add_pset", product=pipe_type, name="Pset_PipeSegmentTypeCommon")
    _api(f, "pset.edit_pset", pset=pset, properties={"NominalDiameter": 50.0, "WorkingPressure": 1.6e6})
    full = _api(f, "root.create_entity", ifc_class="IfcPipeSegment", name="P-full")
    _api(f, "type.assign_type", related_objects=[full], relating_type=pipe_type)
    _api(f, "material.assign_material", products=[full], material=steel)
    _api(f, "system.assign_system", products=[full], system=system)
    _api(f, "root.create_entity", ifc_class="IfcPipeSegment", name="P-bare")  # no material, system, psets

    lit = _api(f, "root.create_entity", ifc_class="IfcLightFixture", name="L-ip")
    pset = _api(f, "pset.add_pset", product=lit, name="Pset_ElectricalDeviceCommon")
    _api(f, "pset.edit_pset", pset=pset, properties={"IP_Code": "IP40"})
    _api(f, "root.create_entity", ifc_class="IfcLightFixture", name="L-noip")
    f.write(str(path))
    return path


def _failed(out, rule_id: str) -> list[str]:
    return sorted({f.element_name for f in out.findings if f.rule_id == rule_id and f.status == "fail"})


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    return run_ids(_mep_model(tmp_path_factory.mktemp("mep") / "mep.ifc"), MEP_IDS, model_id=1)


def test_pipe_with_name_material_system_dn_pressure_passes_bare_pipe_fails(out):
    assert _failed(out, "IDS:KZ-VK-PIPE") == ["P-bare"]
    keys = (f.issue_key.split("/", 1)[1] for f in out.findings if f.element_name == "P-bare")
    bare = sorted(k.split(".{")[0] for k in keys)  # drop the partOf enumeration suffix
    assert bare == [
        "material/any",
        "partof/IFCRELASSIGNSTOGROUP",
        "property/Pset_PipeSegmentTypeCommon.NominalDiameter",
        "property/Pset_PipeSegmentTypeCommon.WorkingPressure",
    ]
    assert out.counts["IDS:KZ-VK-PIPE"] == {"pass": 6, "fail": 4}  # P-full 5 requirements + P-bare name


def test_light_fixture_needs_ip_code(out):
    assert _failed(out, "IDS:KZ-EL-LIGHT") == ["L-noip"]


def test_named_distribution_system_passes_and_absent_classes_do_not_fail(out):
    assert _failed(out, "IDS:KZ-IS-SYS") == []
    assert out.counts["IDS:KZ-IS-SYS"] == {"pass": 1}
    for rule in ("IDS:KZ-OV-DUCT", "IDS:KZ-EL-CABLE", "IDS:KZ-IS-2X3"):
        assert out.counts[rule] == {"not_applicable": 1}
