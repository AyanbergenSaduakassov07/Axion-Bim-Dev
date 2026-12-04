"""Check both faces of door and window bodies in world metres."""

import ifcopenshell
import ifcopenshell.api.context
import ifcopenshell.geom
from ifcopenshell.ifcopenshell_wrapper import native_element, triangulation_element
from ifcopenshell.util.element import get_filled_void, get_voided_element
from ifcopenshell.util.shape import get_bbox, get_shape_matrix, get_vertices
from numpy.typing import NDArray

from axiom.clash import Clash, OnSkip
from axiom.clash.zones import _bodies

# shortcut: fixed approach depths, upgrade to per-stage/ИТЗ values.
DOOR_DEPTH_M = 1.0
WINDOW_DEPTH_M = 0.3


def _excluded_guids(filling: ifcopenshell.entity_instance) -> set[str]:
    guids = {filling.GlobalId}
    if opening := get_filled_void(filling):
        guids.update(rel.RelatedBuildingElement.GlobalId for rel in opening.HasFillings)
        if host := get_voided_element(opening):
            guids.add(host.GlobalId)
    return guids


def _box(
    kernel: ifcopenshell.geom.kernel,
    context: ifcopenshell.entity_instance,
    placement: NDArray,
    center: tuple[float, float, float],
    *,
    width: float,
    depth: float,
    height: float,
) -> native_element:
    model = kernel.file
    position = model.createIfcAxis2Placement3D(
        model.createIfcCartesianPoint((placement[:3, :3] @ center + placement[:3, 3]).tolist()),
        model.createIfcDirection(placement[:3, 2].tolist()),
        model.createIfcDirection(placement[:3, 0].tolist()),
    )
    profile = model.createIfcRectangleProfileDef("AREA", None, None, width, depth)
    solid = model.createIfcExtrudedAreaSolid(
        profile, position, model.createIfcDirection((0.0, 0.0, 1.0)), height
    )
    body = model.createIfcShapeRepresentation(context, "Body", "SweptSolid", [solid])
    product = model.createIfcBuildingElementProxy(
        ifcopenshell.guid.new(), Representation=model.createIfcProductDefinitionShape(Representations=[body])
    )
    return kernel.create_shape(product, repr=body)


def _approach_blockers(
    shape: native_element,
    depth: float,
    tree: ifcopenshell.geom.tree,
    kernel: ifcopenshell.geom.kernel,
    context: ifcopenshell.entity_instance,
) -> set[ifcopenshell.entity_instance]:
    mesh = triangulation_element(shape)
    vertices = get_vertices(mesh.geometry)
    if not vertices.size:
        return set()
    lower, upper = get_bbox(vertices)
    width, _, height = (upper - lower).tolist()
    if width <= 0 or height <= 0:
        return set()
    # Measure along the filling's axes, then place each box in world coordinates.
    placement = get_shape_matrix(shape)
    x = float((lower[0] + upper[0]) / 2)
    z = float(lower[2])
    blockers = set()
    for y in (float(lower[1]) - depth / 2, float(upper[1]) + depth / 2):
        box = _box(kernel, context, placement, (x, y, z), width=width, depth=depth, height=height)
        blockers.update(tree.select(box))
    return blockers


def clash_openings(
    filling_model: ifcopenshell.file,
    element_model: ifcopenshell.file,
    *,
    on_skip_a: OnSkip | None = None,
    on_skip_b: OnSkip | None = None,
) -> list[tuple[Clash, str, str]] | None:
    """Return None when the filling model has no door or window with evaluable Body geometry."""
    fillings = filling_model.by_type("IfcDoor") + filling_model.by_type("IfcWindow")
    if not fillings:
        return None

    tree = ifcopenshell.geom.tree(backend="opencascade.brep")
    elements = (e for e in element_model.by_type("IfcElement") if not e.is_a("IfcOpeningElement"))
    points = {}
    for element, shape in _bodies(element_model, elements, on_skip_b):
        tree.add_element(shape)
        points[element] = tuple(get_shape_matrix(shape)[:3, 3].tolist())

    # shortcut: approach boxes accumulate in this scratch file (~6 entities each), fine below ~1e5 fillings.
    boxes = ifcopenshell.file(schema="IFC4")
    metres = boxes.createIfcSIUnit(UnitType="LENGTHUNIT", Name="METRE")
    boxes.createIfcProject(ifcopenshell.guid.new(), UnitsInContext=boxes.createIfcUnitAssignment([metres]))
    context = ifcopenshell.api.context.add_context(boxes, context_type="Model")
    settings = ifcopenshell.geom.settings()
    settings.set("iterator-output", settings.NATIVE)
    kernel = ifcopenshell.geom.kernel(settings, boxes)

    hits = []
    evaluated = 0
    for filling, shape in _bodies(filling_model, fillings, on_skip_a):
        evaluated += 1
        depth, reason = (
            (DOOR_DEPTH_M, "blocks door approach")
            if filling.is_a("IfcDoor")
            else (WINDOW_DEPTH_M, "blocks window")
        )
        excluded = _excluded_guids(filling)
        for blocker in _approach_blockers(shape, depth, tree, kernel, context):
            if blocker.GlobalId not in excluded:
                hits.append((Clash(filling.GlobalId, blocker.GlobalId, 0.0, points[blocker]), "hard", reason))
    if not evaluated:
        return None
    return sorted(hits, key=lambda hit: (hit[0].a, hit[0].b))
