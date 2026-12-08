"""Representation and MVD checks from the pinned buildingSMART features (MIT)."""

from __future__ import annotations

import csv
import logging
import math
import re
from collections import Counter
from collections.abc import Iterable
from decimal import Decimal, localcontext
from functools import cache, partial
from importlib.resources import files
from itertools import combinations, pairwise

import ifcopenshell.geom
import ifcopenshell.util.unit
import numpy as np
from ifcopenshell import entity_instance, file

from axiom.findings import Category
from axiom.rules.bsi import PASS, _Check, _get, _has_entity, _is, _meta, _schema
from axiom.rules.bsi_alignment import (
    _DEFAULT_PRECISION,
    CURVE_SEGMENT,
    CURVES,
    _precision,
    _representations,
    _verdict,
)
from axiom.rules.engine import CheckResult, RuleMeta

_Result = tuple[entity_instance | None, CheckResult]
_Point = tuple[float, ...]
_SCHEMAS = ("IFC2X3", "IFC4", "IFC4X3")
_GEOMETRIC_CONTEXT = "IfcGeometricRepresentationContext"
_INDEXED_CURVE = "IfcIndexedPolyCurve"
_BODY_TYPES = ("SweptSolid", "Clipping", "Brep", "Tessellation")
_CONTEXT_TYPES = ("Model", "Plan", "NotDefined")
log = logging.getLogger(__name__)


def _gem002(model: file) -> Iterable[_Result]:
    for space in model.by_type("IfcSpace"):
        reps = tuple(_representations(space))
        body_types = {rep.RepresentationType for rep in reps if rep.RepresentationIdentifier == "Body"}
        if not body_types:
            yield space, _verdict(False, "shape:body", "Body", "absent")
            continue
        yield (
            space,
            _verdict(
                bool(body_types.intersection(_BODY_TYPES)),
                "shape:body_type",
                _BODY_TYPES,
                ", ".join(sorted(map(str, body_types))),
            ),
        )
        if "Brep" in body_types:
            has_footprint = any(rep.RepresentationIdentifier == "FootPrint" for rep in reps)
            yield space, _verdict(has_footprint, "shape:footprint", "FootPrint", "absent")


def _gem003(model: file) -> Iterable[_Result]:
    for product in model.by_type("IfcProduct"):
        ids = Counter(rep.RepresentationIdentifier for rep in _representations(product))
        ids.pop(None, None)
        for identifier, count in ids.items():
            yield product, _verdict(count == 1, f"shape:identifier:{identifier}", 1, count)


def _gem011(model: file) -> Iterable[_Result]:
    if _schema(model) != "IFC4X3":
        return
    for product in model.by_type("IfcProduct"):
        if product.is_a() == "IfcAlignment":
            continue
        for i, rep in enumerate(_representations(product)):
            for j, item in enumerate(rep.Items or ()):
                if item is None or item.is_a() not in CURVES:
                    continue
                types = {seg.is_a() for seg in (item.Segments or ()) if seg is not None}
                if not types:
                    continue
                key = f"shape:{i}:curve:{j}"
                actual = ", ".join(sorted(types))
                yield product, _verdict(len(types) == 1, f"{key}:consistent", "one segment type", actual)
                if item.is_a() in CURVES[1:]:
                    yield (
                        product,
                        _verdict(types == {CURVE_SEGMENT}, f"{key}:segment_type", CURVE_SEGMENT, actual),
                    )


def _gem051(model: file) -> Iterable[_Result]:
    schema = _schema(model)
    if schema not in _SCHEMAS:
        return
    owners = model.by_type("IfcProject" if schema == "IFC2X3" else "IfcContext")
    if not owners:
        return
    contexts = [
        (owner, i, ctx) for owner in owners for i, ctx in enumerate(owner.RepresentationContexts or ()) if ctx
    ]
    if not contexts:
        yield owners[0], _verdict(False, "contexts:empty", _GEOMETRIC_CONTEXT, "absent", warning=True)
    for owner, i, ctx in contexts:
        key = f"context:{i}"
        yield owner, _verdict(_is(ctx, _GEOMETRIC_CONTEXT), key, _GEOMETRIC_CONTEXT, ctx.is_a(), warning=True)
        yield (
            owner,
            _verdict(
                ctx.ContextType in _CONTEXT_TYPES,
                f"{key}:type",
                _CONTEXT_TYPES,
                ctx.ContextType,
                warning=True,
            ),
        )


