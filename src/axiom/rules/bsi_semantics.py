"""Header, typing, and element checks from the pinned buildingSMART features (MIT)."""

from __future__ import annotations

from collections.abc import Iterable
from functools import partial

from ifcopenshell import entity_instance, file

from axiom.findings import Category
from axiom.rules.bsi import PASS, _Check, _fail, _get, _has_entity, _is, _meta, _schema
from axiom.rules.engine import CheckResult, RuleMeta

_Result = tuple[entity_instance | None, CheckResult]
_MODERN_SCHEMAS = ("IFC4", "IFC4X3")
_OFFICIAL_SCHEMA_IDENTIFIERS = ("IFC2X3", "IFC4", "IFC4X3_ADD2")

# IFC102 scenario tables. The entity checks use exact types; the attribute checks include subtypes.
_DEPRECATED_ENTITIES = {
    "IFC2X3": (
        "Ifc2DCompositeCurve",
        "IfcConnectionPortGeometry",
        "IfcElectricalElement",
        "IfcEquipmentElement",
        "IfcObjectTypeEnum",
        "IfcTextLiteral",
        "IfcProductRepresentation",
        "IfcRepresentation",
        "IfcRepresentationContext",
        "IfcRelAssociates",
    ),
    "IFC4": (
        "Ifc2DCompositeCurve",
        "IfcBeamStandardCase",
        "IfcConnectionPortGeometry",
        "IfcColumnStandardCase",
        "IfcDoorStandardCase",
        "IfcDoorStyle",
        "IfcDoorStyleOperationEnum",
        "IfcElectricalElement",
        "IfcEquipmentElement",
        "IfcFaceBasedSurfaceModel",
        "IfcMaterialClassificationRelationship",
        "IfcMaterialList",
        "IfcMemberStandardCase",
        "IfcNullStyle",
        "IfcObjectTypeEnum",
        "IfcOpeningStandardCase",
        "IfcPlateStandardCase",
        "IfcPresentationStyleAssignment",
        "IfcProxy",
        "IfcRelCoversBldgElements",
        "IfcRelCoversSpaces",
        "IfcSlabElementedCase",
        "IfcSlabStandardCase",
        "IfcTextLiteral",
        "IfcWallElementedCase",
        "IfcWallStandardCase",
        "IfcWindowStandardCase",
        "IfcWindowStyle",
        "IfcWindowStyleOperationEnum",
        "IfcFlowFitting",
        "IfcFlowSegment",
        "IfcFlowTerminal",
        "IfcFlowController",
        "IfcFlowMovingDevice",
        "IfcFlowStorageDevice",
        "IfcFlowTreatmentDevice",
        "IfcEnergyConversionDevice",
    ),
    "IFC4X3": (
        "IfcBuildingSystem",
        "IfcCivilElement",
        "IfcCivilElementType",
        "IfcDoorLiningProperties",
        "IfcDoorPanelProperties",
        "IfcElectricDistributionBoard",
        "IfcElectricDistributionBoardType",
        "IfcFaceBasedSurfaceModel",
        "IfcMaterialClassificationRelationship",
        "IfcMaterialList",
        "IfcPermeableCoveringProperties",
        "IfcPostalAddress",
        "IfcRelConnectsPortToElement",
        "IfcRelCoversBldgElements",
        "IfcRelServicesBuildings",
        "IfcRelCoversSpaces",
        "IfcTelecomAddress",
        "IfcTextLiteral",
        "IfcTrapeziumProfileDef",
        "IfcWallStandardCase",
        "IfcWindowLiningProperties",
        "IfcWindowPanelProperties",
        "IfcWindowStandardCase",
        "IfcFlowFitting",
        "IfcFlowSegment",
        "IfcFlowTerminal",
        "IfcFlowController",
        "IfcFlowMovingDevice",
        "IfcFlowStorageDevice",
        "IfcFlowTreatmentDevice",
        "IfcEnergyConversionDevice",
    ),
}
_DEPRECATED_ATTRIBUTES = {
    "IFC2X3": {
        "IfcFillAreaStyleHatching": ("PointOfReferenceHatchLine",),
    },
    "IFC4": {
        "IfcDoorLiningProperties": ("ShapeAspectStyle",),
        "IfcDoorPanelProperties": ("ShapeAspectStyle",),
        "IfcFillAreaStyleHatching": ("PointOfReferenceHatchLine",),
        "IfcReinforcingElement": ("SteelGrade",),
        "IfcRelAssignsToActor": ("RelatedObjectsType",),
        "IfcRelAssignsToControl": ("RelatedObjectsType",),
        "IfcRelAssignsToGroup": ("RelatedObjectsType",),
        "IfcRelAssignsToGroupByFactor": ("RelatedObjectsType",),
        "IfcRelAssignsToProcess": ("RelatedObjectsType",),
        "IfcRelAssignsToProduct": ("RelatedObjectsType",),
        "IfcRelAssignsToResource": ("RelatedObjectsType",),
        "IfcStairFlight": ("NumberOfRisers", "NumberOfTreads", "RiserHeight", "TreadLength"),
        "IfcWindowPanelProperties": ("ShapeAspectStyle",),
        "IfcWindowLiningProperties": ("ShapeAspectStyle",),
        "IfcTendon": (
            "SteelGrade",
            "NominalDiameter",
            "CrossSectionArea",
            "TensionForce",
            "PreStress",
            "FrictionCoefficient",
            "AnchorageSlip",
            "MinCurvatureRadius",
        ),
        "IfcTendonAnchor": ("SteelGrade",),
        "IfcTendonType": ("NominalDiameter", "CrossSectionArea", "SheathDiameter"),
    },
    "IFC4X3": {
        "IfcBuilding": ("BuildingAddress", "ElevationOfRefHeight", "ElevationOfTerrain"),
        "IfcBuildingStorey": ("Elevation",),
        "IfcFillAreaStyleHatching": ("PointOfReferenceHatchLine",),
        "IfcOrganization": ("Addresses",),
        "IfcPerson": ("Addresses",),
        "IfcPile": ("ConstructionType",),
        "IfcReinforcingElement": ("SteelGrade",),
        "IfcRelAssigns": ("RelatedObjectsType",),
        "IfcSite": ("LandTitleNumber", "SiteAddress"),
        "IfcStairFlight": ("NumberOfRisers", "NumberOfTreads", "RiserHeight", "TreadLength"),
        "IfcSurfaceStyleRendering": ("DiffuseTransmissionColour", "ReflectionColour", "TransmissionColour"),
        "IfcSurfaceTexture": ("Parameter",),
        "IfcTendon": ("NominalDiameter", "CrossSectionArea"),
        "IfcTextureCoordinateGenerator": ("Parameter",),
    },
}
_DEPRECATED_VALUES = {
    "IFC2X3": (("IfcOwnerHistory", "ChangeAction", "MODIFIEDADDED", "MODIFIEDDELETED"),),
    "IFC4": (
        ("IfcWall", "PredefinedType", "POLYGONAL", "STANDARD", "ELEMENTEDWALL"),
        ("IfcWallType", "PredefinedType", "POLYGONAL", "STANDARD", "ELEMENTEDWALL"),
    ),
    "IFC4X3": (
        ("IfcBuildingElementProxy", "PredefinedType", "PROVISIONFORSPACE"),
        ("IfcBuildingElementProxy", "PredefinedType", "PROVISIONFORVOID"),
        ("IfcFireSuppressionTerminal", "PredefinedType", "SPRINKLERDEFLECTOR"),
        ("IfcFireSuppressionTerminalType", "PredefinedType", "SPRINKLERDEFLECTOR"),
        ("IfcCableCarrierFitting", "PredefinedType", "TEE", "CROSS", "REDUCER"),
        ("IfcCableCarrierFittingType", "PredefinedType", "TEE", "CROSS", "REDUCER"),
        ("IfcGeographicElement", "PredefinedType", "SOIL_BORING_POINT"),
        ("IfcGeographicElementType", "PredefinedType", "SOIL_BORING_POINT"),
        ("IfcSpace", "PredefinedType", "INTERNAL", "EXTERNAL"),
        ("IfcSpaceType", "PredefinedType", "INTERNAL", "EXTERNAL"),
        ("IfcWall", "PredefinedType", "POLYGONAL", "STANDARD"),
        ("IfcWallType", "PredefinedType", "POLYGONAL", "STANDARD"),
        ("IfcShapeRepresentation", "RepresentationType", "PointCloud"),
    ),
}

