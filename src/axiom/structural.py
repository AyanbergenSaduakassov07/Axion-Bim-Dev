"""Read structural analysis data in IFC source coordinates and units."""

from collections.abc import Iterator
from pathlib import Path
from typing import NotRequired

import ifcopenshell
from ifcopenshell import ifcopenshell_wrapper
from ifcopenshell.util import unit
from sqlalchemy import Engine
from typing_extensions import TypedDict

from axiom.inspect import (
    Entity,
    EntityData,
    EntityRef,
    Inspection,
    Material,
    _in_step_order,
    _material,
    _ref,
    _value,
    inspect_element,
)
from axiom.jobs import isolated
from axiom.services import browse

Coordinates = list[float]
Units = dict[str, str | None]


class Orientation(TypedDict):
    origin: Coordinates | None
    axis: Coordinates | None
    ref_direction: Coordinates | None


class Component(TypedDict):
    value: float | bool | None
    unit: str | None


class NamedEntity(EntityRef):
    name: str | None


class Member(NamedEntity):
    end_nodes: list[Coordinates | None] | None
    connections: list[EntityRef]
    length: Component | None
    profile: list[EntityData] | None
    material: Material | None
    physical_element: EntityRef | None


class PointConnection(NamedEntity):
    coordinates: Coordinates | None
    boundary_conditions: dict[str, Component] | None


class CaseFactor(TypedDict):
    case: EntityRef
    factor: float | None


class LoadGroup(NamedEntity):
    predefined_type: str | None
    action_type: str | None
    action_source: str | None
    coefficient: float | None
    cases: list[CaseFactor]


class AppliedLoad(NamedEntity):
    components: dict[str, Component]
    values: NotRequired[list["AppliedLoad"] | None]
    locations: NotRequired[list[Coordinates] | None]
    location_unit: NotRequired[str | None]


class Activity(NamedEntity):
    target: EntityRef | None
    global_or_local: str | None
    applied_load: AppliedLoad | None


class Load(Activity):
    load_group: EntityRef | None


class ResultGroup(NamedEntity):
    load_group: EntityRef | None
    reactions: list[Activity]


class Model(NamedEntity):
    predefined_type: str | None
    orientation: Orientation | None
    length_unit: str | None
    members: list[Member]
    connections: list[PointConnection]
    load_groups: list[LoadGroup]
    loads: list[Load]
    results: list[ResultGroup]


class Analysis(TypedDict):
    models: list[Model]


class MemberReaction(Activity):
    result_group: NamedEntity
    load_group: EntityRef | None


class MemberResults(Member):
    reactions: list[MemberReaction]


class StructuralInspection(Inspection):
    structural: list[MemberResults]


def _named(entity: Entity) -> NamedEntity:
    return {**_ref(entity), "name": entity.Name}


def _unit_symbol(entity: Entity | None) -> str | None:
    if entity is None:
        return None
    if entity.is_a("IfcDerivedUnit"):
        if not entity.Elements or any(
            part is None or part.Unit is None or part.Exponent is None or not part.Unit.Name
            for part in entity.Elements
        ):
            return None
    elif not getattr(entity, "Name", None):
        return None
    symbol = unit.get_unit_symbol(entity)
    return (
        (getattr(entity, "Name", None) or getattr(entity, "UserDefinedType", None))
        if "?" in symbol
        else symbol
    )


def _units(ifc: ifcopenshell.file) -> Units:
    projects = ifc.by_type("IfcProject")
    assignment = projects[0].UnitsInContext if projects else None
    return {
        entry.UnitType: _unit_symbol(entry)
        for entry in (assignment.Units or () if assignment else ())
        if entry is not None and getattr(entry, "UnitType", None)
    }


def _components(
    entity: Entity, units: Units, schema: ifcopenshell_wrapper.schema_definition
) -> dict[str, Component]:
    attributes = schema.declaration_by_name(entity.is_a()).all_attributes()
    result: dict[str, Component] = {}
    for attr in attributes[1:]:  # The first attribute is Name.
        name = attr.name()
        value = getattr(entity, name)
        declared_type = attr.type_of_attribute().as_named_type().declared_type().name()
        measure = value.is_a() if isinstance(value, Entity) else declared_type
        result[name] = {"value": _value(value), "unit": units.get(unit.get_measure_unit_type(measure))}
    return result