def _gem111(model: file) -> Iterable[_Result]:
    for kind, attr in (("IfcPolyLoop", "Polygon"), ("IfcPolyline", "Points")):
        for curve in model.by_type(kind):
            refs = _get(curve, attr) or ()
            points = tuple(_get(point, "Coordinates") for point in refs)
            if (
                len(points) < 2
                or not points[0]
                or any(not point or len(point) != len(points[0]) for point in points)
            ):
                continue
            precision = _precision(model, curve)
            endpoints = (0, len(points) - 1)
            closed = kind == "IfcPolyline" and math.dist(points[0], points[-1]) < precision
            key = "curve"
            if closed:
                yield (
                    curve,
                    _verdict(
                        refs[0] == refs[-1],
                        f"{key}:closing_reference",
                        "the first point",
                        "the first point" if refs[0] == refs[-1] else "a different point",
                    ),
                )
            duplicates = False
            for i, j in combinations(range(len(points)), 2):
                if closed and (i, j) == endpoints:
                    continue
                if math.dist(points[i], points[j]) < precision:
                    duplicates = True
                    yield (
                        curve,
                        _verdict(
                            False,
                            f"{key}:points:{i}:{j}",
                            f"distance at least {precision:g}",
                            (points[i], points[j]),
                        ),
                    )
            if not duplicates and not closed:
                yield curve, PASS


def _indexed_points(curve: entity_instance, coords: tuple[_Point, ...]) -> Iterable[_Point]:
    if not curve.Segments:
        yield from coords
        return
    segments = [seg[0] for seg in curve.Segments if seg is not None and seg[0]]
    if not segments:
        return
    # The step joins head-to-tail segments and omits out-of-range indices (schema checks cover those).
    indices = [i for a, b in pairwise(segments) if a[-1] == b[0] for i in a[:-1]]
    yield from (coords[i - 1] for i in (*indices, *segments[-1]) if 1 <= i <= len(coords))


def _gem112(model: file) -> Iterable[_Result]:
    if not _has_entity(model, _INDEXED_CURVE):
        return
    for curve in model.by_type(_INDEXED_CURVE):
        coords = _get(curve.Points, "CoordList") or ()
        precision = _precision(model, curve)
        for i, (a, b) in enumerate(pairwise(_indexed_points(curve, coords))):
            if a and b and len(a) == len(b):
                yield (
                    curve,
                    _verdict(
                        math.dist(a, b) >= precision,
                        f"curve:adjacent:{i}",
                        f"distance at least {precision:g}",
                        (a, b),
                    ),
                )


def _within_line_precision(a: _Point, b: _Point, c: _Point, precision: float) -> bool:
    # Compare squared point-to-line distance using the step's ~128-bit working precision.
    with localcontext() as ctx:
        ctx.prec = 40
        direction = tuple(Decimal(z) - Decimal(x) for x, z in zip(a, c, strict=True))
        relative = tuple(Decimal(y) - Decimal(x) for x, y in zip(a, b, strict=True))
        length_sq = sum(v * v for v in direction)
        if not length_sq:
            return precision > 0
        components = zip(direction, relative, strict=True)
        area_sq = sum((u1 * v2 - u2 * v1) ** 2 for (u1, v1), (u2, v2) in combinations(components, 2))
        return precision > 0 and area_sq < Decimal(precision) ** 2 * length_sq


def _gem113(model: file) -> Iterable[_Result]:
    if not _has_entity(model, _INDEXED_CURVE):
        return
    for curve in model.by_type(_INDEXED_CURVE):
        coords = _get(curve.Points, "CoordList") or ()
        precision = _precision(model, curve)
        for i, seg in enumerate(curve.Segments or ()):
            if not _is(seg, "IfcArcIndex") or not seg[0] or len(seg[0]) != 3:
                continue
            if not all(1 <= idx <= len(coords) for idx in seg[0]):
                continue
            a, b, c = (coords[idx - 1] for idx in seg[0])
            if (
                a
                and b
                and c
                and len(a) == len(b) == len(c)
                and all(map(math.isfinite, (*a, *b, *c, precision)))
            ):
                yield (
                    curve,
                    _verdict(
                        not _within_line_precision(a, b, c, precision),
                        f"curve:arc:{i}",
                        f"non-collinear within {precision:g}",
                        seg[0],
                    ),
                )


def _bbx001(model: file) -> Iterable[_Result]:
    for product in model.by_type("IfcProduct"):
        for i, rep in enumerate(_representations(product)):
            box = rep.RepresentationIdentifier == "Box"
            bbox = rep.RepresentationType == "BoundingBox"
            if box or bbox:
                expected = "BoundingBox" if box else "Box"
                actual = rep.RepresentationType if box else rep.RepresentationIdentifier
                yield product, _verdict(box and bbox, f"shape:{i}:bounding_box", expected, actual)


def _mvd_scope(model: file, view: str, excluded: frozenset[str]) -> Iterable[_Result]:
    if _schema(model) != "IFC4X3":
        return
    descriptions = model.header.file_description.description or ()
    match = re.search(r"\[(.*?)\]", descriptions[0]) if descriptions else None
    if match is None or match[1].casefold() != view.casefold():
        return
    populated = False
    violations = False
    for inst in model:
        populated = True
        if inst.is_a() in excluded:
            violations = True
            yield inst, _verdict(False, "mvd", f"in scope for {view}", inst.is_a(), warning=True)
    if populated and not violations:
        yield None, PASS