# IFC106: model_traversal.py also follows resource-level relationship inverses, then stops at the relation.
_RESOURCE_INVERSES = frozenset(
    {
        "Relates",
        "ApprovedResources",
        "IsPointedTo",
        "PropertyDependsOn",
        "ExternalReferenceForResources",
        "IsRelatedWith",
        "PropertyForDependance",
        "HasApprovals",
        "PropertiesForConstraint",
        "IsPointer",
        "RelatesTo",
        "HasExternalReference",
        "IsRelatedBy",
        "HasConstraints",
        "HasExternalReferences",
        "StyledByItem",
        "HasCoordinateOperation",
        "LayerAssignments",
        "LayerAssignment",
        "HasSubContexts",
        "HasProperties",
        "HasRepresentation",
        "HasColours",
        "HasTextures",
        "HasShapeAspects",
        "WellKnownText",
    }
)


def _instances(model: file, kind: str, *, exact: bool = False) -> tuple[entity_instance, ...]:
    return model.by_type(kind, include_subtypes=not exact) if _has_entity(model, kind) else ()


def _verdict(ok: bool, key: str, expected: object, actual: object, *, warning: bool = False) -> CheckResult:
    if ok:
        return PASS
    return _fail(key, str(expected), str(actual), f"Expected {expected}, observed {actual}", warning)


