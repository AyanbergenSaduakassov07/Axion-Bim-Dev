"""IFC file -> Snapshot. Relations are resolved via ifcopenshell.util, never hand-walked."""

from __future__ import annotations

import hashlib
import logging
import math
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.classification as uc
import ifcopenshell.util.element as ue
import ifcopenshell.util.placement as up
import ifcopenshell.util.unit as uu

from axiom.extract.snapshot import (
    ClassificationRef,
    Element,
    MaterialRef,
    PropertyValue,
    Quantity,
    RevisionMeta,
    Scalar,
    Snapshot,
    SpatialNode,
)

log = logging.getLogger(__name__)
# Subtraction features (openings, voids) are geometry operations and virtual elements are imaginary
# boundaries (space-boundary helpers): neither is a model element users audit.
EXCLUDED_CLASSES = ("IfcFeatureElementSubtraction", "IfcVirtualElement")


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract(path: str | Path) -> Snapshot:
    path = Path(path)
    try:
        f = ifcopenshell.open(str(path))
    except ifcopenshell.Error as error:  # corrupt or truncated STEP, unknown schema
        raise ValueError(f"{path.name} is not a readable IFC file: {error}") from error
    length_scale = uu.calculate_unit_scale(f)  # 1.0 when undeclared: positions below are then unknown
    metric = has_length_unit(f)
    if not metric:
        log.warning("%s declares no length unit: positions and elevations are unknown", path.name)
    pool: dict = {}
    elements = tuple(
        _element(f, el, length_scale if metric else None, pool)
        for el in f.by_type("IfcElement")
        if not any(el.is_a(c) for c in EXCLUDED_CLASSES)
    )
    log.info("extracted %d elements from %s", len(elements), path.name)
    return Snapshot(
        meta=_meta(f, path, length_scale),
        spatial=_spatial(f, length_scale if metric else None),
        elements=elements,
    )


def _share(pool: dict, obj: PropertyValue | Quantity, *key: object) -> PropertyValue | Quantity:
    """One frozen row per distinct content: arc.ifc has 2.8M property/quantity rows but only ~127k
    distinct, so the snapshot shares them. `key` carries type and repr so 1, True and 1.0 stay apart."""
    return pool.setdefault((type(obj), *key), obj)


def _gid(el: ifcopenshell.entity_instance) -> str:
    """GlobalId, or the STEP id when an invalid file writes `$` (the schema check reports it)."""
    return el.GlobalId or f"#{el.id()}"


def _meta(f: ifcopenshell.file, path: Path, length_scale: float) -> RevisionMeta:
    projects = f.by_type("IfcProject")
    apps = [a.ApplicationFullName for a in f.by_type("IfcApplication") if a.ApplicationFullName]
    assignment = uu.get_unit_assignment(f) if projects else None  # the helper indexes IfcProject[0]
    units = {
        u.UnitType: uu.get_full_unit_name(u)
        for u in (assignment.Units if assignment else ())
        if hasattr(u, "UnitType") and u.is_a("IfcNamedUnit")
    }
    return RevisionMeta(
        schema_name=f.schema,
        length_scale=length_scale,
        units=units,
        authoring_app=apps[0] if apps else (f.header.file_name.originating_system or None),
        project_name=projects[0].Name if projects else None,
        georef=_georef(f),
        file_sha256=file_sha256(path),
        file_size=path.stat().st_size,
        has_grid_axes=has_grid_axes(f),
    )


def has_length_unit(f: ifcopenshell.file) -> bool:
    """Without a declared length unit a millimetre file would silently read as metres."""
    unit = uu.get_project_unit(f, "LENGTHUNIT") if f.by_type("IfcProject") else None
    return unit is not None and (unit.is_a("IfcSIUnit") or unit.is_a("IfcConversionBasedUnit"))


def has_grid_axes(f: ifcopenshell.file) -> bool:
    return any(
        all(
            any(
                axis is not None and axis.is_a("IfcGridAxis") and axis.AxisTag and axis.AxisTag.strip()
                for axis in axes or ()
            )
            for axes in (grid.UAxes, grid.VAxes)
        )
        for grid in f.by_type("IfcGrid")
    )


def _georef(f: ifcopenshell.file) -> dict[str, Scalar] | None:
    sites = f.by_type("IfcSite")
    site = next((s for s in sites if s.RefLatitude and s.RefLongitude), None)
    elevation = (
        site.RefElevation
        if site
        else next((s.RefElevation for s in sites if s.RefElevation is not None), None)
    )
    site_elevation = {"ref_elevation": elevation} if elevation is not None else {}

    georef = _georef_ifc2x3(f, sites) if f.schema == "IFC2X3" else _georef_ifc4(f)
    if "eastings" in georef or site is None:
        return {**georef, **site_elevation} or None
    # The optional fourth component is in millionths of an arcsecond.
    latitude, longitude = (
        _dms(parts[:3]) + (parts[3] / 3_600_000_000 if len(parts) == 4 else 0.0)
        for parts in (site.RefLatitude, site.RefLongitude)
    )
    return {**georef, "ref_latitude": latitude, "ref_longitude": longitude, **site_elevation}