# Exact excluded entity types from the IFC431 and IFC430 feature examples, respectively.
_ALIGNMENT_VIEW_EXCLUDED = frozenset((
    "IfcAdvancedBrep", "IfcAdvancedBrepWithVoids", "IfcAdvancedFace", "IfcApproval",
    "IfcApprovalRelationship", "IfcArbitraryOpenProfileDef", "IfcAsymmetricIShapeProfileDef",
    "IfcBSplineCurve", "IfcBSplineCurveWithKnots", "IfcBSplineSurface", "IfcBSplineSurfaceWithKnots",
    "IfcBlobTexture", "IfcBlock", "IfcBooleanClippingResult", "IfcBooleanResult", "IfcBoundaryCondition",
    "IfcBoundaryCurve", "IfcBoundaryEdgeCondition", "IfcBoundaryFaceCondition", "IfcBoundaryNodeCondition",
    "IfcBoundaryNodeConditionWarping", "IfcBoundedSurface", "IfcBoxedHalfSpace", "IfcCShapeProfileDef",
    "IfcCenterLineProfileDef", "IfcCircleHollowProfileDef", "IfcCircleProfileDef", "IfcComplexProperty",
    "IfcComplexPropertyTemplate", "IfcCompositeCurveOnSurface", "IfcCompositeCurveSegment",
    "IfcConnectedFaceSet", "IfcConnectionCurveGeometry", "IfcConnectionPointEccentricity",
    "IfcConnectionPointGeometry", "IfcConnectionSurfaceGeometry", "IfcConnectionVolumeGeometry",
    "IfcConstraint", "IfcContextDependentUnit", "IfcCostItem", "IfcCostSchedule", "IfcCsgPrimitive3D",
    "IfcCsgSolid", "IfcCurrencyRelationship", "IfcCurveBoundedPlane", "IfcCurveBoundedSurface",
    "IfcCurveStyleFontAndScaling", "IfcCylindricalSurface", "IfcDerivedProfileDef",
    "IfcDirectrixCurveSweptAreaSolid", "IfcDirectrixDerivedReferenceSweptAreaSolid",
    "IfcDistributionCircuit", "IfcDocumentInformationRelationship", "IfcDoorLiningProperties",
    "IfcDoorPanelProperties", "IfcDraughtingPreDefinedColour", "IfcDraughtingPreDefinedCurveFont",
    "IfcEdge", "IfcEdgeCurve", "IfcEdgeLoop", "IfcElementarySurface", "IfcEllipse", "IfcEllipseProfileDef",
    "IfcExternalReferenceRelationship", "IfcExternallyDefinedHatchStyle",
    "IfcExternallyDefinedSurfaceStyle", "IfcExternallyDefinedTextFont", "IfcExtrudedAreaSolid",
    "IfcExtrudedAreaSolidTapered", "IfcFace", "IfcFaceBasedSurfaceModel", "IfcFaceBound",
    "IfcFaceOuterBound", "IfcFaceSurface", "IfcFacetedBrepWithVoids", "IfcFailureConnectionCondition",
    "IfcFillAreaStyleTiles", "IfcFixedReferenceSweptAreaSolid", "IfcGeomodel", "IfcGeoslice",
    "IfcGridPlacement", "IfcHalfSpaceSolid", "IfcIShapeProfileDef", "IfcIndexedPolygonalTextureMap",
    "IfcIntersectionCurve", "IfcIrregularTimeSeries", "IfcIrregularTimeSeriesValue", "IfcLShapeProfileDef",
    "IfcLagTime", "IfcLibraryInformation", "IfcLibraryReference", "IfcLightDistributionData",
    "IfcLightIntensityDistribution", "IfcLightSource", "IfcLightSourceAmbient",
    "IfcLightSourceDirectional", "IfcLightSourceGoniometric", "IfcLightSourcePositional",
    "IfcLightSourceSpot", "IfcLoop", "IfcMaterialClassificationRelationship",
    "IfcMaterialDefinitionRepresentation", "IfcMaterialLayerSetUsage", "IfcMaterialLayerWithOffsets",
    "IfcMaterialList", "IfcMaterialProfileSetUsage", "IfcMaterialProfileSetUsageTapering",
    "IfcMaterialProfileWithOffsets", "IfcMaterialRelationship", "IfcMaterialUsageDefinition", "IfcMetric",
    "IfcMirroredProfileDef", "IfcObjective", "IfcOccupant", "IfcOffsetCurve", "IfcOffsetCurve2D",
    "IfcOffsetCurve3D", "IfcOffsetCurveByDistances", "IfcOpenShell", "IfcOrganizationRelationship",
    "IfcOrientedEdge", "IfcOuterBoundaryCurve", "IfcParameterizedProfileDef", "IfcPath", "IfcPcurve",
    "IfcPerformanceHistory", "IfcPermeableCoveringProperties", "IfcPhysicalComplexQuantity",
    "IfcPixelTexture", "IfcPlanarBox", "IfcPlanarExtent", "IfcPlane", "IfcPointOnCurve",
    "IfcPointOnSurface", "IfcPolyLoop", "IfcPolygonalBoundedHalfSpace", "IfcPreDefinedColour",
    "IfcPreDefinedCurveFont", "IfcPreDefinedProperties", "IfcPreDefinedPropertySet",
    "IfcPresentationLayerWithStyle", "IfcProfileProperties", "IfcPropertyDependencyRelationship",
    "IfcPropertyReferenceValue", "IfcQuantityNumber", "IfcRationalBSplineCurveWithKnots",
    "IfcRationalBSplineSurfaceWithKnots", "IfcRectangleHollowProfileDef", "IfcRectangleProfileDef",
    "IfcRectangularPyramid", "IfcRectangularTrimmedSurface", "IfcRecurrencePattern", "IfcReference",
    "IfcRegularTimeSeries", "IfcReinforcementBarProperties", "IfcReinforcementDefinitionProperties",
    "IfcRelAdheresToElement", "IfcRelAssignsToActor", "IfcRelAssignsToControl",
    "IfcRelAssignsToGroupByFactor", "IfcRelAssignsToProcess", "IfcRelAssignsToProduct",
    "IfcRelAssignsToResource", "IfcRelAssociatesApproval", "IfcRelAssociatesConstraint",
    "IfcRelAssociatesLibrary", "IfcRelAssociatesProfileDef", "IfcRelConnectsElements",
    "IfcRelConnectsPathElements", "IfcRelConnectsPortToElement", "IfcRelConnectsStructuralActivity",
    "IfcRelConnectsStructuralMember", "IfcRelConnectsWithEccentricity",
    "IfcRelConnectsWithRealizingElements", "IfcRelCoversSpaces", "IfcRelDefinesByObject",
    "IfcRelDefinesByTemplate", "IfcRelFlowControlElements", "IfcRelProjectsElement", "IfcRelSequence",
    "IfcRelServicesBuildings", "IfcRelSpaceBoundary", "IfcRelSpaceBoundary1stLevel",
    "IfcRelSpaceBoundary2ndLevel", "IfcReparametrisedCompositeCurveSegment",
    "IfcResourceApprovalRelationship", "IfcResourceConstraintRelationship", "IfcResourceLevelRelationship",
    "IfcRevolvedAreaSolid", "IfcRevolvedAreaSolidTapered", "IfcRightCircularCone",
    "IfcRightCircularCylinder", "IfcRoundedRectangleProfileDef", "IfcSchedulingTime", "IfcSeamCurve",
    "IfcSectionProperties", "IfcSectionReinforcementProperties", "IfcSectionedSpine", "IfcShapeAspect",
    "IfcShellBasedSurfaceModel", "IfcSimplePropertyTemplate", "IfcSlippageConnectionCondition",
    "IfcSphere", "IfcSphericalSurface", "IfcStructuralAction", "IfcStructuralActivity",
    "IfcStructuralConnection", "IfcStructuralConnectionCondition", "IfcStructuralCurveAction",
    "IfcStructuralCurveConnection", "IfcStructuralCurveMember", "IfcStructuralCurveMemberVarying",
    "IfcStructuralCurveReaction", "IfcStructuralLinearAction", "IfcStructuralLoad",
    "IfcStructuralLoadConfiguration", "IfcStructuralLoadLinearForce", "IfcStructuralLoadOrResult",
    "IfcStructuralLoadPlanarForce", "IfcStructuralLoadSingleDisplacement",
    "IfcStructuralLoadSingleDisplacementDistortion", "IfcStructuralLoadSingleForce",
    "IfcStructuralLoadSingleForceWarping", "IfcStructuralLoadStatic", "IfcStructuralLoadTemperature",
    "IfcStructuralPlanarAction", "IfcStructuralPointAction", "IfcStructuralPointConnection",
    "IfcStructuralPointReaction", "IfcStructuralReaction", "IfcStructuralSurfaceAction",
    "IfcStructuralSurfaceConnection", "IfcStructuralSurfaceReaction", "IfcStyleModel",
    "IfcStyledRepresentation", "IfcSubedge", "IfcSurfaceCurve", "IfcSurfaceCurveSweptAreaSolid",
    "IfcSurfaceOfLinearExtrusion", "IfcSurfaceOfRevolution", "IfcSurfaceReinforcementArea",
    "IfcSurfaceStyleLighting", "IfcSurfaceStyleRefraction", "IfcSurfaceStyleWithTextures",
    "IfcSweptDiskSolidPolygonal", "IfcSweptSurface", "IfcTShapeProfileDef", "IfcTable", "IfcTableColumn",
    "IfcTableRow", "IfcTaskTimeRecurring", "IfcTextLiteralWithExtent", "IfcTextureCoordinateGenerator",
    "IfcTextureCoordinateIndices", "IfcTextureCoordinateIndicesWithVoids", "IfcTextureMap",
    "IfcTextureVertex", "IfcTimePeriod", "IfcTimeSeries", "IfcTimeSeriesValue",
    "IfcTopologicalRepresentationItem", "IfcTopologyRepresentation", "IfcToroidalSurface",
    "IfcTrapeziumProfileDef", "IfcTriangulatedIrregularNetwork", "IfcTrimmedCurve", "IfcUShapeProfileDef",
    "IfcVertex", "IfcVertexLoop", "IfcVertexPoint", "IfcVirtualGridIntersection", "IfcWallStandardCase",
    "IfcWindowLiningProperties", "IfcWindowPanelProperties", "IfcWorkCalendar", "IfcWorkPlan",
    "IfcWorkSchedule", "IfcWorkTime", "IfcZShapeProfileDef",
))  # fmt: skip
_REFERENCE_VIEW_ONLY_EXCLUDED = frozenset((
    "IfcAlignmentCant", "IfcAlignmentCantSegment", "IfcAlignmentHorizontal",
    "IfcAlignmentHorizontalSegment", "IfcAlignmentVertical", "IfcAlignmentVerticalSegment",
    "IfcAxis2PlacementLinear", "IfcCircle", "IfcClothoid", "IfcConic", "IfcConnectionGeometry",
    "IfcCosineSpiral", "IfcCurveSegment", "IfcLine", "IfcLinearPlacement", "IfcOpenCrossProfileDef",
    "IfcPointByDistanceExpression", "IfcPolynomialCurve", "IfcRelInterferesElements", "IfcRelPositions",
    "IfcSecondOrderPolynomialSpiral", "IfcSectionedSolid", "IfcSectionedSolidHorizontal",
    "IfcSectionedSurface", "IfcSegmentedReferenceCurve", "IfcSeventhOrderPolynomialSpiral",
    "IfcSineSpiral", "IfcSpiral", "IfcThirdOrderPolynomialSpiral",
))  # fmt: skip