def _deprecated_finding(inst: entity_instance, field: str, expected: str, actual: object) -> _Result:
    return inst, _verdict(False, f"deprecated:{field}", expected, actual)


def _deprecated_items(model: file, schema: str) -> Iterable[_Result]:
    for kind in _DEPRECATED_ENTITIES[schema]:
        for inst in _instances(model, kind, exact=True):
            yield _deprecated_finding(inst, "entity", "a nondeprecated IFC entity", kind)
    reported: set[tuple[int, str]] = set()
    for kind, attrs in _DEPRECATED_ATTRIBUTES[schema].items():
        for inst in _instances(model, kind):
            for attr in attrs:
                key = (inst.id(), attr)
                if key in reported:
                    continue
                if (
                    value := _get(inst, attr)
                ) is not None:  # `is ^null^` since bSI 981a206: "", 0 and .F. are values
                    reported.add(key)
                    yield _deprecated_finding(inst, attr, f"unset {attr}", value)
    for kind, attr, *values in _DEPRECATED_VALUES[schema]:
        for inst in _instances(model, kind):
            value = _get(inst, attr)
            if value in values:
                yield _deprecated_finding(inst, attr, f"nondeprecated {attr}", value)
    for pset in _instances(model, "IfcPropertySet"):
        if pset.Name == "Pset_Draughting":
            yield _deprecated_finding(pset, "pset", "a nondeprecated property set", pset.Name)


def _presence(model: file, *, entity: str, schemas: tuple[str, ...]) -> Iterable[_Result]:
    """RFT000 / TAS000: the only step, "contains information on the selected functional part", cannot fail."""
    if _schema(model) in schemas and _has_entity(model, entity) and (found := model.by_type(entity)):
        yield found[0], PASS


