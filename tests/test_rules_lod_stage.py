"""G-13 known answers for the working-stage LOD checks."""

from dataclasses import replace
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.api.root
import pytest

from axiom.repo.db import get_engine, migrate
from axiom.rules.lod_stage import run_lod_stage
from axiom.services import audits, gate, projects, revisions, standards
from tests.fixtures.factory import CLEAN, build, stable_guid

SPACE_HEIGHT = "LOD-001"
WALL_LAYERS = "LOD-002"
SPACE_AREA = "LOD-003"
BUILD_UP_LAYERS = "LOD-004"


@pytest.mark.parametrize(
    ("quantity", "ifc_class", "value", "status"),
    [
        ("Height", "IfcQuantityLength", 3.0, "pass"),
        ("FinishCeilingHeight", "IfcQuantityLength", 2.7, "pass"),
        ("Height", "IfcQuantityLength", 0.0, "fail"),
        ("Height", "IfcQuantityLength", -1.0, "fail"),
        ("Height", "IfcQuantityArea", 3.0, "fail"),
        (None, None, None, "fail"),
    ],
)
def test_space_height_requires_positive_length_quantity(
    tmp_path: Path, quantity: str | None, ifc_class: str | None, value: float | None, status: str
) -> None:
    model = build(CLEAN)
    space = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name="Room")
    pset = ifcopenshell.api.pset.add_pset(model, product=space, name="Pset_SpaceCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Height": 3.0})
    if quantity is not None:
        qto = ifcopenshell.api.pset.add_qto(model, product=space, name="Qto_SpaceBaseQuantities")
        qto.Quantities = [model.create_entity(ifc_class, quantity, None, None, value)]
    path = tmp_path / "space.ifc"
    model.write(str(path))

    out = run_lod_stage(path, model_id=1)
    assert out.counts[SPACE_HEIGHT] == {status: 1}
    failures = [f for f in out.findings if f.rule_id == SPACE_HEIGHT]
    if status == "pass":
        assert not failures
    else:
        (finding,) = failures
        assert "Qto_SpaceBaseQuantities" in finding.expected
        assert "Height" in finding.actual


def _associate_material(
    model: ifcopenshell.file, product: ifcopenshell.entity_instance, material: ifcopenshell.entity_instance
) -> None:
    model.create_entity(
        "IfcRelAssociatesMaterial",
        GlobalId=stable_guid(f"material-{product.Name}"),
        RelatedObjects=[product],
        RelatingMaterial=material,
    )


def test_wall_layers_require_material_and_thickness_on_every_layer(tmp_path: Path) -> None:
    model = build(CLEAN)
    walls = {wall.Name: wall for wall in model.by_type("IfcWall")}
    concrete = model.create_entity("IfcMaterial", Name="Concrete")
    core = model.create_entity("IfcMaterialLayer", Material=concrete, LayerThickness=0.2)
    valid = model.create_entity("IfcMaterialLayerSet", MaterialLayers=[core])
    usage = model.create_entity(
        "IfcMaterialLayerSetUsage",
        ForLayerSet=valid,
        LayerSetDirection="AXIS2",
        DirectionSense="POSITIVE",
        OffsetFromReferenceLine=0.0,
    )
    wall_type = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="Wall type")
    model.create_entity(
        "IfcRelDefinesByType",
        GlobalId=stable_guid("wall-typing"),
        RelatedObjects=[walls["W3"]],
        RelatingType=wall_type,
    )
    standard_case = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallStandardCase", name="W7")
    for product, material in (
        (walls["W1"], valid),
        (walls["W2"], usage),
        (wall_type, valid),
        (walls["W4"], concrete),
        (standard_case, valid),
    ):
        _associate_material(model, product, material)
    for wall_name, material, thickness in (("W5", None, 0.02), ("W6", concrete, 0.0)):
        layer = model.create_entity("IfcMaterialLayer", Material=material, LayerThickness=thickness)
        invalid = model.create_entity("IfcMaterialLayerSet", MaterialLayers=[core, layer])
        _associate_material(model, walls[wall_name], invalid)
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name="W8")
    path = tmp_path / "walls.ifc"
    model.write(str(path))

    out = run_lod_stage(path, model_id=1)
    assert out.counts[WALL_LAYERS] == {"pass": 4, "fail": 4}
    failures = {f.element_name: f.actual for f in out.findings if f.rule_id == WALL_LAYERS}
    assert failures.keys() == {"W4", "W5", "W6", "W8"}
    assert "IfcMaterial" in failures["W4"]
    assert "Material" in failures["W5"]
    assert "LayerThickness" in failures["W6"]