@cache
def _valid_values(schema: str, name: str) -> frozenset[str] | None:
    # features/steps/thens/values.py: first CSV column, exact match; None: bSI has no list for the schema
    resource = files("axiom.rules").joinpath("data", "bsi", schema, f"valid_{name}.csv")
    if not resource.is_file():
        return None
    with resource.open(encoding="utf-8", newline="") as handle:
        return frozenset(row[0] for row in csv.reader(handle) if row)


def _in_list(schema: str, name: str, value: object, key: str) -> CheckResult | None:
    if not value or (valid := _valid_values(schema, name)) is None:  # an empty value is not checked upstream
        return None
    return _verdict(value in valid, key, ", ".join(sorted(valid)), value)


def _gem004(model: file) -> Iterable[_Result]:
    schema = _schema(model)
    for product in model.by_type("IfcProduct"):
        for i, rep in enumerate(_representations(product)):
            checks = [
                _in_list(
                    schema,
                    "ShapeRepresentationIdentifier",
                    rep.RepresentationIdentifier,
                    f"shape:{i}:identifier",
                )
            ]
            for cls in ("ShapeRepresentation", "TopologyRepresentation"):
                if rep.is_a(f"Ifc{cls}"):
                    checks.append(_in_list(schema, f"{cls}Type", rep.RepresentationType, f"shape:{i}:type"))
            yield from ((product, res) for res in checks if res is not None)


