"""Read the IFC's declarations without inferring that they are correct or required."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite

from ifcopenshell import entity_instance, file
from ifcopenshell.util.element import get_aggregate, get_predefined_type
from ifcopenshell.util.system import get_system_elements
from ifcopenshell.util.unit import get_full_unit_name
from typing_extensions import TypedDict

from axiom.extract.extractor import _georef_ifc2x3
from axiom.inspect import EntityData, PropertySet, _data, _property_sets
from axiom.rules.kz_norms.common import BuildingUseEvidence, resolve_building_use

ATTACHMENT_SAMPLE = 10
UNIT_TYPES = {"LENGTHUNIT": "length", "AREAUNIT": "area", "VOLUMEUNIT": "volume"}
_DATE_FIELDS = ("CreationTime", "LastRevisionTime", "ValidFrom", "ValidUntil", "ApprovalDateTime")


class AttachmentCount(TypedDict):
    count: int
    global_ids: tuple[str, ...]


class Association(EntityData):
    attachments: dict[str, AttachmentCount]


class Classification(EntityData):
    reference_count: int


class Group(EntityData):
    name: str | None
    type: str
    member_count: int


class Actor(EntityData):
    roles: tuple[EntityData, ...]


class Spatial(EntityData):
    addresses: tuple[EntityData, ...]
    property_sets: tuple[PropertySet, ...]
    quantity_sets: tuple[PropertySet, ...]


class Building(Spatial, BuildingUseEvidence):
    storeys: tuple[Spatial, ...]


@dataclass(frozen=True)
class Passport:
    schema: str
    projects: tuple[EntityData, ...]
    units: dict[str, str]
    applications: tuple[EntityData, ...]
    organisations: tuple[Actor, ...]
    owner_histories: tuple[EntityData, ...]
    creation_time: str | None
    export_time: str | None
    sites: tuple[Spatial, ...]
    map_conversions: tuple[EntityData, ...]
    projected_crs: tuple[EntityData, ...]
    legacy_georeference: dict[str, str | int | float | bool | None]
    buildings: tuple[Building, ...]
    unassigned_storeys: tuple[Spatial, ...]
    documents: tuple[Association, ...]
    approvals: tuple[Association, ...]
    constraints: tuple[Association, ...]
    classifications: tuple[Classification, ...]
    zones: tuple[Group, ...]
    systems: tuple[Group, ...]
    actors: tuple[Actor, ...]


def _clean(value: object) -> object:
    if isinstance(value, float) and not isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_clean(item) for item in value]
    return value


def _details(entity: entity_instance) -> EntityData:
    result = _data(entity)
    attributes = result["attributes"]
    for key in _DATE_FIELDS:
        date = getattr(entity, key, None)
        if isinstance(date, entity_instance):
            attributes[key] = _details(date)["attributes"]
    if entity.is_a("IfcDateAndTime"):
        for key in ("DateComponent", "TimeComponent"):
            if (component := getattr(entity, key)) is not None:
                attributes[key] = _data(component)["attributes"]
    return {**result, "attributes": {key: _clean(value) for key, value in attributes.items()}}


def containing_building(spatial: entity_instance) -> entity_instance | None:
    seen = set()
    parent = get_aggregate(spatial)
    while parent is not None and parent not in seen:
        if parent.is_a("IfcBuilding"):
            return parent
        seen.add(parent)
        parent = get_aggregate(parent)
    return None


def _spatial(entity: entity_instance, pset: str, qto: str = "") -> Spatial:
    addresses = tuple(
        _details(address)
        for field in ("SiteAddress", "BuildingAddress")
        if (address := getattr(entity, field, None)) is not None and address.is_a("IfcPostalAddress")
    )
    properties, quantities = _property_sets(entity, "occurrence")
    return {
        **_details(entity),
        "addresses": addresses,
        "property_sets": tuple(_clean(p) for p in properties if p["attributes"]["Name"] == pset),
        "quantity_sets": tuple(
            _clean(q) for q in quantities if q["attributes"]["Name"] in (qto, "BaseQuantities")
        ),
    }


def _ordered(entities: set[entity_instance] | list[entity_instance]) -> list[entity_instance]:
    return sorted(entities, key=entity_instance.id)


def _attachments(model: file, relation: str, target: str) -> dict[entity_instance, set[entity_instance]]:
    attached = defaultdict(set)
    for rel in model.by_type(relation):
        if (entity := getattr(rel, target)) is not None:
            attached[entity].update(rel.RelatedObjects or ())
    return attached


def _associated(entity: entity_instance, related: set[entity_instance]) -> Association:
    by_class = defaultdict(list)
    for item in _ordered(related):
        by_class[item.is_a()].append(getattr(item, "GlobalId", None))
    return {
        **_details(entity),
        "attachments": {
            cls: {"count": len(ids), "global_ids": tuple(gid for gid in ids if gid)[:ATTACHMENT_SAMPLE]}
            for cls, ids in sorted(by_class.items())
        },
    }


def _documents(model: file) -> tuple[Association, ...]:
    attached = _attachments(model, "IfcRelAssociatesDocument", "RelatingDocument")
    information = model.by_type("IfcDocumentInformation")
    references = model.by_type("IfcDocumentReference")
    info_by_ref = {
        reference: {doc}
        for reference in references
        if (doc := getattr(reference, "ReferencedDocument", None))
    }
    for doc in information:  # IFC2X3 uses a forward list on the information, rather than on the reference.
        for reference in getattr(doc, "DocumentReferences", None) or ():
            info_by_ref.setdefault(reference, set()).add(doc)
    for reference, docs in info_by_ref.items():
        for doc in docs:
            attached[doc].update(attached.get(reference, ()))
    return tuple(_associated(doc, attached.get(doc, set())) for doc in _ordered(information + references))


def _associations(model: file, entity_class: str, name: str) -> tuple[Association, ...]:
    attached = _attachments(model, f"IfcRelAssociates{name}", f"Relating{name}")
    return tuple(_associated(entity, attached.get(entity, set())) for entity in model.by_type(entity_class))


def _classifications(model: file) -> tuple[Classification, ...]:
    counts = defaultdict(int)
    for reference in model.by_type("IfcClassificationReference"):
        source = reference.ReferencedSource
        seen = {reference}
        while source is not None and source not in seen:
            if source.is_a("IfcClassification"):
                counts[source] += 1
                break
            seen.add(source)
            source = getattr(source, "ReferencedSource", None)
    return tuple(
        {**_details(entity), "reference_count": counts[entity]}
        for entity in model.by_type("IfcClassification")
    )


def _groups(model: file, kind: str) -> tuple[Group, ...]:
    return tuple(
        {
            **_details(entity),
            "name": entity.Name,
            "type": get_predefined_type(entity) or entity.is_a(),
            "member_count": len(set(get_system_elements(entity))),
        }
        for entity in model.by_type(kind)
    )


def _actors(model: file) -> tuple[Actor, ...]:
    actors = model.by_type("IfcActor")
    roles = defaultdict(set)
    for rel in model.by_type("IfcRelAssignsToActor"):
        if rel.ActingRole is not None:
            roles[rel.RelatingActor].add(rel.ActingRole)
    result = []
    for actor in actors:
        party = actor.TheActor
        parties = [party] if party is not None else []
        if party is not None and party.is_a("IfcPersonAndOrganization"):
            parties.extend([party.ThePerson, party.TheOrganization])
        for item in parties:
            roles[actor].update(getattr(item, "Roles", None) or ())
        result.append({**_details(actor), "roles": tuple(_details(r) for r in _ordered(roles[actor]))})
    parties = model.by_type("IfcPerson") + model.by_type("IfcPersonAndOrganization")
    return (*result, *map(_party, _ordered(parties)))


def _party(entity: entity_instance) -> Actor:
    return {**_details(entity), "roles": tuple(_details(role) for role in entity.Roles or ())}


def _creation_time(projects: list[entity_instance]) -> str | None:
    timestamps = [
        p.OwnerHistory.CreationDate
        for p in projects
        if p.OwnerHistory and p.OwnerHistory.CreationDate is not None
    ]
    try:
        return datetime.fromtimestamp(min(timestamps), UTC).isoformat() if timestamps else None
    except (OSError, OverflowError, ValueError):
        return None


def _units(projects: list[entity_instance]) -> dict[str, str]:
    return {
        UNIT_TYPES[unit.UnitType]: get_full_unit_name(unit)
        for project in reversed(projects)
        if project.UnitsInContext is not None
        for unit in project.UnitsInContext.Units or ()
        if unit.is_a("IfcNamedUnit") and unit.UnitType in UNIT_TYPES
    }


def read_passport(model: file, *, building_use: str | None = None) -> Passport:
    """Return schema-native attributes (including native units) and a cross-schema inventory."""
    projects, sites = model.by_type("IfcProject"), model.by_type("IfcSite")
    storeys = defaultdict(list)
    for storey in model.by_type("IfcBuildingStorey"):
        storeys[containing_building(storey)].append(
            _spatial(storey, "Pset_BuildingStoreyCommon", "Qto_BuildingStoreyBaseQuantities")
        )
    legacy = model.schema == "IFC2X3"
    return Passport(
        schema=model.schema_identifier,
        projects=tuple(map(_details, projects)),
        units=_units(projects),
        applications=tuple(map(_details, model.by_type("IfcApplication"))),
        organisations=tuple(map(_party, model.by_type("IfcOrganization"))),
        owner_histories=tuple(map(_details, model.by_type("IfcOwnerHistory"))),
        creation_time=_creation_time(projects),
        export_time=model.header.file_name.time_stamp or None,
        sites=tuple(_spatial(site, "Pset_SiteCommon") for site in sites),
        map_conversions=() if legacy else tuple(map(_details, model.by_type("IfcMapConversion"))),
        projected_crs=() if legacy else tuple(map(_details, model.by_type("IfcProjectedCRS"))),
        legacy_georeference=_georef_ifc2x3(model, sites) if legacy else {},
        buildings=tuple(
            {
                **_spatial(building, "Pset_BuildingCommon", "Qto_BuildingBaseQuantities"),
                **resolve_building_use(building, building_use),
                "storeys": tuple(storeys[building]),
            }
            for building in model.by_type("IfcBuilding")
        ),
        unassigned_storeys=tuple(storeys[None]),
        documents=_documents(model),
        approvals=_associations(model, "IfcApproval", "Approval"),
        constraints=_associations(model, "IfcConstraint", "Constraint"),
        classifications=_classifications(model),
        zones=_groups(model, "IfcZone"),
        systems=_groups(model, "IfcSystem"),
        actors=_actors(model),
    )
