"""Space boundaries (G-33, СП РК 1.02-117 п. 8.1): advisory, outside the score like OPN-*.

SPB-001 checks that a space has boundaries once the export writes any. SPB-002 checks closure: the
boundary faces of a closed surface have a zero vector-area sum (Gauss), so planar polygon boundaries
(IfcCurveBoundedPlane with polyline edges, the usual 2nd-level export) are summed in the space frame.

shortcut: SPB-002 reads only planar polyline boundaries and assumes the exporter orients every face the
same way (all inward or all outward); add face-orientation repair or curved edges if a pilot needs them.
"""

from __future__ import annotations

import math
from pathlib import Path

from ifcopenshell import entity_instance

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import PASS
from axiom.rules.engine import AuditOutput, CheckResult, Rule, RuleMeta, Scope
from axiom.rules.openings import SCHEMA_URI, run_element_rules
from axiom.rules.provenance import RuleSource

NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)
CLOSURE_TOLERANCE = 0.01  # open share of the boundary area; exporter rounding stays far below 1 %
type Vec = tuple[float, float, float]


def _bounded(space: entity_instance) -> CheckResult:
    if getattr(space, "BoundedBy", None):
        return PASS
    if not space.file.by_type("IfcRelSpaceBoundary"):
        return NOT_APPLICABLE  # the export wrote no boundaries at all, so this is an export setting
    return CheckResult(
        CheckStatus.WARNING,
        "space:no_boundaries",
        "bounded by building elements (IfcRelSpaceBoundary)",
        "no boundaries",
        "Other spaces have boundaries but this one has none, so it may not be closed by walls and slabs.",
        {"global_id": space.GlobalId},
    )


def _points_2d(curve: entity_instance) -> list[tuple[float, float]] | None:
    if curve.is_a("IfcPolyline"):
        return [tuple(p.Coordinates[:2]) for p in curve.Points]
    if curve.is_a("IfcIndexedPolyCurve") and not curve.Segments:  # straight edges only, no arcs
        return [tuple(c[:2]) for c in curve.Points.CoordList]
    return None


def _shoelace(points: list[tuple[float, float]]) -> float:
    pairs = zip(points, points[1:] + points[:1], strict=True)
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in pairs) / 2


def _vector_area(boundary: entity_instance) -> Vec | None:
    """Area times unit normal of a planar polygon boundary, in the space frame; None if not one."""
    geometry = boundary.ConnectionGeometry
    surface = getattr(geometry, "SurfaceOnRelatingElement", None) if geometry else None
    if surface is None or not surface.is_a("IfcCurveBoundedPlane"):
        return None
    outer = _points_2d(surface.OuterBoundary)
    inner = [_points_2d(c) for c in surface.InnerBoundaries or ()]
    if outer is None or any(pts is None for pts in inner):
        return None
    signed = _shoelace(outer)
    area = math.copysign(abs(signed) - sum(abs(_shoelace(pts)) for pts in inner), signed)  # holes
    axis = surface.BasisSurface.Position.Axis
    nx, ny, nz = axis.DirectionRatios if axis else (0.0, 0.0, 1.0)
    norm = math.hypot(nx, ny, nz)
    return (area * nx / norm, area * ny / norm, area * nz / norm)


def _closed(space: entity_instance) -> CheckResult:
    faces = [_vector_area(b) for b in getattr(space, "BoundedBy", None) or ()]
    if not faces or any(v is None for v in faces):
        return NOT_APPLICABLE  # no boundaries (SPB-001) or one without planar polygon geometry
    total = sum(math.hypot(*v) for v in faces)
    if total == 0:
        return NOT_APPLICABLE
    gap = math.hypot(*(sum(v[i] for v in faces) for i in range(3))) / total
    if gap <= CLOSURE_TOLERANCE:
        return PASS
    return CheckResult(
        CheckStatus.WARNING,
        "space:not_closed",
        f"boundary faces enclose the space (open share <= {CLOSURE_TOLERANCE:.0%})",
        f"open share {gap:.1%}",
        "The space boundaries leave a gap, so the room volume and areas taken from them may be wrong.",
        {"global_id": space.GlobalId, "open_share": round(gap, 4), "faces": len(faces)},
    )


SPACE_RULES = (
    Rule(
        RuleMeta(
            "SPB-001",
            "1",
            "Space has space boundaries",
            Category.SPATIAL,
            Severity.LOW,
            Category.SPATIAL,
            Scope.ELEMENT,
            ("IfcSpace",),
            "Advisory check: when the export writes space boundaries, every space has some.",
            RuleSource(
                kind="heuristic",
                reference="IFC4 IfcRelSpaceBoundary; СП РК 1.02-117 п. 8.1",
                edition="IFC4 ADD2 TC1",
                uri=SCHEMA_URI,
            ),
            ("IfcRelSpaceBoundary",),
        ),
        _bounded,
    ),
    Rule(
        RuleMeta(
            "SPB-002",
            "1",
            "Space boundaries close the space",
            Category.SPATIAL,
            Severity.LOW,
            Category.SPATIAL,
            Scope.ELEMENT,
            ("IfcSpace",),
            "Advisory check: planar polygon boundaries of a space sum to a closed surface.",
            RuleSource(
                kind="heuristic",
                reference="IFC4 IfcRelSpaceBoundary2ndLevel connection geometry; СП РК 1.02-117 п. 8.1",
                edition="IFC4 ADD2 TC1",
                uri=SCHEMA_URI,
            ),
            ("IfcRelSpaceBoundary", "IfcCurveBoundedPlane"),
        ),
        _closed,
    ),
)


def run_space_boundaries(ifc_path: Path, model_id: int) -> AuditOutput:
    return run_element_rules(SPACE_RULES, ifc_path, model_id)