def _ifc101(model: file | str) -> Iterable[_Result]:
    """Scenario: Verifying Current Schema Identifier for IFC version

    Given An IFC model
    Then The Schema Identifier of the model must be 'IFC2X3' or 'IFC4' or 'IFC4X3_ADD2'
    """
    schema_identifier = (model if isinstance(model, str) else model.schema_identifier).upper()
    yield (
        None,
        _verdict(
            schema_identifier in _OFFICIAL_SCHEMA_IDENTIFIERS,
            "schema:identifier",
            " or ".join(_OFFICIAL_SCHEMA_IDENTIFIERS),
            schema_identifier,
        ),
    )


def _ifc102(model: file) -> Iterable[_Result]:
    schema = _schema(model)
    if schema not in _DEPRECATED_ENTITIES or next(iter(model), None) is None:
        return
    violations = iter(_deprecated_items(model, schema))
    first = next(violations, None)
    if first is None:
        yield None, PASS
    else:
        yield first
        yield from violations


def _reachable_from_roots(model: file, roots: tuple[entity_instance, ...]) -> set[int]:
    visited: set[int] = set()
    pending = list(roots)
    inverses_by_type: dict[str, frozenset[str]] = {}
    while pending:
        inst = pending.pop()
        step_id = inst.id()
        if not step_id or step_id in visited:
            continue
        visited.add(step_id)
        if _is(inst, "IfcResourceLevelRelationship"):
            continue
        pending.extend(model.traverse(inst, max_levels=1)[1:])
        kind = inst.is_a()
        if kind not in inverses_by_type:
            inverses_by_type[kind] = _RESOURCE_INVERSES.intersection(inst.get_inverse_attribute_names())
        for attr in inverses_by_type[kind]:
            pending.extend(ref for ref in _get(inst, attr) or () if ref is not None)
    return visited


def _ifc106(model: file) -> Iterable[_Result]:
    if not _has_entity(model, "IfcRoot"):
        return
    visited = _reachable_from_roots(model, model.by_type("IfcRoot"))
    for inst in model:
        if not inst.is_a("IfcRoot"):
            yield (
                inst,
                _verdict(
                    inst.id() in visited,
                    "unreferenced",
                    "a reference path from an IfcRoot",
                    f"no path to {inst.is_a()}",
                    warning=True,
                ),
            )


def _ojt001(model: file) -> Iterable[_Result]:
    if _schema(model) not in _MODERN_SCHEMAS:
        return
    for inst in _instances(model, "IfcObject"):
        if not _get(inst, "IsTypedBy") and _get(inst, "PredefinedType") == "USERDEFINED":
            yield inst, _verdict(bool(inst.ObjectType), "ObjectType", "a custom ObjectType", inst.ObjectType)
    for inst in _instances(model, "IfcTypeObject"):
        if _get(inst, "PredefinedType") == "USERDEFINED":
            label = _get(inst, "ElementType")
            yield inst, _verdict(bool(label), "ElementType", "a custom ElementType", label)
    for rel in _instances(model, "IfcRelDefinesByType"):
        relating = rel.RelatingType
        if relating is None or not hasattr(relating, "PredefinedType"):
            continue
        if str(relating.PredefinedType).startswith("NOTDEFINED"):
            continue
        for inst in rel.RelatedObjects or ():
            if _is(inst, "IfcObject"):
                value = _get(inst, "PredefinedType")
                yield (
                    inst,
                    _verdict(value is None, "PredefinedType", "empty occurrence PredefinedType", value),
                )


