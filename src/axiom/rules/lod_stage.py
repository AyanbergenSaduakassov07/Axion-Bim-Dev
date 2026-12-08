"""Advisory IFC checks for the РП/РД stage, СП РК 1.02-114-2018, Annex Д, table Д.1."""

from __future__ import annotations

from math import isfinite
from pathlib import Path

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_material, get_predefined_type, get_pset

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import PASS
from axiom.rules.engine import AuditOutput, CheckResult, Rule, RuleMeta, Scope
from axiom.rules.openings import run_element_rules
from axiom.rules.provenance import RuleSource

SPACE_QTO = "Qto_SpaceBaseQuantities"
HEIGHT_NAMES = ("Height", "FinishCeilingHeight")
AREA_NAMES = ("NetFloorArea", "GrossFloorArea")
# Д.1 Пол, Потолок, Кровля at РП/РД: состав и материалы, толщина
LAYERED_COVERINGS = ("CEILING", "FLOORING", "ROOFING")
SOURCE = RuleSource(
    kind="project_rule",
    reference="sp-rk-1.02-114-2018",
    edition="2018",
    clause="Прил. Д, табл. Д.1, РП/РД",
    uri="https://new-shop.ksm.kz/media/egfntd/ntdgo/SP_RK_1.02-114-2018.pdf",
)


def _positive(value: float | None) -> bool:
    return value is not None and isfinite(value) and value > 0


def _space_height(space: entity_instance) -> CheckResult:
    for name in HEIGHT_NAMES:
        quantity = get_pset(space, SPACE_QTO, name, qtos_only=True, should_inherit=False, verbose=True)
        if quantity and quantity["class"] == "IfcQuantityLength" and _positive(quantity["value"]):
            return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "lod:space_height",
        f"{SPACE_QTO} with a positive IfcQuantityLength named Height or FinishCeilingHeight",
        f"{SPACE_QTO}.Height and {SPACE_QTO}.FinishCeilingHeight are missing or invalid",
        "Record the room height as a positive length quantity.",
    )


def _space_area(space: entity_instance) -> CheckResult:
    for name in AREA_NAMES:
        quantity = get_pset(space, SPACE_QTO, name, qtos_only=True, should_inherit=False, verbose=True)
        if quantity and quantity["class"] == "IfcQuantityArea" and _positive(quantity["value"]):
            return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "lod:space_area",
        f"{SPACE_QTO} with a positive IfcQuantityArea named NetFloorArea or GrossFloorArea",
        f"{SPACE_QTO}.NetFloorArea and {SPACE_QTO}.GrossFloorArea are missing or invalid",
        "Record the exact room area as a positive area quantity.",
    )


def _layers(element: entity_instance, code: str, assembly: str) -> CheckResult:
    material = get_material(element, should_skip_usage=True)
    layers = material.MaterialLayers if material and material.is_a("IfcMaterialLayerSet") else ()
    if not layers:
        actual = f"{material.is_a()} without material layers" if material else "no associated material"
    else:
        for index, layer in enumerate(layers, start=1):
            if layer.Material is None:
                actual = f"layer {index} has no Material"
                break
            if not _positive(layer.LayerThickness):
                actual = f"layer {index} has invalid LayerThickness ({layer.LayerThickness})"
                break
        else:
            return PASS
    return CheckResult(
        CheckStatus.FAIL,
        code,
        "IfcMaterialLayerSet or IfcMaterialLayerSetUsage with Material and positive LayerThickness per layer",
        actual,
        f"Record the {assembly} with a material and thickness for each layer.",
    )


def _wall_layers(wall: entity_instance) -> CheckResult:
    return _layers(wall, "lod:wall_layers", "wall assembly")


def _build_up_layers(element: entity_instance) -> CheckResult:
    if element.is_a("IfcCovering") and get_predefined_type(element) not in LAYERED_COVERINGS:
        return CheckResult(CheckStatus.NOT_APPLICABLE, "lod:covering_type")
    return _layers(element, "lod:build_up_layers", "floor, roof or ceiling build-up")


LOD_RULES = (
    Rule(
        RuleMeta(
            "LOD-001",
            "1",
            "Space has a height quantity",
            category=Category.QUANTITY,
            severity=Severity.LOW,
            dimension=Category.QUANTITY,
            scope=Scope.ELEMENT,
            applies_to=("IfcSpace",),
            description="Advisory check for a positive room height quantity at РП/РД.",
            source=SOURCE,
            required_inputs=(f"{SPACE_QTO}.Height or {SPACE_QTO}.FinishCeilingHeight",),
        ),
        _space_height,
    ),
    Rule(
        RuleMeta(
            "LOD-002",
            "1",
            "Wall layers have materials and thicknesses",
            category=Category.MATERIAL,
            severity=Severity.LOW,
            dimension=Category.MATERIAL,
            scope=Scope.ELEMENT,
            applies_to=("IfcWall",),  # includes IfcWallStandardCase where declared by the schema
            description="Advisory check for wall layer materials and thicknesses at РП/РД.",
            source=SOURCE,
            required_inputs=("IfcMaterialLayer.Material", "IfcMaterialLayer.LayerThickness"),
        ),
        _wall_layers,
    ),
    Rule(
        RuleMeta(
            "LOD-003",
            "1",
            "Space has an area quantity",
            category=Category.QUANTITY,
            severity=Severity.LOW,
            dimension=Category.QUANTITY,
            scope=Scope.ELEMENT,
            applies_to=("IfcSpace",),
            description="Advisory check for an exact room area quantity at РП/РД.",
            source=SOURCE,
            required_inputs=(f"{SPACE_QTO}.NetFloorArea or {SPACE_QTO}.GrossFloorArea",),
        ),
        _space_area,
    ),
    Rule(
        RuleMeta(
            "LOD-004",
            "1",
            "Floor, roof and ceiling layers have materials and thicknesses",
            category=Category.MATERIAL,
            severity=Severity.LOW,
            dimension=Category.MATERIAL,
            scope=Scope.ELEMENT,
            applies_to=("IfcSlab", "IfcCovering"),  # coverings only when CEILING, FLOORING or ROOFING
            description="Advisory check for floor, roof and ceiling layer materials and thicknesses at РП/РД.",
            source=SOURCE,
            required_inputs=("IfcMaterialLayer.Material", "IfcMaterialLayer.LayerThickness"),
        ),
        _build_up_layers,
    ),
)


def run_lod_stage(ifc_path: Path, model_id: int) -> AuditOutput:
    return run_element_rules(LOD_RULES, ifc_path, model_id)