def _gem052(model: file) -> Iterable[_Result]:
    schema = _schema(model)
    if schema not in ("IFC4", "IFC4X3"):
        return
    for ctx in model.by_type(_GEOMETRIC_CONTEXT, include_subtypes=False):
        yield ctx, _verdict(bool(ctx.HasSubContexts), "context:subcontexts", "not empty", "empty")
    for sub in model.by_type("IfcGeometricRepresentationSubContext"):
        identifier = sub.ContextIdentifier
        yield sub, _verdict(bool(identifier), "context:identifier", "not empty", "empty")
        if (
            res := _in_list(schema, "ShapeRepresentationIdentifier", identifier, "context:identifier:value")
        ) is not None:
            yield sub, res


# --- topology (GEM001, BRP002; features/steps/utils/geometry.py get_edges, get_loop_connectivity) ------

_Edge = tuple[_Point, _Point]
_FACE_SETS = ("IfcTriangulatedFaceSet", "IfcPolygonalFaceSet")


def _edge_loop_ends(oriented_edge: entity_instance) -> list[_Point]:
    edge = oriented_edge.EdgeElement
    return [edge.EdgeStart.VertexGeometry.Coordinates, edge.EdgeEnd.VertexGeometry.Coordinates]


def _ring(points: list[_Point]) -> Iterable[_Edge]:
    return zip(points, points[1:] + points[:1], strict=True)