def _coordinates(point: Entity | None) -> Coordinates | None:
    if point is not None and point.is_a("IfcVertexPoint"):
        point = point.VertexGeometry
    coordinates = getattr(point, "Coordinates", None)
    return list(coordinates) if coordinates else None


def _reference_items(product: Entity) -> Iterator[Entity]:
    for representation in getattr(product.Representation, "Representations", None) or ():
        if representation is not None and representation.RepresentationIdentifier == "Reference":
            yield from (item for item in representation.Items or () if item is not None)


def _point_coordinates(connection: Entity) -> Coordinates | None:
    return next((xyz for item in _reference_items(connection) if (xyz := _coordinates(item))), None)


def _edge_vertices(edge: Entity) -> tuple[Entity | None, Entity | None]:
    if edge.is_a("IfcOrientedEdge") and edge.EdgeElement:
        vertices = (edge.EdgeElement.EdgeStart, edge.EdgeElement.EdgeEnd)
        return vertices if edge.Orientation else vertices[::-1]
    return getattr(edge, "EdgeStart", None), getattr(edge, "EdgeEnd", None)


def _face_vertices(face: Entity) -> Iterator[Entity | None]:
    for bound in face.Bounds or ():
        loop = getattr(bound, "Bound", None)
        if loop is not None and loop.is_a("IfcPolyLoop"):
            yield from loop.Polygon or ()
        elif loop is not None and loop.is_a("IfcEdgeLoop"):
            for edge in loop.EdgeList or ():
                if edge is not None:
                    yield _edge_vertices(edge)[0]


def _member_connections(member: Entity) -> list[Entity]:
    return _in_step_order(
        [
            rel.RelatedStructuralConnection
            for rel in member.ConnectedBy or ()
            if rel.RelatedStructuralConnection is not None
        ]
    )


def _end_nodes(member: Entity, connections: list[Entity]) -> list[Coordinates | None] | None:
    for item in _reference_items(member):
        if item.is_a("IfcEdge"):
            vertices = _edge_vertices(item)
        elif item.is_a("IfcFace"):
            vertices = tuple(dict.fromkeys(_face_vertices(item)))
        else:
            continue
        points = [_coordinates(vertex) for vertex in vertices]
        if any(point is not None for point in points):
            return points
    points = [_point_coordinates(node) for node in connections]
    return points if any(point is not None for point in points) else None


def _length(member: Entity, units: Units) -> Component | None:
    for rel in member.IsDefinedBy or ():
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        definition = rel.RelatingPropertyDefinition
        if definition is None or not definition.is_a("IfcElementQuantity"):
            continue
        for quantity in definition.Quantities or ():
            if quantity is not None and quantity.is_a("IfcQuantityLength") and quantity.Name == "Length":
                return {
                    "value": quantity.LengthValue,
                    "unit": _unit_symbol(quantity.Unit) if quantity.Unit else units.get("LENGTHUNIT"),
                }
    return None


def _product_assignments(entity: Entity, ifc_class: str) -> list[Entity]:
    candidates = [
        rel.RelatingProduct
        for rel in getattr(entity, "HasAssignments", ()) or ()
        if rel.is_a("IfcRelAssignsToProduct")
    ] + [
        related
        for rel in getattr(entity, "ReferencedBy", ()) or ()
        if rel.is_a("IfcRelAssignsToProduct")
        for related in rel.RelatedObjects or ()
    ]
    return _in_step_order({item for item in candidates if item is not None and item.is_a(ifc_class)})


def _member(member: Entity, connections: list[Entity], units: Units) -> Member:
    material = _material(member)
    profiles = [part["profile"] for part in material["profiles"] if part.get("profile")] if material else []
    physical = _product_assignments(member, "IfcElement")
    return {
        **_named(member),
        "end_nodes": _end_nodes(member, connections),
        "connections": [_ref(node) for node in connections],
        "length": _length(member, units),
        "profile": profiles or None,
        "material": material,
        "physical_element": _ref(physical[0]) if physical else None,
    }


