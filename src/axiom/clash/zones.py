"""Check element bodies against named IfcSpace solids in world coordinates."""

from collections.abc import Iterable, Iterator
from fnmatch import fnmatchcase
from typing import Literal, NamedTuple

import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.ifcopenshell_wrapper import native_element
from ifcopenshell.util.representation import get_representations_iter
from ifcopenshell.util.shape import get_shape_matrix

from axiom.clash import Clash, OnSkip, log


class ZoneHit(NamedTuple):
    clash: Clash
    kind: Literal["soft", "hard"]
    reason: str


def _bodies(
    model: ifcopenshell.file,
    products: Iterable[ifcopenshell.entity_instance],
    on_skip: OnSkip | None,
) -> Iterator[tuple[ifcopenshell.entity_instance, native_element]]:
    settings = ifcopenshell.geom.settings()
    settings.set("iterator-output", settings.NATIVE)
    kernel = ifcopenshell.geom.kernel(settings, model)
    for product in products:
        body = next(
            (
                rep
                for rep in get_representations_iter(product)
                if (rep.RepresentationIdentifier or rep.ContextOfItems.ContextIdentifier) == "Body"
            ),
            None,
        )
        if body is None:
            continue
        try:
            shape = kernel.create_shape(product, repr=body)
        except RuntimeError as exc:
            reason = str(exc)[:200]
            log.warning("clash: skipped %s %s: %s", product.is_a(), product.GlobalId, reason)
            if on_skip is not None:
                on_skip(product, reason)
            continue
        yield product, shape


def clash_zones(
    zone_model: ifcopenshell.file,
    element_model: ifcopenshell.file,
    zone_names: list[str] | None,
    *,
    on_skip_a: OnSkip | None = None,
    on_skip_b: OnSkip | None = None,
) -> list[ZoneHit] | None:
    """Return None when the pair has no matching space with evaluable Body geometry."""
    tree = ifcopenshell.geom.tree(backend="opencascade.brep")
    spaces = (
        space
        for space in zone_model.by_type("IfcSpace")
        if zone_names is None
        or any(
            fnmatchcase(name, glob) for name in (space.Name, space.LongName) if name for glob in zone_names
        )
    )
    zones = []
    for space, shape in _bodies(zone_model, spaces, on_skip_a):
        tree.add_element(shape)
        zones.append(space)
    if not zones:
        return None

    elements = (e for e in element_model.by_type("IfcElement") if not e.is_a("IfcOpeningElement"))
    points = {}
    for element, shape in _bodies(element_model, elements, on_skip_b):
        tree.add_element(shape)
        x, y, z = get_shape_matrix(shape)[:3, 3]
        points[element] = (float(x), float(y), float(z))

    hits = []
    for zone in zones:
        contained = set(tree.select(zone, completely_within=True))
        for element in tree.select(zone):
            if element not in points:
                continue
            hit = Clash(zone.GlobalId, element.GlobalId, 0.0, points[element])
            if element in contained:
                hits.append(ZoneHit(hit, "soft", "inside zone"))
            else:
                hits.append(ZoneHit(hit, "hard", "crosses zone boundary"))
    return sorted(hits, key=lambda hit: (hit.clash.a, hit.clash.b))