def _directed_edges(model: file, inst: entity_instance) -> Iterable[_Edge]:
    """Edges by vertex coordinates, in the direction each face loop uses them."""
    if inst.is_a("IfcConnectedFaceSet"):
        for bound in (i for i in model.traverse(inst) if i.is_a("IfcFaceBound")):
            loop = bound.Bound
            if _is(loop, "IfcPolyLoop"):
                points = [p.Coordinates for p in loop.Polygon]
                yield from _ring(points if bound.Orientation else points[::-1])
            elif _is(loop, "IfcEdgeLoop"):
                for oriented in loop.EdgeList:
                    ends = _edge_loop_ends(oriented)
                    if oriented.Orientation != bool(bound.Orientation):  # each False reverses once
                        ends.reverse()
                    yield ends[0], ends[1]
        return
    coords = inst.Coordinates.CoordList
    faces = inst.CoordIndex if inst.is_a(_FACE_SETS[0]) else (f.CoordIndex for f in inst.Faces)
    loops = list(faces)
    if inst.is_a(_FACE_SETS[1]):
        loops += [
            inner
            for f in inst.Faces
            if f.is_a("IfcIndexedPolygonalFaceWithVoids")
            for inner in f.InnerCoordIndices
        ]
    for loop in loops:
        yield from _ring([coords[i - 1] for i in loop])


def _edge_usage(model: file, inst: entity_instance) -> Iterable[CheckResult]:
    edges = list(_directed_edges(model, inst))
    for key, counts, expected in (
        ("edges:use", Counter(frozenset(e) for e in edges), 2),
        ("edges:oriented_use", Counter(edges), 1),
    ):
        bad = sorted({n for n in counts.values() if n != expected})
        yield _verdict(not bad, key, f"each used {expected}x", f"edges used {bad}x" if bad else None)


def _gem001(model: file) -> Iterable[_Result]:
    for shell in model.by_type("IfcClosedShell"):
        if any(i.is_a("IfcFacetedBrep") for i in model.get_inverse(shell)):
            for verdict in _edge_usage(model, shell):
                yield shell, verdict
    for cls in _FACE_SETS:
        if _has_entity(model, cls):
            for face_set in model.by_type(cls):
                if face_set.Closed is True:
                    for verdict in _edge_usage(model, face_set):
                        yield face_set, verdict


def _components(edges: Iterable[Iterable[_Point]]) -> int:
    """Connected components of the graph spanned by the edges (union-find)."""
    parent: dict[_Point, _Point] = {}

    def root(p: _Point) -> _Point:
        while parent.setdefault(p, p) != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    for edge in edges:
        a, *rest = edge
        for b in rest:
            parent[root(b)] = root(a)
    return len({root(p) for p in list(parent)})


def _face_loop_starts(face: entity_instance) -> list[_Point]:
    """First vertex of every loop of a face: the face's area connects its outer and inner bounds."""
    starts = []
    for bound in face.Bounds:
        loop = _get(bound, "Bound") if _is(bound, "IfcFaceBound") else None  # malformed files
        if _is(loop, "IfcPolyLoop"):
            starts.append(loop.Polygon[0].Coordinates)
        elif _is(loop, "IfcEdgeLoop"):
            starts += [_edge_loop_ends(e)[0] for e in loop.EdgeList]
    return starts


def _brp002(model: file) -> Iterable[_Result]:
    for face_set in model.by_type("IfcConnectedFaceSet"):
        links = [
            list(pair)
            for face in face_set.CfsFaces
            if _is(face, "IfcFace")
            for pair in combinations(_face_loop_starts(face), 2)
        ]
        count = _components([*_directed_edges(model, face_set), *links])
        yield face_set, _verdict(count == 1, "faces:components", 1, count)


def _plane_deviation(outer: list[_Point], loops: list[list[_Point]]) -> Decimal | None:
    """Largest distance of any loop point from the Newell plane through the outer loop's centroid."""
    with localcontext() as ctx:
        ctx.prec = 40  # the step's mp.prec = 128 bits
        pts = [tuple(map(Decimal, p)) for p in outer]
        n = len(pts)
        nx = sum((a[1] - b[1]) * (a[2] + b[2]) for a, b in zip(pts, pts[1:] + pts[:1], strict=True))
        ny = sum((a[2] - b[2]) * (a[0] + b[0]) for a, b in zip(pts, pts[1:] + pts[:1], strict=True))
        nz = sum((a[0] - b[0]) * (a[1] + b[1]) for a, b in zip(pts, pts[1:] + pts[:1], strict=True))
        mag = (nx * nx + ny * ny + nz * nz).sqrt()
        if not mag:
            return None  # degenerate: upstream leaves it to a future rule
        normal = (nx / mag, ny / mag, nz / mag)
        d = -sum(c * sum(p[k] for p in pts) / n for k, c in enumerate(normal))
        return max(
            abs(sum(c * Decimal(v) for c, v in zip(normal, p, strict=True)) + d)
            for loop in (outer, *loops)
            for p in loop
        )