def _georef_ifc4(f: ifcopenshell.file) -> dict[str, Scalar]:
    conversions = f.by_type("IfcMapConversion")
    if not conversions:
        return {}
    c = conversions[0]
    map_unit = getattr(c.TargetCRS, "MapUnit", None)
    return {
        "crs": c.TargetCRS.Name if c.TargetCRS else None,
        "eastings": c.Eastings,
        "northings": c.Northings,
        "orthogonal_height": c.OrthogonalHeight,
        "scale": c.Scale,
        "map_unit_scale": uu.get_unit_scale(map_unit) if map_unit else uu.calculate_unit_scale(f),
        **_georef_axes(c.XAxisAbscissa, c.XAxisOrdinate),
    }


def _georef_ifc2x3(f: ifcopenshell.file, sites: list[ifcopenshell.entity_instance]) -> dict[str, Scalar]:
    # buildingSMART User Guide for Geo-referencing in IFC v2.0, §5.1, Tables 2–4.
    # https://www.buildingsmart.org/wp-content/uploads/2020/02/User-Guide-for-Geo-referencing-in-IFC-v2.0.pdf
    first_crs = None
    for owner in (*f.by_type("IfcProject"), *sites):
        psets = {
            name.casefold(): values
            for name, values in ue.get_psets(owner, psets_only=True, should_inherit=False).items()
            if name
        }
        name = psets.get("epset_projectedcrs", {}).get("Name")
        crs = name if isinstance(name, str) else None
        if first_crs is None:
            first_crs = crs
        conversion = psets.get("epset_mapconversion", {})
        east, north, height = (
            _georef_number(conversion.get(key)) for key in ("Eastings", "Northings", "OrthogonalHeight")
        )
        if east is not None and north is not None and height is not None:
            return {
                "crs": crs,
                "eastings": east,
                "northings": north,
                "orthogonal_height": height,
                "scale": _georef_number(conversion.get("Scale")),
                "map_unit_scale": uu.calculate_unit_scale(f),
                **_georef_axes(
                    _georef_number(conversion.get("XAxisAbscissa")),
                    _georef_number(conversion.get("XAxisOrdinate")),
                ),
            }
    return {"crs": first_crs} if first_crs is not None else {}


def _georef_number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def _georef_axes(x: float | None, y: float | None) -> dict[str, Scalar]:
    rotation = None
    if x is not None and y is not None and (x or y) and math.isfinite(x) and math.isfinite(y):
        rotation = math.degrees(math.atan2(y, x))
    return {"x_axis_abscissa": x, "x_axis_ordinate": y, "rotation_deg": rotation}


def _dms(parts) -> float:
    return sum(float(v) / 60**i for i, v in enumerate(parts))


def _spatial(f: ifcopenshell.file, length_scale: float | None) -> tuple[SpatialNode, ...]:
    nodes = []
    spatial_class = "IfcSpatialStructureElement" if f.schema == "IFC2X3" else "IfcSpatialElement"
    for el in [*f.by_type("IfcProject"), *f.by_type("IfcSpatialStructureElement")]:
        parent = ue.get_aggregate(el)
        if parent is not None and not (parent.is_a("IfcProject") or parent.is_a(spatial_class)):
            parent = None
        elevation = getattr(el, "Elevation", None) if el.is_a("IfcBuildingStorey") else None
        nodes.append(
            SpatialNode(
                global_id=_gid(el),
                ifc_class=el.is_a(),
                name=el.Name,
                parent_global_id=_gid(parent) if parent else None,
                elevation_m=elevation * length_scale
                if elevation is not None and length_scale is not None
                else None,
            )
        )
    return tuple(nodes)