def _ojp001(model: file) -> Iterable[_Result]:
    if _schema(model) not in ("IFC2X3", "IFC4"):
        return
    for rel in _instances(model, "IfcRelAggregates"):
        parent = rel.RelatingObject
        if not _is(parent, "IfcElement"):
            continue
        for child in rel.RelatedObjects or ():
            if not _is(child, "IfcElement"):
                continue
            placement = child.ObjectPlacement
            if not _is(placement, "IfcLocalPlacement"):
                yield child, _verdict(False, "ObjectPlacement", "IfcLocalPlacement", placement)
                continue
            target = placement.PlacementRelTo
            match = _is(parent.ObjectPlacement, "IfcLocalPlacement") and target == parent.ObjectPlacement
            yield (
                child,
                _verdict(match, "PlacementRelTo", parent.ObjectPlacement or "parent local placement", target),
            )


def _building_type(model: file, *, kind: str, attribute: str) -> Iterable[_Result]:
    if _schema(model) not in _MODERN_SCHEMAS:
        return
    for entity in (kind, f"{kind}Type"):
        for inst in _instances(model, entity):
            value = _get(inst, attribute)
            if _get(inst, f"UserDefined{attribute}") and not _get(inst, "IsTypedBy"):
                yield inst, _verdict(value == "USERDEFINED", attribute, "USERDEFINED", value)
    for rel in _instances(model, "IfcRelDefinesByType"):
        if not _is(rel.RelatingType, f"{kind}Type"):
            continue
        for inst in rel.RelatedObjects or ():
            if _is(inst, kind):
                value = _get(inst, attribute)
                yield inst, _verdict(value is None, attribute, "empty occurrence attribute", value)


def _blt003(model: file) -> Iterable[_Result]:
    for stair in _instances(model, "IfcStair"):
        # The aggregation step inspects the first inverse relationship when present.
        for rel in (_get(stair, "IsDecomposedBy") or ())[:1]:
            for child in _get(rel, "RelatedObjects") or ():
                if child is None:
                    continue
                # Stair is the whole in every row of features/resources/stair_CompositionTable.csv.
                allowed = child.is_a("IfcRailing") or child.is_a("IfcSlab") or child.is_a("IfcStairFlight")
                yield (
                    stair,
                    _verdict(
                        allowed,
                        f"decomposition:{child.is_a()}",
                        "IfcRailing, IfcSlab or IfcStairFlight",
                        child.is_a(),
                        warning=True,
                    ),
                )


def _in_membership_cycle(
    group: entity_instance, memberships: dict[entity_instance, tuple[entity_instance, ...]]
) -> bool:
    pending = list(memberships[group])
    visited: set[entity_instance] = set()
    while pending:
        parent = pending.pop()
        if parent == group:
            return True
        if parent not in visited:
            visited.add(parent)
            pending.extend(memberships.get(parent, ()))
    return False


def _grp001(model: file) -> Iterable[_Result]:
    memberships = {
        group: tuple(
            rel.RelatingGroup
            for rel in group.HasAssignments or ()
            if _is(rel, "IfcRelAssignsToGroup") and rel.RelatingGroup is not None
        )
        for group in _instances(model, "IfcGroup")
    }
    for group in memberships:
        yield (
            group,
            _verdict(
                not _in_membership_cycle(group, memberships),
                "cycle",
                "acyclic group membership",
                "self-reference",
            ),
        )


def _operator_determinant(operator: entity_instance) -> float:
    # The mapped 2D transform uses +X when Axis1 is absent and its perpendicular when Axis2 is absent.
    x1, y1 = operator.Axis1.DirectionRatios if operator.Axis1 is not None else (1.0, 0.0)
    x2, y2 = operator.Axis2.DirectionRatios if operator.Axis2 is not None else (-y1, x1)
    scale = operator.Scale if operator.Scale is not None else 1.0
    scale2 = _get(operator, "Scale2")
    return (x1 * y2 - y1 * x2) * scale * (scale if scale2 is None else scale2)


def _profile_verdict(profile: entity_instance, key: str) -> CheckResult | None:
    operator = _get(profile, "Operator")
    if operator is None:
        return None
    determinant = _operator_determinant(operator)
    return _verdict(determinant > 0, key, "positive transform determinant", determinant)