def _face_deviation(face: entity_instance) -> Decimal | None:
    """Plane deviation of a polygonal face, or None where the upstream step does not apply."""
    bounds = [b for b in face.Bounds or () if _is(b, "IfcFaceBound")]
    outer = [b for b in bounds if _is(b, "IfcFaceOuterBound")]
    inner = [b for b in bounds if not _is(b, "IfcFaceOuterBound")]
    if len(outer) != 1 or not _is(outer[0].Bound, "IfcPolyLoop"):
        return None
    polygon = [p.Coordinates for p in outer[0].Bound.Polygon]
    if len(polygon) == 3 and not inner:
        return None  # triangles are planar
    loops = [[p.Coordinates for p in b.Bound.Polygon] for b in inner if _is(b.Bound, "IfcPolyLoop")]
    return _plane_deviation(polygon, loops)


def _brp003(model: file) -> Iterable[_Result]:
    # One verdict per face set, not per face: a tight-precision Revit export has ~75k off-plane faces.
    for face_set in model.by_type("IfcConnectedFaceSet"):
        faces = [f for f in face_set.CfsFaces or () if _is(f, "IfcFace") and f.is_a() == "IfcFace"]
        deviations = [d for d in map(_face_deviation, faces) if d is not None]
        if not deviations:
            continue
        precision = Decimal(_precision(model, face_set))
        off = [d for d in deviations if d > precision]
        actual = f"{len(off)} of {len(deviations)} faces off-plane, worst {max(deviations):.3g}"
        yield face_set, _verdict(not off, "faces:planar", f"within {precision:g}", actual)


def _segment_gap(a: np.ndarray, b: np.ndarray, tol: float) -> tuple[bool, float]:
    """(parallel, distance) of two segments, as upstream nearest_points_on_line_segments."""
    r, u, v = b[0] - a[0], a[1] - a[0], b[1] - b[0]
    ru, rv, uu, uv, vv = r @ u, r @ v, u @ u, u @ v, v @ v
    det = max(0.0, uu * vv - uv * uv)
    parallel = math.sqrt(det) < tol * math.sqrt(uu) * math.sqrt(vv)
    if parallel:
        s, t = np.clip(ru / uu, 0, 1), 0.0
    else:
        s, t = np.clip((ru * vv - rv * uv) / det, 0, 1), np.clip((ru * uv - rv * uu) / det, 0, 1)
    big_s, big_t = np.clip((t * uv + ru) / uu, 0, 1), np.clip((s * uv - rv) / vv, 0, 1)
    return parallel, float(np.linalg.norm(b[0] + big_t * v - a[0] - big_s * u))


def _parallel_neighbours_meet(a: np.ndarray, b: np.ndarray, precision: float) -> bool:
    """Parallel neighbouring edges share an end but do not overlap (test_parallel_neighbour_no_overlap)."""
    length = float(np.linalg.norm(a[1] - a[0]))
    ends = (b - a[0]) @ ((a[1] - a[0]) / length)
    return bool((ends <= precision).all() or (ends >= length - precision).all())


def _self_intersection(edges: np.ndarray, precision: float) -> tuple[int, int] | None:
    """First pair of edges (i, j) of a tessellated closed curve that cross or overlap."""
    n = len(edges)
    lo, hi = edges.min(axis=1), edges.max(axis=1)
    for i in range(n):
        # shortcut: numpy bounding-box sweep instead of upstream's rtree, O(n^2) on huge profiles
        near = np.nonzero(
            (lo[:i] - precision <= hi[i]).all(axis=1) & (hi[:i] + precision >= lo[i]).all(axis=1)
        )[0]
        for j in near:
            parallel, gap = _segment_gap(edges[i], edges[j], precision)
            if j in {(i - 1) % n, (i + 1) % n}:
                if parallel and not _parallel_neighbours_meet(edges[i], edges[j], precision):
                    return i, int(j)
            elif gap < precision:
                return i, int(j)
    return None


