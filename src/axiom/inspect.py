"""Read IFC attributes and domain relationships directly from an opened file."""

from pathlib import Path
from typing import Any, Literal, NotRequired

import ifcopenshell
from ifcopenshell.util import classification, element, system
from typing_extensions import TypedDict

Entity = ifcopenshell.entity_instance
Source = Literal["occurrence", "type"]
EntityRef = TypedDict("EntityRef", {"class": str, "step_id": int, "global_id": NotRequired[str]})


class EntityData(EntityRef):
    attributes: dict[str, Any]


class PropertySet(EntityData):
    source: Source
    members: list[EntityData]


class MaterialPart(EntityData):
    material: EntityData | None
    profile: NotRequired[EntityData | None]


class Material(EntityData):
    layers: list[MaterialPart]
    profiles: list[MaterialPart]


class ClassificationRef(EntityData):
    classification: EntityData | None


class Port(EntityData):
    connected_ports: list[EntityRef]
    connected_elements: list[EntityRef]


class Inspection(EntityData):
    type: EntityRef | None
    psets: list[PropertySet]
    qtos: list[PropertySet]
    material: Material | None
    classification_refs: list[ClassificationRef]
    spatial_container: EntityRef | None
    aggregate_parent: EntityRef | None
    aggregate_children: list[EntityRef]
    systems: list[EntityRef]
    ports: list[Port]


class System(EntityRef):
    name: str | None
    predefined_type: str | None
    member_global_ids: list[str]


class GeotechnicalItem(EntityRef):
    name: str | None
    top_level: float | None
    bottom_level: float | None
    psets: list[PropertySet]


class Borehole(GeotechnicalItem):
    strata: list[GeotechnicalItem]


def _ref(entity: Entity) -> EntityRef:
    result: EntityRef = {"class": entity.is_a(), "step_id": entity.id()}
    if (guid := getattr(entity, "GlobalId", None)) is not None:
        result["global_id"] = guid
    return result


def _in_step_order(items: list[Entity] | set[Entity]) -> list[Entity]:
    return sorted(set(items), key=Entity.id)


def _value(value: Any) -> Any:
    if isinstance(value, Entity):
        return _ref(value) if value.id() else _value(value.wrappedValue)
    if isinstance(value, tuple):
        return [_value(item) for item in value]
    return value


def _data(entity: Entity) -> EntityData:
    return {
        **_ref(entity),
        "attributes": {entity.attribute_name(index): _value(value) for index, value in enumerate(entity)},
    }


def _property_definitions(obj: Entity) -> list[Entity]:
    if obj.is_a("IfcTypeObject"):
        return list(obj.HasPropertySets or ())
    definitions = []
    for rel in getattr(obj, "IsDefinedBy", ()):
        if rel.is_a("IfcRelDefinesByProperties"):
            definition = rel.RelatingPropertyDefinition
            if definition.is_a("IfcPropertySetDefinitionSet"):
                definitions.extend(definition.wrappedValue)
            else:
                definitions.append(definition)
    return definitions


def _property_member(member: Entity) -> EntityData:
    data = _data(member)
    for name in ("HasProperties", "HasQuantities"):
        if name in data["attributes"]:
            data["attributes"][name] = [_property_member(child) for child in getattr(member, name) or ()]
    return data


def _property_sets(obj: Entity, source: Source) -> tuple[list[PropertySet], list[PropertySet]]:
    psets, qtos = [], []
    for definition in _in_step_order(_property_definitions(obj)):
        is_qto = definition.is_a("IfcElementQuantity")
        members = definition.Quantities if is_qto else getattr(definition, "HasProperties", ())
        data: PropertySet = {
            **_data(definition),
            "source": source,
            "members": [_property_member(member) for member in members or ()],
        }
        (qtos if is_qto else psets).append(data)
    return psets, qtos


def _material(obj: Entity) -> Material | None:
    material = element.get_material(obj)
    if material is None:
        return None
    material_set = (
        getattr(material, "ForLayerSet", None) or getattr(material, "ForProfileSet", None) or material
    )
    return {
        **_data(material),
        "layers": [
            {**_data(layer), "material": _data(layer.Material) if layer.Material else None}
            for layer in getattr(material_set, "MaterialLayers", ()) or ()
        ],
        "profiles": [
            {
                **_data(profile),
                "material": _data(profile.Material) if profile.Material else None,
                "profile": _data(profile.Profile) if profile.Profile else None,
            }
            for profile in getattr(material_set, "MaterialProfiles", ()) or ()
        ],
    }


def _classifications(obj: Entity) -> list[ClassificationRef]:
    result = []
    for reference in _in_step_order(classification.get_references(obj)):
        scheme = classification.get_classification(reference)
        result.append({**_data(reference), "classification": _data(scheme) if scheme else None})
    return result