def _group_items(group: Entity) -> Iterator[tuple[Entity, Entity]]:
    for rel in _in_step_order(list(group.IsGroupedBy or ())):
        for item in _in_step_order([item for item in rel.RelatedObjects or () if item is not None]):
            yield item, rel


def _load_groups(initial: list[Entity]) -> list[Entity]:
    remaining = list(initial)
    found: set[Entity] = set()
    while remaining:
        item = remaining.pop()
        if item is None or item in found or not item.is_a("IfcStructuralLoadGroup"):
            continue
        found.add(item)
        remaining.extend(child for child, _ in _group_items(item) if child.is_a("IfcStructuralLoadGroup"))
    return _in_step_order(found)


def _load_group(group: Entity) -> LoadGroup:
    return {
        **_named(group),
        "predefined_type": group.PredefinedType,
        "action_type": group.ActionType,
        "action_source": group.ActionSource,
        "coefficient": group.Coefficient,
        "cases": [
            {"case": _ref(child), "factor": getattr(rel, "Factor", None)}
            for child, rel in _group_items(group)
            if child.is_a("IfcStructuralLoadGroup")
        ]
        if group.PredefinedType in ("LOAD_COMBINATION", "LOAD_COMBINATION_GROUP")
        else [],
    }


def _applied_load(load: Entity, units: Units, schema: ifcopenshell_wrapper.schema_definition) -> AppliedLoad:
    if load.is_a("IfcStructuralLoadConfiguration"):
        return {
            **_named(load),
            "components": {},
            "values": [_applied_load(value, units, schema) for value in load.Values if value is not None]
            if load.Values
            else None,
            "locations": _value(load.Locations),
            "location_unit": units.get("LENGTHUNIT"),
        }
    return {**_named(load), "components": _components(load, units, schema)}


def _activity(activity: Entity, units: Units, schema: ifcopenshell_wrapper.schema_definition) -> Activity:
    target = next(
        (rel.RelatingElement for rel in activity.AssignedToStructuralItem or () if rel.RelatingElement), None
    )
    return {
        **_named(activity),
        "target": _ref(target) if target is not None else None,
        "global_or_local": activity.GlobalOrLocal,
        "applied_load": _applied_load(activity.AppliedLoad, units, schema) if activity.AppliedLoad else None,
    }


def _is_load(item: Entity | None) -> bool:
    return item is not None and any(
        item.is_a(kind)
        for kind in ("IfcStructuralPointAction", "IfcStructuralCurveAction", "IfcStructuralLinearAction")
    )


def _loads(
    groups: list[Entity],
    direct: list[Entity],
    targets: list[Entity],
    units: Units,
    schema: ifcopenshell_wrapper.schema_definition,
) -> list[Load]:
    grouped = [
        (item, group)
        for group in groups
        for item in _in_step_order({item for item, _ in _group_items(group) if _is_load(item)})
    ]
    attached = [
        rel.RelatedStructuralActivity for target in targets for rel in target.AssignedStructuralActivity or ()
    ]
    ungrouped = _in_step_order(
        {
            item
            for item in direct + attached
            if _is_load(item)
            and not any(
                rel.is_a("IfcRelAssignsToGroup")
                and rel.RelatingGroup
                and rel.RelatingGroup.is_a("IfcStructuralLoadGroup")
                for rel in item.HasAssignments or ()
            )
        }
    )
    return [
        {**_activity(activity, units, schema), "load_group": _ref(group) if group else None}
        for activity, group in grouped + [(item, None) for item in ungrouped]
    ]


def _result(group: Entity, units: Units, schema: ifcopenshell_wrapper.schema_definition) -> ResultGroup:
    return {
        **_named(group),
        "load_group": _ref(group.ResultForLoadGroup) if group.ResultForLoadGroup else None,
        "reactions": [
            _activity(activity, units, schema)
            for activity in _in_step_order(
                {item for item, _ in _group_items(group) if item.is_a("IfcStructuralReaction")}
            )
        ],
    }


