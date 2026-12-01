"""Synthetic IFC domain fixtures with stable GlobalIds for known-answer tests."""

import ifcopenshell
from ifcopenshell.api import (
    aggregate,
    classification,
    context,
    group,
    material,
    project,
    pset,
    root,
    spatial,
    structural,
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


def _reference_topology(
    ifc: ifcopenshell.file,
    target: ifcopenshell.entity_instance,
    item: ifcopenshell.entity_instance,
    reference: ifcopenshell.entity_instance,
    kind: str,
) -> None:
    topology = ifc.create_entity("IfcTopologyRepresentation", reference, "Reference", kind, [item])
    target.Representation = ifc.create_entity("IfcProductDefinitionShape", Representations=[topology])


def _portal_items(
    ifc: ifcopenshell.file, analysis: ifcopenshell.entity_instance
) -> tuple[ifcopenshell.entity_instance, ifcopenshell.entity_instance]:
    reference = context.add_context(ifc, context_type="Model")
    origin, joint, far_end = [
        ifc.create_entity("IfcCartesianPoint", xyz)
        for xyz in [(0.0, 0.0, 0.0), (0.0, 0.0, 3.0), (4.0, 0.0, 3.0)]
    ]
    analysis.OrientationOf2DPlane = ifc.create_entity(
        "IfcAxis2Placement3D",
        origin,
        ifc.create_entity("IfcDirection", (0.0, -1.0, 0.0)),
        ifc.create_entity("IfcDirection", (1.0, 0.0, 0.0)),
    )
    analysis.SharedPlacement = ifc.create_entity(
        "IfcLocalPlacement", RelativePlacement=reference.WorldCoordinateSystem
    )
    vertices = [ifc.create_entity("IfcVertexPoint", point) for point in (origin, joint, far_end)]
    leg, beam = [_root(ifc, "IfcStructuralCurveMember", name) for name in ("Portal leg", "Portal beam")]
    for member, start, end, axis, length in [
        (leg, vertices[0], vertices[1], (1.0, 0.0, 0.0), 3.0),
        (beam, vertices[1], vertices[2], (0.0, 0.0, 1.0), 4.0),
    ]:
        member.PredefinedType = "RIGID_JOINED_MEMBER"
        member.Axis = ifc.create_entity("IfcDirection", axis)
        _reference_topology(ifc, member, ifc.create_entity("IfcEdge", start, end), reference, "Edge")
        quantities = pset.add_qto(ifc, product=member, name="FixtureMemberQuantities")
        pset.edit_qto(ifc, qto=quantities, properties={"Length": length})
    base, knee, tip = [_root(ifc, "IfcStructuralPointConnection", name) for name in ("Base", "Knee", "Tip")]
    for node, vertex in zip((base, knee, tip), vertices, strict=True):
        _reference_topology(ifc, node, vertex, reference, "Vertex")
    for support in (base, tip):
        condition = structural.add_structural_boundary_condition(ifc, connection=support, name="Fixed")
        for i in range(1, len(condition)):
            condition[i] = ifc.create_entity("IfcBoolean", True)
    for member, node in ((leg, base), (leg, knee), (beam, knee), (beam, tip)):
        structural.add_structural_member_connection(
            ifc, relating_structural_member=member, related_structural_connection=node
        )
    items = [leg, beam, base, knee, tip]
    for item in items:
        item.ObjectPlacement = analysis.SharedPlacement
    structural.assign_structural_analysis_model(ifc, products=items, structural_analysis_model=analysis)
    physical_beam = _root(ifc, "IfcBeam", "Physical beam")
    structural.assign_product(ifc, relating_product=physical_beam, related_object=beam)
    steel = material.add_material(ifc, name="Steel")
    profile = ifc.create_entity("IfcCircleProfileDef", ProfileType="AREA", ProfileName="CHS", Radius=0.2)
    profiles = material.add_material_set(ifc, name="Beam section", set_type="IfcMaterialProfileSet")
    material.add_profile(ifc, profile_set=profiles, material=steel, profile=profile)
    material.assign_material(ifc, products=[beam], type="IfcMaterialProfileSet", material=profiles)
    return beam, tip


def structural_portal() -> ifcopenshell.file:
    ifc = _model("IFC4")
    force = unit.add_si_unit(ifc, unit_type="FORCEUNIT", prefix="KILO")
    metre = ifc.by_type("IfcSIUnit")[0]
    torque = unit.add_derived_unit(
        ifc, unit_type="TORQUEUNIT", userdefinedtype=None, attributes={force: 1, metre: 1}
    )
    unit.assign_unit(ifc, units=[force, torque])
    analysis = _root(ifc, "IfcStructuralAnalysisModel", "Portal analysis")
    analysis.PredefinedType = "IN_PLANE_LOADING_2D"
    beam, tip = _portal_items(ifc, analysis)
    case = structural.add_structural_load_case(
        ifc, name="LC1 Dead", action_type="PERMANENT_G", action_source="DEAD_LOAD_G"
    )
    case.GlobalId = stable_guid("LC1 Dead")
    case.Coefficient = 1.0
    force_load = ifc.create_entity("IfcStructuralLoadSingleForce", ForceZ=-10.0)
    action = structural.add_structural_activity(
        ifc, applied_load=force_load, structural_member=beam, ifc_class="IfcStructuralPointAction"
    )
    group.assign_group(ifc, products=[action], group=case)
    combination = _root(ifc, "IfcStructuralLoadGroup", "ULS 1.35·LC1")
    combination.PredefinedType = "LOAD_COMBINATION"
    combination.ActionType = "NOTDEFINED"
    combination.ActionSource = "NOTDEFINED"
    factor = _root(ifc, "IfcRelAssignsToGroupByFactor", "ULS factor")
    factor.RelatingGroup, factor.RelatedObjects, factor.Factor = combination, [case], 1.35
    analysis.LoadedBy = [case, combination]
    results = _root(ifc, "IfcStructuralResultGroup", "LC1 results")
    results.TheoryType, results.ResultForLoadGroup, results.IsLinear = "FIRST_ORDER_THEORY", case, True
    support_load = ifc.create_entity(
        "IfcStructuralLoadSingleForce", ForceX=-2.5, ForceY=0.0, ForceZ=6.25, MomentY=3.75
    )
    reaction = structural.add_structural_activity(
        ifc, applied_load=support_load, structural_member=tip, ifc_class="IfcStructuralPointReaction"
    )
    group.assign_group(ifc, products=[reaction], group=results)
    analysis.HasResults = [results]
    return ifc