def _ports(obj: Entity) -> list[Port]:
    ports = [obj] if obj.is_a("IfcPort") else system.get_ports(obj)
    # IFC4 retains the legacy relation but removes the element's HasPorts inverse.
    if obj.is_a("IfcElement") and not hasattr(obj, "HasPorts"):
        ports.extend(
            rel.RelatingPort
            for rel in obj.file.get_inverse(obj)
            if rel.is_a("IfcRelConnectsPortToElement") and rel.RelatedElement == obj
        )
    return [_port(port) for port in _in_step_order(ports)]


def _port(port: Entity) -> Port:
    neighbours = _in_step_order(
        [rel.RelatedPort for rel in port.ConnectedTo] + [rel.RelatingPort for rel in port.ConnectedFrom]
    )
    owners = [owner for neighbour in neighbours if (owner := _port_owner(neighbour)) is not None]
    return {
        **_data(port),
        "connected_ports": [_ref(neighbour) for neighbour in neighbours],
        "connected_elements": [_ref(owner) for owner in _in_step_order(owners)],
    }


def _port_owner(port: Entity) -> Entity | None:
    if nests := getattr(port, "Nests", ()):
        return nests[0].RelatingObject
    if attachments := getattr(port, "ContainedIn", ()):
        return attachments[0].RelatedElement
    return None


def inspect_element(ifc: ifcopenshell.file, global_id: str) -> Inspection:
    """Inspect any IFC entity carrying a GlobalId; raise LookupError if it is absent."""
    try:
        obj = ifc.by_guid(global_id)
    except RuntimeError as exc:
        raise LookupError("IFC element not found") from exc

    obj_type = element.get_type(obj)
    if obj_type == obj:
        obj_type = None
    psets, qtos = _property_sets(obj, "type" if obj.is_a("IfcTypeObject") else "occurrence")
    type_psets, type_qtos = _property_sets(obj_type, "type") if obj_type else ([], [])
    container = element.get_container(obj)
    parent = element.get_aggregate(obj)
    groups = element.get_groups(obj) if hasattr(obj, "HasAssignments") else []
    return {
        **_data(obj),
        "type": _ref(obj_type) if obj_type else None,
        "psets": psets + type_psets,
        "qtos": qtos + type_qtos,
        "material": _material(obj),
        "classification_refs": _classifications(obj),
        "spatial_container": _ref(container) if container else None,
        "aggregate_parent": _ref(parent) if parent else None,
        "aggregate_children": [_ref(child) for child in _in_step_order(element.get_parts(obj))],
        "systems": [_ref(group) for group in _in_step_order(groups) if group.is_a("IfcSystem")],
        "ports": _ports(obj),
    }


def inspect_file_element(path: Path, global_id: str) -> Inspection:
    """Job-child entry point: this module imports fast, so a click costs little more than the parse."""
    return inspect_element(ifcopenshell.open(path), global_id)


def list_systems(ifc: ifcopenshell.file) -> list[System]:
    """List IFC systems and the GlobalIds of their direct group members."""
    return [
        {
            **_ref(group),
            "name": group.Name,
            "predefined_type": getattr(group, "PredefinedType", None),
            "member_global_ids": sorted(
                {item.GlobalId for item in system.get_system_elements(group) if item.GlobalId}
            ),
        }
        for group in _in_step_order(ifc.by_type("IfcSystem"))
    ]


def _level(sets: list[PropertySet], *names: str) -> float | None:
    for definition in sets:
        for member in definition["members"]:
            attributes = member["attributes"]
            if attributes["Name"] in names:
                value = attributes.get("NominalValue", attributes.get("LengthValue"))
                if type(value) in (int, float):
                    return value
    return None


def _geotechnical_item(obj: Entity) -> GeotechnicalItem:
    psets, qtos = _property_sets(obj, "occurrence")
    return {
        **_ref(obj),
        "name": obj.Name,
        "top_level": _level(psets + qtos, "TopLevel", "TopElevation"),
        "bottom_level": _level(psets + qtos, "BottomLevel", "BottomElevation"),
        "psets": psets,
    }


def _stratum_order(item: GeotechnicalItem) -> tuple[bool, float]:
    top = item["top_level"]
    return (top is None, -top if top is not None else 0.0)


def _borehole(obj: Entity) -> Borehole:
    parts = _in_step_order(element.get_parts(obj))
    parts.extend(part for rel in obj.IsNestedBy for part in rel.RelatedObjects)
    strata = [
        _geotechnical_item(part) for part in dict.fromkeys(parts) if part.is_a("IfcGeotechnicalStratum")
    ]
    return {**_geotechnical_item(obj), "strata": sorted(strata, key=_stratum_order)}


def list_geotechnics(ifc: ifcopenshell.file) -> list[Borehole]:
    """List IFC4X3 boreholes and their strata, with explicit levels in source units."""
    if not ifc.schema.startswith("IFC4X3"):
        return []
    return [_borehole(obj) for obj in _in_step_order(ifc.by_type("IfcBorehole"))]