def _orientation(model: Entity) -> Orientation | None:
    placement = model.OrientationOf2DPlane or getattr(
        getattr(model, "SharedPlacement", None), "RelativePlacement", None
    )
    if placement is None:
        return None
    return {
        "origin": _coordinates(placement.Location),
        "axis": _value(getattr(getattr(placement, "Axis", None), "DirectionRatios", None)),
        "ref_direction": _value(getattr(getattr(placement, "RefDirection", None), "DirectionRatios", None)),
    }


def _model(model: Entity, units: Units, schema: ifcopenshell_wrapper.schema_definition) -> Model:
    direct = _in_step_order({item for item, _ in _group_items(model)})
    members = {
        item: _member_connections(item)
        for item in direct
        if item.is_a("IfcStructuralCurveMember") or item.is_a("IfcStructuralSurfaceMember")
    }
    nodes = _in_step_order(
        {
            node
            for node in direct + [node for nodes in members.values() for node in nodes]
            if node.is_a("IfcStructuralPointConnection")
        }
    )
    results = _in_step_order(
        {
            item
            for item in direct + list(model.HasResults or ())
            if item is not None and item.is_a("IfcStructuralResultGroup")
        }
    )
    groups = _load_groups(
        direct + list(model.LoadedBy or ()) + [result.ResultForLoadGroup for result in results]
    )
    return {
        **_named(model),
        "predefined_type": model.PredefinedType,
        "orientation": _orientation(model),
        "length_unit": units.get("LENGTHUNIT"),
        "members": [_member(item, connections, units) for item, connections in members.items()],
        "connections": [
            {
                **_named(node),
                "coordinates": _point_coordinates(node),
                "boundary_conditions": _components(node.AppliedCondition, units, schema)
                if node.AppliedCondition
                else None,
            }
            for node in nodes
        ],
        "load_groups": [_load_group(group) for group in groups],
        "loads": _loads(groups, direct, list(members) + nodes, units, schema),
        "results": [_result(result, units, schema) for result in results],
    }


def read_analysis(ifc: ifcopenshell.file) -> Analysis:
    """Read source values without deriving lengths, defaults, loads, or results."""
    models = ifc.by_type("IfcStructuralAnalysisModel")
    if not models:
        return {"models": []}
    units = _units(ifc)
    schema = ifcopenshell_wrapper.schema_by_name(ifc.schema_identifier)
    return {"models": [_model(model, units, schema) for model in _in_step_order(models)]}


def _member_reactions(model: Model, targets: set[int]) -> Iterator[MemberReaction]:
    for result in model["results"]:
        group: NamedEntity = {"step_id": result["step_id"], "class": result["class"], "name": result["name"]}
        if "global_id" in result:
            group["global_id"] = result["global_id"]
        for reaction in result["reactions"]:
            if reaction["target"] is not None and reaction["target"]["step_id"] in targets:
                yield {**reaction, "result_group": group, "load_group": result["load_group"]}


def _member_results(model: Model, member_ids: set[int], physical: EntityRef) -> Iterator[MemberResults]:
    for member in model["members"]:
        if member["step_id"] not in member_ids:
            continue
        targets = {member["step_id"], *(node["step_id"] for node in member["connections"])}
        yield {
            **member,
            "physical_element": physical,
            "reactions": list(_member_reactions(model, targets)),
        }


def read_revision(engine: Engine, files_dir: Path, revision_id: int) -> Analysis:
    path = browse.revision_file(engine, files_dir, revision_id)
    return isolated.call("axiom.jobs.tasks:structural_analysis", path)


def inspect_revision_element(
    engine: Engine, files_dir: Path, revision_id: int, global_id: str
) -> StructuralInspection:
    path = browse.revision_file(engine, files_dir, revision_id)
    return isolated.call("axiom.jobs.tasks:structural_element", path, global_id)


def inspect_ifc_element(ifc: ifcopenshell.file, global_id: str) -> StructuralInspection:
    element = inspect_element(ifc, global_id)
    physical = ifc.by_id(element["step_id"])
    member_ids = {member.id() for member in _product_assignments(physical, "IfcStructuralMember")}
    models = read_analysis(ifc)["models"] if member_ids else []
    return {
        **element,
        "structural": [
            member for model in models for member in _member_results(model, member_ids, _ref(physical))
        ],
    }
