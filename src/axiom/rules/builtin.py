"""Built-in rule set v1. Missing information is an information deficiency, never a safety statement."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Iterable

from axiom.extract.snapshot import Element
from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult, ModelContext, Scope, rule

PASS = CheckResult(CheckStatus.PASS)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)
GEOMETRIC = ("IfcWall", "IfcColumn", "IfcBeam", "IfcSlab", "IfcMember", "IfcFooting")
STRUCTURAL = ("IfcColumn", "IfcBeam", "IfcSlab", "IfcFooting", "IfcMember")


# IfcShapeRepresentation.RepresentationType values that draw no volume: axis lines, footprints, annotation
NON_BODY_TYPES = frozenset(
    {"Point", "PointCloud", "Curve", "Curve2D", "Curve3D", "GeometricCurveSet", "Annotation2D"}
)


def _has_geometry(el: Element, ctx: ModelContext) -> bool:
    return el.has_representation or any(_has_geometry(c, ctx) for c in ctx.children.get(el.global_id, ()))


def _own_body(el: Element) -> bool | None:
    """RepresentationIdentifier 'Body' decides; unnamed representations fall back to the type check
    (the attribute is optional). None: a snapshot from before identifiers were recorded."""
    if not el.has_representation:
        return False
    if el.representation_identifiers is None:
        return None
    if el.representation_identifiers:
        return "Body" in el.representation_identifiers
    return not (el.representation_types and set(el.representation_types) <= NON_BODY_TYPES)


def _has_body(el: Element, ctx: ModelContext) -> bool | None:
    """True if the element or any aggregate part has a body; None if that cannot be told."""
    found = [_own_body(el), *(_has_body(c, ctx) for c in ctx.children.get(el.global_id, ()))]
    return True if True in found else None if None in found else False


@rule(
    id="GEO-001",
    version="3",
    name="Element has a body representation",
    category="geometry",
    severity="high",
    dimension="geometry",
    applies_to=GEOMETRIC,
    description=(
        "IfcProduct.Representation with a 'Body' RepresentationIdentifier (unnamed: not only curves or "
        "points by RepresentationType); "
        "an aggregate (IfcRelAggregates) passes if a part has one."
    ),
)
def geo_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcProduct.Representation; assemblies such as IfcCurtainWall/IfcStair carry geometry on parts."""
    if not _has_geometry(el, ctx):
        return CheckResult(
            CheckStatus.FAIL,
            "geometry:missing",
            expected="body representation",
            actual="none",
            message=f"{el.ifc_class} has no geometric representation",
        )
    body = _has_body(el, ctx)
    if body is None:
        return _insufficient(
            "geometry:identifiers_unknown",
            "IfcShapeRepresentation.RepresentationIdentifier",
            "snapshot predates representation identifiers; re-ingest the file to check for a body",
        )
    if not body:
        shown = el.representation_identifiers or el.representation_types
        return CheckResult(
            CheckStatus.FAIL,
            "geometry:no_body",
            expected="body representation (solid, surface or mesh)",
            actual=",".join(shown),
            message=f"{el.ifc_class} has only {', '.join(shown)} geometry, no body",
        )
    return PASS