@pytest.mark.parametrize(
    ("quantity", "ifc_class", "value", "status"),
    [
        ("NetFloorArea", "IfcQuantityArea", 18.5, "pass"),
        ("GrossFloorArea", "IfcQuantityArea", 20.0, "pass"),
        ("NetFloorArea", "IfcQuantityArea", 0.0, "fail"),
        ("NetFloorArea", "IfcQuantityLength", 18.5, "fail"),
        (None, None, None, "fail"),
    ],
)
def test_space_area_requires_positive_area_quantity(
    tmp_path: Path, quantity: str | None, ifc_class: str | None, value: float | None, status: str
) -> None:
    model = build(CLEAN)
    space = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name="Room")
    if quantity is not None:
        qto = ifcopenshell.api.pset.add_qto(model, product=space, name="Qto_SpaceBaseQuantities")
        qto.Quantities = [model.create_entity(ifc_class, quantity, None, None, value)]
    path = tmp_path / "space.ifc"
    model.write(str(path))

    out = run_lod_stage(path, model_id=1)
    assert out.counts[SPACE_AREA] == {status: 1}
    failures = [f for f in out.findings if f.rule_id == SPACE_AREA]
    assert bool(failures) == (status == "fail")


def test_build_up_layers_cover_slabs_and_layered_coverings(tmp_path: Path) -> None:
    model = build(CLEAN)
    for slab in model.by_type("IfcSlab"):  # factory slabs carry a single IfcMaterial
        model.remove(slab)
    concrete = model.create_entity("IfcMaterial", Name="Concrete")
    layer = model.create_entity("IfcMaterialLayer", Material=concrete, LayerThickness=0.2)
    layered = model.create_entity("IfcMaterialLayerSet", MaterialLayers=[layer])
    thin = model.create_entity("IfcMaterialLayer", Material=concrete, LayerThickness=0.0)
    broken = model.create_entity("IfcMaterialLayerSet", MaterialLayers=[thin])
    cases = (
        ("IfcSlab", "Floor ok", None, layered),
        ("IfcSlab", "Roof bad", None, broken),
        ("IfcCovering", "Ceiling ok", "CEILING", layered),
        ("IfcCovering", "Flooring bare", "FLOORING", concrete),
        ("IfcCovering", "Cladding", "CLADDING", None),
    )
    for ifc_class, name, predefined, material in cases:
        element = ifcopenshell.api.root.create_entity(
            model, ifc_class=ifc_class, name=name, predefined_type=predefined
        )
        if material is not None:
            _associate_material(model, element, material)
    path = tmp_path / "build-up.ifc"
    model.write(str(path))

    out = run_lod_stage(path, model_id=1)
    assert out.counts[BUILD_UP_LAYERS] == {"pass": 2, "fail": 2, "not_applicable": 1}
    failures = {f.element_name: f.actual for f in out.findings if f.rule_id == BUILD_UP_LAYERS}
    assert failures.keys() == {"Roof bad", "Flooring bare"}
    assert "LayerThickness" in failures["Roof bad"]
    assert "IfcMaterial" in failures["Flooring bare"]


def test_lod_requires_working_stage_and_kz_building_pack(tmp_path: Path) -> None:
    model = build(CLEAN)
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcSpace", name="Room")
    path = tmp_path / "model.ifc"
    model.write(str(path))
    engine = get_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    migrate(engine)
    project_id = projects.create_project(engine, "Test")
    model_id = projects.create_model(engine, project_id, "Architecture")
    standards.set_selection(engine, project_id, "KZ", "building")
    files = tmp_path / "files"
    revision = revisions.ingest(engine, model_id, path, files_dir=files).revision_id

    gate.set_stage(engine, revision, "design")
    design = audits.run_audit(engine, revision, files_dir=files)
    gate.set_stage(engine, revision, "working")
    working = audits.run_audit(engine, revision, files_dir=files)
    no_pack = audits.run_audit(engine, revision, files_dir=files, packs=[])

    lod_ids = {SPACE_HEIGHT, WALL_LAYERS, SPACE_AREA, BUILD_UP_LAYERS}
    assert not (lod_ids & design.counts.keys())
    assert not (lod_ids & no_pack.counts.keys())
    assert working.reproducibility["packs"] == design.reproducibility["packs"]
    assert working.counts[SPACE_HEIGHT] == {"fail": 1}
    assert working.counts[WALL_LAYERS] == {"fail": len(model.by_type("IfcWall"))}
    assert working.counts[SPACE_AREA] == {"fail": 1}
    assert working.counts[BUILD_UP_LAYERS] == {"fail": len(model.by_type("IfcSlab"))}
    assert {f.rule_id for f in working.findings} >= lod_ids
    assert replace(working.mhi, blocked=design.mhi.blocked, blocking=design.mhi.blocking) == design.mhi
    lod_keys = {f.identity_key for f in working.findings if f.rule_id in lod_ids}
    assert lod_keys.isdisjoint(working.mhi.blocking)
    assert working.completeness == design.completeness