def _swe002(model: file) -> Iterable[_Result]:
    if _schema(model) not in _MODERN_SCHEMAS:
        return
    for profile in _instances(model, "IfcDerivedProfileDef", exact=True):
        if result := _profile_verdict(profile, "Operator"):
            yield profile, result
    for kind in ("IfcExtrudedAreaSolidTapered", "IfcRevolvedAreaSolidTapered"):
        for inst in _instances(model, kind):
            for attr in ("SweptArea", "EndSweptArea"):
                profile = _get(inst, attr)
                if profile is None or profile.is_a() not in ("IfcDerivedProfileDef", "IfcMirroredProfileDef"):
                    continue
                if result := _profile_verdict(profile, attr):
                    yield inst, result


def _mpd001(model: file) -> Iterable[_Result]:
    for parent in _instances(model, "IfcShapeRepresentation"):
        mapped_types = set()
        for index, item in enumerate(parent.Items or ()):
            if item is None or item.is_a() != "IfcMappedItem":
                continue
            child = _get(item.MappingSource, "MappedRepresentation")
            if child is None:
                continue
            identifier = child.RepresentationIdentifier
            mapped_types.add(child.RepresentationType)
            yield (
                parent,
                _verdict(
                    identifier == parent.RepresentationIdentifier,
                    f"identifier:{index}",
                    parent.RepresentationIdentifier,
                    identifier,
                ),
            )
        if mapped_types:
            yield (
                parent,
                _verdict(
                    len(mapped_types) == 1,
                    "type",
                    "identical mapped representation types",
                    sorted(map(str, mapped_types)),
                ),
            )


_PORTS: tuple[tuple[str, str, Category, _Check], ...] = (
    ("IFC101", "Only-official-ifc-versions-allowed", Category.METADATA, _ifc101),
    ("IFC102", "Absence-of-deprecated-entities", Category.METADATA, _ifc102),
    ("IFC106", "Resource-entities-should-be-referenced-by-rooted-entity", Category.METADATA, _ifc106),
    ("RFT000", "Referents", Category.SPATIAL, partial(_presence, entity="IfcReferent", schemas=("IFC4X3",))),
    (
        "TAS000",
        "Tessellated-Geometry",
        Category.GEOMETRY,
        partial(_presence, entity="IfcTessellatedItem", schemas=_MODERN_SCHEMAS),
    ),
    ("OJT001", "Object-predefined-type", Category.CLASSIFICATION, _ojt001),
    ("OJP001", "Relative-placement-for-elements-aggregated-to-another-element", Category.SPATIAL, _ojp001),
    (
        "BLT001",
        "Correct-use-of-operation-type-attributes-for-doors",
        Category.METADATA,
        partial(_building_type, kind="IfcDoor", attribute="OperationType"),
    ),
    (
        "BLT002",
        "Correct-use-of-partitioning-type-attributes-for-windows",
        Category.METADATA,
        partial(_building_type, kind="IfcWindow", attribute="PartitioningType"),
    ),
    ("BLT003", "Stair-decomposition", Category.SPATIAL, _blt003),
    ("GRP001", "Acyclic-groups", Category.METADATA, _grp001),
    ("SWE002", "Mirroring-within-IfcDerivedProfileDef-shall-not-be-used", Category.GEOMETRY, _swe002),
    (
        "MPD001",
        "Correct-use-of-RepresentationType-and-RepresentationIdentifier-in-the-context-of-IfcMappedItem",
        Category.GEOMETRY,
        _mpd001,
    ),
)

BSI_SEMANTICS_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rule_id,
            f"{rule_id[:3]}/{rule_id}_{stem}.feature",
            stem.replace("-", " "),
            stem.replace("-", " "),
            category=category,
            warning=rule_id in ("IFC106", "BLT003"),
        ),
        check,
    )
    for rule_id, stem, category, check in _PORTS
)