def _element(
    f: ifcopenshell.file, el: ifcopenshell.entity_instance, length_scale: float | None, pool: dict
) -> Element:
    container = ue.get_container(el)
    storey = ue.get_container(el, ifc_class="IfcBuildingStorey")
    parent = ue.get_aggregate(el)
    reps = el.Representation.Representations if el.Representation else ()
    return Element(
        global_id=_gid(el),
        step_id=el.id(),
        ifc_class=el.is_a(),
        name=el.Name,
        description=el.Description,
        object_type=el.ObjectType,
        predefined_type=ue.get_predefined_type(el),
        container_global_id=_gid(container) if container else None,
        storey_global_id=_gid(storey) if storey else None,
        parent_global_id=_gid(parent) if parent else None,
        has_representation=bool(reps),
        representation_types=tuple(r.RepresentationType for r in reps if r.RepresentationType),
        representation_identifiers=tuple(
            r.RepresentationIdentifier
            for r in reps
            if r.is_a("IfcShapeRepresentation") and r.RepresentationIdentifier
        ),
        properties=_properties(f, el, pool),
        quantities=_quantities(f, el, pool),
        materials=_materials(el),
        classifications=_classifications(el),
        origin_m=_origin(el, length_scale),
        tag=getattr(el, "Tag", None) or None,  # only IfcElement has Tag
    )


def _origin(
    el: ifcopenshell.entity_instance, length_scale: float | None
) -> tuple[float, float, float] | None:
    placement = el.ObjectPlacement
    if placement is None or length_scale is None:
        return None
    # shortcut: non-local placement chains have no origin until their transforms are supported.
    seen: set[int] = set()
    while placement is not None:
        if not placement.is_a("IfcLocalPlacement") or placement.RelativePlacement is None:
            return None
        if placement.id() in seen:
            return None
        seen.add(placement.id())
        placement = placement.PlacementRelTo
    x, y, z = up.get_local_placement(el.ObjectPlacement)[:3, 3] * length_scale
    return (round(float(x), 4), round(float(y), 4), round(float(z), 4))  # 0.1 mm: stable JSON


def _properties(
    f: ifcopenshell.file, el: ifcopenshell.entity_instance, pool: dict
) -> tuple[PropertyValue, ...]:
    out = []
    for pset_name, props in ue.get_psets(el, psets_only=True).items():
        units = _single_value_units(f, props.get("id"))
        for k, raw_val in props.items():
            if k != "id":
                val = _scalar(raw_val)
                out.append(
                    _share(
                        pool,
                        PropertyValue(pset=pset_name, name=k, value=val, unit=units.get(k)),
                        pset_name,
                        k,
                        type(val),
                        repr(val),
                        units.get(k),
                    )
                )
    return tuple(out)


def _single_value_units(f: ifcopenshell.file, pset_id: int | None) -> dict[str, str]:
    if pset_id is None:
        return {}
    pset = f.by_id(pset_id)
    props = (pset.HasProperties or ()) if pset.is_a("IfcPropertySet") else ()
    return {
        p.Name: uu.get_full_unit_name(p.Unit)
        for p in props
        if p.is_a("IfcPropertySingleValue") and p.Unit and p.Unit.is_a("IfcNamedUnit")
    }


def _scalar(value: object) -> Scalar:
    """Lists/tables/complex values are stored as their string form; v1 rules only compare scalars."""
    return value if value is None or isinstance(value, str | int | float | bool) else str(value)


def _quantities(f: ifcopenshell.file, el: ifcopenshell.entity_instance, pool: dict) -> tuple[Quantity, ...]:
    out = []
    for qto_name, props in ue.get_psets(el, qtos_only=True).items():
        if qto_name is None:
            continue
        qto = f.by_id(props["id"])
        for q in qto.Quantities if qto.is_a("IfcElementQuantity") else ():
            if not q.is_a("IfcPhysicalSimpleQuantity") or q.Name is None or q[3] is None:
                continue
            value = float(q[3])  # attribute 3 is the measure on every simple quantity
            unit = uu.get_property_unit(q, f)
            unit_name = uu.get_full_unit_name(unit) if unit else None
            si_value = value * uu.get_unit_scale(unit) if unit else value
            quantity = Quantity(qto=qto_name, name=q.Name, value=value, unit=unit_name, si_value=si_value)
            out.append(_share(pool, quantity, qto_name, q.Name, repr(value), unit_name, repr(si_value)))
    return tuple(out)


def _materials(el: ifcopenshell.entity_instance) -> tuple[MaterialRef, ...]:
    top = ue.get_material(el, should_skip_usage=True)
    if top is None:
        return ()
    return tuple(
        MaterialRef(name=m.Name, kind=top.is_a()) for m in ue.get_materials(el) if m is not None and m.Name
    )


def _classifications(el: ifcopenshell.entity_instance) -> tuple[ClassificationRef, ...]:
    refs = sorted(uc.get_references(el), key=lambda r: r.id())
    return tuple(_classification(r) for r in refs)


def _classification(ref: ifcopenshell.entity_instance) -> ClassificationRef:
    system = uc.get_classification(ref)
    ident = getattr(ref, "Identification", None) or getattr(ref, "ItemReference", None)
    return ClassificationRef(system=system.Name if system else None, identification=ident, name=ref.Name)
