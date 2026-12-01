"""Synthetic IFC domain fixtures with stable GlobalIds for known-answer tests."""

import ifcopenshell
from ifcopenshell.api import (
    aggregate,
    classification,
    material,
    project,
    pset,
    root,
    spatial,
    system,
    unit,
)
from ifcopenshell.api import (
    type as ifc_type,
)

from tests.fixtures.factory import stable_guid


def _root(ifc: ifcopenshell.file, ifc_class: str, name: str) -> ifcopenshell.entity_instance:
    entity = root.create_entity(ifc, ifc_class=ifc_class, name=name)
    entity.GlobalId = stable_guid(name)
    return entity


def _model(version: str) -> ifcopenshell.file:
    ifc = project.create_file(version=version)
    _root(ifc, "IfcProject", "Domains")
    unit.assign_unit(ifc, units=[unit.add_si_unit(ifc, unit_type="LENGTHUNIT")])
    return ifc


def _duct_properties(
    ifc: ifcopenshell.file, duct: ifcopenshell.entity_instance, duct_type: ifcopenshell.entity_instance
) -> None:
    for element, finish, length in [(duct_type, "Bare", 3.0), (duct, "Painted", 2.5)]:
        properties = pset.add_pset(ifc, product=element, name="DuctProperties")
        pset.edit_pset(ifc, pset=properties, properties={"Finish": finish})
        quantities = pset.add_qto(ifc, product=element, name="Qto_DuctSegmentBaseQuantities")
        pset.edit_qto(ifc, qto=quantities, properties={"Length": length})
    scheme = classification.add_classification(ifc, classification="Fixture classification")
    classification.add_reference(
        ifc, products=[duct_type], identification="D-01", name="Ducts", classification=scheme
    )


def _duct_materials(
    ifc: ifcopenshell.file, duct: ifcopenshell.entity_instance, duct_type: ifcopenshell.entity_instance
) -> None:
    steel = material.add_material(ifc, name="Steel")
    layers = material.add_material_set(ifc, name="Duct layers", set_type="IfcMaterialLayerSet")
    layer = material.add_layer(ifc, layer_set=layers, material=steel)
    layer.LayerThickness = 0.002
    material.assign_material(ifc, products=[duct_type], type="IfcMaterialLayerSet", material=layers)

    profiles = material.add_material_set(ifc, name="Duct profiles", set_type="IfcMaterialProfileSet")
    section = ifc.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=0.2)
    material.add_profile(ifc, profile_set=profiles, material=steel, profile=section)
    material.assign_material(ifc, products=[duct], type="IfcMaterialProfileSet", material=profiles)


def duct_system() -> ifcopenshell.file:
    ifc = _model("IFC4")
    floor = _root(ifc, "IfcBuildingStorey", "Level 01")
    assembly = _root(ifc, "IfcElementAssembly", "Duct assembly")
    spatial.assign_container(ifc, products=[assembly], relating_structure=floor)
    ducts = [_root(ifc, "IfcDuctSegment", f"Duct {i}") for i in (1, 2, 3)]
    aggregate.assign_object(ifc, products=ducts, relating_object=assembly)
    duct_type = _root(ifc, "IfcDuctSegmentType", "Duct type")
    ifc_type.assign_type(ifc, related_objects=ducts[:2], relating_type=duct_type)
    _duct_properties(ifc, ducts[0], duct_type)
    _duct_materials(ifc, ducts[1], duct_type)
    supply = _root(ifc, "IfcDistributionSystem", "Supply air")
    supply.PredefinedType = "VENTILATION"
    system.assign_system(ifc, products=ducts, system=supply)
    source = system.add_port(ifc, element=ducts[0])
    source.GlobalId = stable_guid("Supply outlet")
    sink = _root(ifc, "IfcDistributionPort", "Supply inlet")
    root_relation = _root(ifc, "IfcRelConnectsPortToElement", "Legacy port attachment")
    root_relation.RelatingPort, root_relation.RelatedElement = sink, ducts[1]
    system.connect_port(ifc, port1=source, port2=sink, direction="SOURCE")
    return ifc


def borehole() -> ifcopenshell.file:
    ifc = _model("IFC4X3")
    well = _root(ifc, "IfcBorehole", "BH-01")
    rock = _root(ifc, "IfcGeotechnicalStratum", "Rock")
    clay = _root(ifc, "IfcGeotechnicalStratum", "Clay")
    aggregate.assign_object(ifc, products=[rock, clay], relating_object=well)
    borehole_pset = pset.add_pset(ifc, product=well, name="Pset_BoreholeCommon")
    pset.edit_pset(ifc, pset=borehole_pset, properties={"GroundwaterDepth": 1.5})
    for stratum, top, bottom in [(rock, 96.0, 90.0), (clay, 100.0, 96.0)]:
        levels = pset.add_pset(ifc, product=stratum, name="SurveyLevels")
        pset.edit_pset(ifc, pset=levels, properties={"TopLevel": top, "BottomLevel": bottom})
    _root(ifc, "IfcGeomodel", "Site geology")
    _root(ifc, "IfcGeoslice", "Section A")
    return ifc