def _swe001(model: file) -> Iterable[_Result]:
    scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    seen: set[int] = set()  # profiles may share a curve
    for profile in model.by_type("IfcArbitraryClosedProfileDef"):
        for key, curve in [
            ("outer", profile.OuterCurve),
            *(("inner", c) for c in _get(profile, "InnerCurves") or ()),
        ]:
            if curve is None or curve.id() in seen:
                continue
            seen.add(curve.id())
            found = _precision(model, curve, default=None)
            precision = _DEFAULT_PRECISION if found is None else found * scale  # kernel output is in metres
            settings = ifcopenshell.geom.settings(
                MESHER_LINEAR_DEFLECTION=max(min(precision * 10, 0.01), 1e-4), NO_WIRE_INTERSECTION_CHECK=True
            )
            try:
                shape = ifcopenshell.geom.create_shape(settings, curve)
            except RuntimeError as e:  # a curve the kernel cannot evaluate gets no verdict
                log.warning("SWE001: cannot evaluate %s: %s", curve, e)
                continue
            verts = np.array(shape.verts).reshape(-1, 3)
            hit = _self_intersection(verts[np.array(shape.edges).reshape(-1, 2)], precision)
            actual = None if hit is None else f"edges {hit[0]} and {hit[1]} of the tessellated curve meet"
            yield (
                curve,
                _verdict(hit is None, f"profile:{key}:self_intersection", "no self-intersections", actual),
            )


_PORTED: dict[str, tuple[str, str, _Check]] = {
    "GEM002": (
        "Space-representation",
        "Spaces use an allowed Body type and provide a FootPrint for Brep.",
        _gem002,
    ),
    "GEM004": (
        "Constraints-on-representation-identifiers",
        "Shape and topology representation identifiers and types are in the bSI lists for the schema.",
        _gem004,
    ),
    "GEM052": (
        "Correct-geometric-subcontexts",
        "Each geometric context has a subcontext whose identifier is set and in the bSI list (IFC4, IFC4.3).",
        _gem052,
    ),
    "GEM003": (
        "Unique-representation-identifier",
        "Representation identifiers are unique per product.",
        _gem003,
    ),
    "GEM001": (
        "Closed-shell-edge-usage",
        "Closed faceted shells and closed face sets use every edge twice, once in each direction.",
        _gem001,
    ),
    "BRP002": (
        "Single-component-in-connected-faceset",
        "The faces and bounding loops of a connected face set form one connected component.",
        _brp002,
    ),
    "BRP003": (
        "Planar-faces-are-planar",
        "Polygonal faces without an explicit surface lie in one plane within context precision.",
        _brp003,
    ),
    "SWE001": (
        "Arbitrary-profile-boundary-no-self-intersections",
        "Arbitrary closed profile outer and inner boundaries do not cross or touch themselves.",
        _swe001,
    ),
    "GEM011": (
        "Curve-segments-consistency",
        "IFC4.3 non-alignment product curves use consistent segment types.",
        _gem011,
    ),
    "GEM051": (
        "Presence-of-geometric-context",
        "The model has geometric representation contexts with a valid ContextType.",
        _gem051,
    ),
    "GEM111": (
        "No-duplicated-points-within-a-polyloop-or-polyline",
        "Polyloops and polylines use distinct points, with a shared endpoint reference for closed polylines.",
        _gem111,
    ),
    "GEM112": (
        "No-duplicated-points-within-an-indexed-poly-curve",
        "Consecutive indexed polycurve points are distinct within context precision.",
        _gem112,
    ),
    "GEM113": (
        "Indexed-poly-curve-arcs-must-not-be-defined-using-colinear-points",
        "Indexed polycurve arc points are non-collinear within context precision.",
        _gem113,
    ),
    "BBX001": (
        "Bounding-box-shape-representation",
        "The Box identifier and BoundingBox representation type occur together.",
        _bbx001,
    ),
    "IFC430": (
        "Entities-in-scope-for-IFC-4X3-ReferenceView-MVD",
        "IFC4.3 ReferenceView exports omit exactly the entity types excluded by the feature.",
        partial(
            _mvd_scope,
            view="ReferenceView",
            excluded=_ALIGNMENT_VIEW_EXCLUDED | _REFERENCE_VIEW_ONLY_EXCLUDED,
        ),
    ),
    "IFC431": (
        "Entities-in-scope-for-IFC-4X3-Alignment-basedView-MVD",
        "IFC4.3 Alignment-basedView exports omit exactly the entity types excluded by the feature.",
        partial(_mvd_scope, view="Alignment-basedView", excluded=_ALIGNMENT_VIEW_EXCLUDED),
    ),
}

BSI_REPRESENTATION_RULES: tuple[tuple[RuleMeta, _Check], ...] = tuple(
    (
        _meta(
            rid,
            f"{rid[:3]}/{rid}_{stem}.feature",
            stem.replace("-", " "),
            description,
            category=Category.METADATA if rid.startswith("IFC") else Category.GEOMETRY,
            warning=rid in {"GEM051", "GEM052", "IFC430", "IFC431"},
        ),
        check,
    )
    for rid, (stem, description, check) in _PORTED.items()
)