@rule(
    id="GEO-002",
    version="3",
    name="GlobalId is unique",
    category="identity",
    severity="critical",
    dimension="identity",
    scope=Scope.MODEL,
    description=(
        "IfcRoot.GlobalId must be unique in the file; duplicates break revision tracking. "
        "Checked across elements and the spatial structure; other IfcRoot entities are not extracted."
    ),
)
def geo_002(ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
    """IFC: IfcRoot.GlobalId uniqueness. One finding per duplicated id, not per element."""
    if not ctx.snapshot.elements and not ctx.snapshot.spatial:
        yield None, NOT_APPLICABLE
        return
    spatial = defaultdict(list)
    for n in ctx.snapshot.spatial:
        spatial[n.global_id].append(n)
    for gid in sorted(ctx.by_global_id.keys() | spatial.keys()):
        els, nodes = ctx.by_global_id.get(gid, ()), spatial.get(gid, [])
        if len(els) + len(nodes) == 1:
            if els:
                yield els[0], PASS
            continue
        n = len(els) + len(nodes)
        yield (
            None,
            CheckResult(
                CheckStatus.FAIL,
                "guid:duplicate",
                expected="unique GlobalId",
                actual=f"{n} entities",
                message=f"GlobalId {gid} is shared by {n} entities",
                evidence={
                    "global_id": gid,
                    "names": sorted(x.name or "" for x in (*els, *nodes)),
                    "ifc_classes": sorted(x.ifc_class for x in (*els, *nodes)),
                    "step_ids": sorted(e.step_id for e in els),
                },
            ),
        )


FAR_MIN_M = 1000.0  # never flag closer than this: a building site fits well inside 1 km
FAR_SPREAD_FACTOR = (
    10  # ...nor within 10x the model's typical distance, so long infrastructure is not flagged
)
MIN_PLACED = 3  # a centre needs a few placements to mean anything


@rule(
    id="GEO-003",
    version="2",
    name="Element is placed near the rest of the model",
    category="geometry",
    severity="medium",
    dimension="geometry",
    scope=Scope.MODEL,
    description=(
        "Placement origin within max(1 km, 10x the median distance) of the model's median origin. "
        "Stray elements far away usually come from a wrong unit or a copy-paste in the authoring tool."
    ),
)
def geo_003(ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
    """World placement origin from extraction, no geometry pass. Warning, not fail: it may be intended."""
    if not ctx.snapshot.elements:
        yield None, NOT_APPLICABLE
        return
    placed = [e for e in ctx.snapshot.elements if e.origin_m is not None]
    if len(placed) < MIN_PLACED:
        for e in ctx.snapshot.elements:
            yield e, _insufficient("placement:too_few_placed", f"ObjectPlacement on {MIN_PLACED}+ elements",
                                   "too few placed elements to find a centre")  # fmt: skip
        return
    centre = tuple(statistics.median(e.origin_m[i] for e in placed) for i in range(3))
    dist = {e.step_id: math.dist(e.origin_m, centre) for e in placed}
    limit = max(FAR_MIN_M, FAR_SPREAD_FACTOR * statistics.median(dist.values()))
    for e in ctx.snapshot.elements:
        if e.origin_m is None:
            yield e, _insufficient("placement:none", "ObjectPlacement", "element has no placement")
        elif dist[e.step_id] <= limit:
            yield e, PASS
        else:
            yield (
                e,
                CheckResult(
                    CheckStatus.WARNING,
                    "placement:far",
                    expected=f"within {limit:.0f} m of the model centre",
                    actual=f"{dist[e.step_id]:.0f} m",
                    message=f"{e.ifc_class} is {dist[e.step_id]:.0f} m from the rest of the model",
                    evidence={
                        "distance_m": round(dist[e.step_id], 1),
                        "limit_m": round(limit, 1),
                        "centre_m": [round(c, 2) for c in centre],
                    },
                ),
            )


@rule(
    id="SPA-001",
    version="3",
    name="Element is contained in the spatial structure",
    category="spatial",
    severity="medium",
    dimension="spatial",
    applies_to=("IfcElement",),
    description=(
        "Buildings: IfcRelContainedInSpatialStructure to an IfcBuildingStorey, directly or via an aggregate. "
        "IFC 4.3 infrastructure (no storeys, has IfcFacility/-Part): contained in any spatial element."
    ),
)
def spa_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcRelContainedInSpatialStructure (+ IfcRelAggregates parent chain)."""
    if ctx.storey_ids:
        if el.storey_global_id:
            return PASS
        return _uncontained(el, "a storey", "building storey")
    if ctx.facility_ids:
        if el.container_global_id:
            return PASS
        return _uncontained(el, "a spatial element", "facility or spatial element")
    return _insufficient(
        "storey:none_in_model",
        "IfcBuildingStorey or IfcFacility",
        "model has no IfcBuildingStorey or IfcFacility; containment cannot be assessed",
    )


def _insufficient(issue_key: str, missing: str, message: str, **evidence: object) -> CheckResult:
    """A prerequisite to evaluate the check is absent: not a pass, not a fail."""
    return CheckResult(CheckStatus.INSUFFICIENT_DATA, issue_key, message=message,
                       expected=f"{missing} present", actual="absent",
                       evidence={**evidence, "missing_inputs": [missing]})  # fmt: skip


def _uncontained(el: Element, expected: str, where: str) -> CheckResult:
    return CheckResult(
        CheckStatus.FAIL,
        "spatial:uncontained",
        expected=f"contained in {expected}",
        actual=f"container {el.container_global_id or 'none'}",
        message=f"{el.ifc_class} is not located in any {where}",
    )


@rule(
    id="SPA-002",
    version="2",
    name="Storeys have unique names and elevations",
    category="spatial",
    severity="high",
    dimension="spatial",
    scope=Scope.MODEL,
    description="IfcBuildingStorey.Name unique and IfcBuildingStorey.Elevation distinct.",
)
def spa_002(ctx: ModelContext) -> Iterable[tuple[Element | None, CheckResult]]:
    """IFC: IfcBuildingStorey.Name / .Elevation. Elevation missing -> insufficient_data for that storey."""
    storeys = [n for n in ctx.snapshot.spatial if n.ifc_class == "IfcBuildingStorey"]
    if not storeys:
        yield None, NOT_APPLICABLE
        return
    names, elevations = defaultdict(list), defaultdict(list)
    for s in storeys:
        names[s.name].append(s)
        if s.elevation_m is not None:
            elevations[round(s.elevation_m, 3)].append(s)
    for s in storeys:
        ev = {"global_id": s.global_id, "storey": s.name}
        if len(names[s.name]) > 1:
            yield (
                None,
                CheckResult(
                    CheckStatus.FAIL,
                    "storey:duplicate_name",
                    "unique storey name",
                    s.name,
                    f"storey name '{s.name}' is used more than once",
                    ev,
                ),
            )
        elif s.elevation_m is None:
            msg = f"storey '{s.name}' has no elevation"
            yield None, _insufficient("storey:no_elevation", "IfcBuildingStorey.Elevation", msg, **ev)
        elif len(elevations[round(s.elevation_m, 3)]) > 1:
            yield (
                None,
                CheckResult(
                    CheckStatus.FAIL,
                    "storey:duplicate_elevation",
                    "distinct elevation",
                    f"{s.elevation_m:g} m",
                    f"storey '{s.name}' shares its elevation",
                    ev,
                ),
            )
        else:
            yield None, PASS


@rule(
    id="MAT-001",
    version="1",
    name="Structural element has a material",
    category="material",
    severity="high",
    dimension="material",
    applies_to=STRUCTURAL,
    description="IfcRelAssociatesMaterial present (material, layer/profile/constituent set or list).",
)
def mat_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcRelAssociatesMaterial, incl. type-inherited material."""
    if el.materials:
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "material:missing",
        expected="material association",
        actual="none",
        message=f"{el.ifc_class} has no material assigned",
    )


@rule(
    id="MET-001",
    version="2",
    name="Element has a name",
    category="metadata",
    severity="low",
    dimension="naming",
    applies_to=("IfcElement",),
    description="IfcRoot.Name is non-empty. Aggregated IfcBuildingElementPart: not applicable.",
)
def met_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcRoot.Name."""
    if _is_part(el):
        return NOT_APPLICABLE
    if el.name and el.name.strip():
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "name:missing",
        expected="non-empty Name",
        actual=repr(el.name),
        message=f"{el.ifc_class} has no Name",
    )


@rule(
    id="CLS-001",
    version="2",
    name="Element has a classification reference",
    category="classification",
    severity="low",
    dimension="classification",
    applies_to=("IfcElement",),
    description=(
        "IfcRelAssociatesClassification present. Warning only: many valid models omit it. "
        "Aggregated IfcBuildingElementPart: not applicable (the parent is classified)."
    ),
)
def cls_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcRelAssociatesClassification -> IfcClassificationReference."""
    if _is_part(el):
        return NOT_APPLICABLE
    if el.classifications:
        return PASS
    return CheckResult(
        CheckStatus.WARNING,
        "classification:missing",
        expected="classification reference",
        actual="none",
        message=f"{el.ifc_class} has no classification reference",
    )


def _is_part(el: Element) -> bool:
    # layer/component parts of an aggregate (ArchiCAD composites): identity lives on the parent element
    return el.ifc_class == "IfcBuildingElementPart" and el.parent_global_id is not None


def _is_base_qto(name: str) -> bool:
    # IFC4 Qto_<X>BaseQuantities; IFC2x3-era exporters (e.g. Revit) write "BaseQuantities"
    return name == "BaseQuantities" or (name.startswith("Qto_") and name.endswith("BaseQuantities"))


@rule(
    id="QTO-001",
    version="2",
    name="Element has base quantities",
    category="quantity",
    severity="medium",
    dimension="quantity",
    applies_to=GEOMETRIC,
    description="IfcElementQuantity named Qto_*BaseQuantities with at least one non-zero quantity.",
)
def qto_001(el: Element, ctx: ModelContext) -> CheckResult:
    """IFC: IfcRelDefinesByProperties -> IfcElementQuantity (Qto_*BaseQuantities)."""
    base = [q for q in el.quantities if _is_base_qto(q.qto)]
    if any(q.value for q in base):
        return PASS
    if base:
        return CheckResult(
            CheckStatus.FAIL,
            "qto:base_zero",
            expected="at least one non-zero base quantity",
            actual=f"{len(base)} quantities, all 0",
            message=f"{el.ifc_class} base quantities are all zero",
        )
    return CheckResult(
        CheckStatus.FAIL,
        "qto:base_missing",
        expected="Qto_*BaseQuantities",
        actual="none",
        message=f"{el.ifc_class} has no base quantity set",
    )


@rule(
    id="QTO-003",
    version="1",
    name="Dimensional base quantities are plausible",
    category="quantity",
    severity="medium",
    dimension="quantity",
    applies_to=GEOMETRIC,
    description=(
        "Heuristic: an element with a body whose provided length, area and volume base quantities "
        "are all non-positive merits review; individual zero values may be legitimate."
    ),
)
def qto_003(el: Element, ctx: ModelContext) -> CheckResult:
    from axiom.quantities.aggregate import si_unit  # noqa: PLC0415 - quantities imports built-in rules

    base = [
        q
        for q in el.quantities
        if _is_base_qto(q.qto) and q.method == "qto" and si_unit(q.unit) in {"m", "m2", "m3"}
    ]
    if not base:
        return NOT_APPLICABLE
    body = _has_body(el, ctx)
    if body is None:
        return _insufficient(
            "quantity:body_unknown",
            "IfcShapeRepresentation.RepresentationIdentifier",
            "body presence is unknown; re-ingest the file to evaluate the quantity heuristic",
        )
    if not body:
        return NOT_APPLICABLE
    if any(q.si_value > 0 for q in base):
        return PASS
    shown = "; ".join(f"{q.qto}.{q.name} = {q.value} {q.unit}" for q in base)
    return CheckResult(
        CheckStatus.WARNING,
        "quantity:all_zero",
        expected=f"at least one positive dimensional value among: {shown}",
        actual=shown,
        message=(
            "All provided dimensional base quantities are non-positive despite a body; review plausibility."
        ),
        evidence={
            "quantities": [{"qto": q.qto, "name": q.name, "value": q.value, "unit": q.unit} for q in base]
        },
    )
