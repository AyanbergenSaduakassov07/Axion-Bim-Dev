"""Section and material inputs for the bounded beam check, converted to SI."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, pi, prod
from typing import Literal

import numpy as np
from ifcopenshell import entity_instance, file
from ifcopenshell.util import element, placement, unit

GRAVITY_M_PER_S2 = 9.80665  # standard gravity for the self-weight offer
_PRESSURE = (-1, 1, -2, 0, 0, 0, 0)
_MASS_DENSITY = (-3, 1, 0, 0, 0, 0, 0)
VERTICAL = 0.999  # |cos| of a profile axis against world Z, about 2.5 degrees


@dataclass(frozen=True)
class IfcValue:
    value: float
    evidence: str
    note: Literal["fillets_ignored"] | None = None


def derive_beam_inputs(model: file, beam: entity_instance) -> dict[str, IfcValue]:
    association = element.get_material(beam, should_skip_usage=True)
    members = ()
    if association is not None and association.is_a("IfcMaterialProfileSet"):
        members = association.MaterialProfiles or ()
    try:
        profile, mapped_scale, vertical = _beam_profile(beam, members)
        missing = NO_PROFILE_REASON
    except _Unsupported as e:
        profile, mapped_scale, vertical, missing = None, 1.0, None, str(e)
    material = _beam_material(association, members, profile)
    result = _section_inputs(model, profile, mapped_scale, vertical, missing)
    if material is None:
        return result
    for key, name in (("e_pa", "YoungModulus"), ("fy_pa", "YieldStress")):
        value = _material_value(model, material, "Pset_MaterialMechanical", name)
        if value is not None:
            result[key] = value
    area = result.get("a_m2")
    if area is not None:
        density = _material_value(model, material, "Pset_MaterialCommon", "MassDensity")
        if density is not None and _positive(weight := area.value * density.value * GRAVITY_M_PER_S2):
            result["self_weight"] = IfcValue(weight, f"{area.evidence} · {density.evidence}", area.note)
    return result


def _beam_profile(
    beam: entity_instance, members: tuple[entity_instance, ...]
) -> tuple[entity_instance | None, float, tuple[float, float] | None]:
    """The swept profile, its mapping scale and world Z in profile (x, y) components (None if unknown)."""
    reps = getattr(beam.Representation, "Representations", ()) or ()
    bodies = [rep for rep in reps if rep.RepresentationIdentifier == "Body"]
    if not bodies and len(members) == 1:
        return members[0].Profile, 1.0, None  # no placement chain to the profile axes
    if len(bodies) != 1:
        raise _Unsupported(NO_BODY_REASON)
    if len(bodies[0].Items) != 1:
        raise _Unsupported(SEVERAL_SOLIDS_REASON)
    item = bodies[0].Items[0]
    scale, mapped = 1.0, None
    if item.is_a("IfcMappedItem"):
        target = item.MappingTarget
        scale = 1.0 if target.Scale is None else target.Scale
        items = item.MappingSource.MappedRepresentation.Items
        # shortcut: only one uniform mapping, revisit for nested or nonuniform mappings.
        if len(items) != 1:
            raise _Unsupported(SEVERAL_SOLIDS_REASON)
        if not _positive(scale) or any(
            getattr(target, a, None) not in (None, scale) for a in ("Scale2", "Scale3")
        ):
            raise _Unsupported(MAPPED_SCALE_REASON)
        mapped, item = item, items[0]
    # Exclude tapered extrusions, which do not have a constant section.
    if item.is_a() != "IfcExtrudedAreaSolid":
        raise _Unsupported(f"beam body is {item.is_a()}, not an extruded constant section")
    return item.SweptArea, scale, _vertical_axis(beam, mapped, item)


def _directions(matrix: np.ndarray) -> np.ndarray:
    rotation = matrix[:3, :3]
    return rotation / np.linalg.norm(rotation, axis=0)


def _vertical_axis(
    beam: entity_instance, mapped: entity_instance | None, solid: entity_instance
) -> tuple[float, float] | None:
    """World Z in profile x, y components, from placement, mapping, solid and profile frames."""
    if beam.ObjectPlacement is None:
        return None
    try:
        frames = [placement.get_local_placement(beam.ObjectPlacement)]
        if mapped is not None:
            frames.append(placement.get_mappeditem_transformation(mapped))
        frames.append(placement.get_axis2placement(solid.Position) if solid.Position else np.eye(4))
        profile_position = getattr(solid.SweptArea, "Position", None)
        frames.append(placement.get_axis2placement(profile_position) if profile_position else np.eye(4))
        up = np.linalg.multi_dot([_directions(f) for f in frames])[2]
    except (AttributeError, TypeError, ValueError, AssertionError, RuntimeError, np.linalg.LinAlgError):
        return None  # shortcut: unreadable placement chains leave the bending axis unknown
    return float(up[0]), float(up[1])


def _beam_material(
    association: entity_instance | None, members: tuple[entity_instance, ...], profile: entity_instance | None
) -> entity_instance | None:
    if association is not None and association.is_a("IfcMaterial"):
        return association
    matches = [member.Material for member in members if profile is not None and member.Profile == profile]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class _Section:
    """Properties about profile X (depth along Y) and Y (depth along X); shear area is tau = V / area."""

    area: float
    ix: float
    iy: float
    ext_x: float
    ext_y: float
    shear_y_up: float | None
    shear_x_up: float | None
    c_y: float | None = None  # extreme fibre distance from the centroid along Y; None means ext_y / 2
    c_x: float | None = None
    ixy: float = 0.0  # centroidal product of inertia, integral of x*y dA
    outline: tuple[tuple[float, float], ...] | None = None  # outer points about the centroid


class _Unsupported(Exception):
    """A profile that cannot be evaluated, with the reason shown to the user."""


CURVED_REASON = "curved profile segments not supported"
SHEAR_REASON = "shear for arbitrary sections not computed"
NO_PROFILE_REASON = "no supported beam profile found"
PROFILE_TYPE_REASON = "beam profile type is not AREA"
NO_LENGTH_UNIT_REASON = "the file declares no length unit"
INVALID_LENGTH_SCALE_REASON = "invalid project length scale"
MALFORMED_PROFILE_REASON = "beam profile has missing or invalid dimensions"
INVALID_SECTION_REASON = "beam section properties must be finite and positive"
UNSUPPORTED_PROFILE_REASON = "beam profile shape is not supported"
NON_HORIZONTAL_REASON = "the beam is not horizontal"
NO_BODY_REASON = "beam has no single Body representation"
SEVERAL_SOLIDS_REASON = "beam body has several solids; built-up or split sections are not supported"
UNSYMMETRIC_REASON = "unsymmetric section: bending about a non-principal axis is not supported"
UNSYMMETRIC_TOLERANCE = 1e-6  # |I_hv| / sqrt(Ix*Iy); polygon round-off is far below this
MAPPED_SCALE_REASON = "non-uniform or invalid mapped scale not supported"


def _load_section(model: file, profile: entity_instance, mapped_scale: float) -> _Section:
    if profile.ProfileType != "AREA":
        raise _Unsupported(PROFILE_TYPE_REASON)
    length_unit = _project_unit(model, "LENGTHUNIT")
    if length_unit is None:
        raise _Unsupported(NO_LENGTH_UNIT_REASON)
    scale = unit.get_unit_scale(length_unit) * mapped_scale
    if not _positive(scale):
        raise _Unsupported(INVALID_LENGTH_SCALE_REASON)
    try:
        section = _section(profile, scale)
    except (AttributeError, IndexError, TypeError, ValueError, OverflowError) as e:
        raise _Unsupported(MALFORMED_PROFILE_REASON) from e
    if section is None or not all(_positive(v) for v in (section.area, section.ix, section.iy)):
        raise _Unsupported(INVALID_SECTION_REASON)
    return section


def _section_inputs(
    model: file,
    profile: entity_instance | None,
    scale: float,
    up: tuple[float, float] | None,
    missing: str = NO_PROFILE_REASON,
) -> dict[str, IfcValue]:
    try:
        if profile is None:
            raise _Unsupported(missing)
        section = _load_section(model, profile, scale)
    except _Unsupported as e:
        return {"section_reason": IfcValue(0.0, str(e))}
    evidence = f"{profile.is_a()} #{profile.id()}"
    note = "fillets_ignored" if profile.is_a() == "IfcIShapeProfileDef" else None
    result = {"a_m2": IfcValue(section.area, evidence, note)}
    if abs(section.ixy) > UNSYMMETRIC_TOLERANCE * (section.ix * section.iy) ** 0.5:
        # shortcut: only the section own Ixy is tested; a symmetric section rolled off-axis is not caught
        return result | {"section_reason": IfcValue(0.0, UNSYMMETRIC_REASON)}
    if up is None:
        return result  # never fall back to the stronger axis
    if max(abs(up[0]), abs(up[1])) < VERTICAL:
        return result | _rotated_inputs(section, up, evidence, note)
    up_y = abs(up[1]) >= VERTICAL
    inertia, depth = (section.ix, section.ext_y) if up_y else (section.iy, section.ext_x)
    fibre = (section.c_y if up_y else section.c_x) or depth / 2  # symmetric sections: half the depth
    shear = section.shear_y_up if up_y else section.shear_x_up
    result["i_m4"] = IfcValue(inertia, evidence, note)
    result["w_m3"] = IfcValue(inertia / fibre, evidence, note)
    if shear is not None:
        result["shear_area_m2"] = IfcValue(shear, evidence, note)
    elif section.c_y is not None:
        result["shear_reason"] = IfcValue(0.0, SHEAR_REASON)
    return result


def _rotated_inputs(
    section: _Section, up: tuple[float, float], evidence: str, note: Literal["fillets_ignored"] | None
) -> dict[str, IfcValue]:
    """I and W about the horizontal axis of a section rolled to an arbitrary angle (Mohr transform).

    With u = (ux, uy) the unit vertical in profile axes, a point's bending distance is d = x*ux + y*uy, so
    I = integral d^2 dA = Iy*ux^2 + Ix*uy^2 + 2*Ixy*ux*uy and W = I / max|d| over the outline.
    Only a horizontal beam (u in the profile plane) with a known outline qualifies; shear is not derived.
    """
    norm = float(np.hypot(*up))
    if norm < VERTICAL:
        return {"section_reason": IfcValue(0.0, NON_HORIZONTAL_REASON)}
    if section.outline is None:
        return {}
    ux, uy = up[0] / norm, up[1] / norm
    inertia = section.iy * ux**2 + section.ix * uy**2 + 2 * section.ixy * ux * uy
    fibre = max(abs(x * ux + y * uy) for x, y in section.outline)
    if not (_positive(inertia) and _positive(fibre)):
        return {"section_reason": IfcValue(0.0, INVALID_SECTION_REASON)}
    return {
        "i_m4": IfcValue(inertia, evidence, note),
        "w_m3": IfcValue(inertia / fibre, evidence, note),
        "shear_reason": IfcValue(0.0, SHEAR_REASON),
    }


def _section(profile: entity_instance, scale: float) -> _Section | None:
    match profile.is_a():
        case "IfcIShapeProfileDef":
            return _i_section(profile, scale)
        case "IfcArbitraryClosedProfileDef" | "IfcArbitraryProfileDefWithVoids":
            return _arbitrary_section(profile, scale)
        case "IfcRectangleProfileDef":
            x, y = profile.XDim * scale, profile.YDim * scale
            if _positive(x) and _positive(y):
                area = x * y
                # tau_max = 1.5 V / A
                return _Section(area, x * y**3 / 12, y * x**3 / 12, x, y, area / 1.5, area / 1.5)
        case "IfcCircleProfileDef":
            radius = profile.Radius * scale
            if _positive(radius):
                area = pi * radius**2
                # tau_max = 4V / 3A
                return _Section(
                    area,
                    area * radius**2 / 4,
                    area * radius**2 / 4,
                    2 * radius,
                    2 * radius,
                    0.75 * area,
                    0.75 * area,
                )
        case "IfcCircleHollowProfileDef":
            radius, thickness = profile.Radius * scale, profile.WallThickness * scale
            if _positive(radius) and _positive(thickness) and thickness < radius:
                inner = radius - thickness
                area = pi * thickness * (radius + inner)
                inertia = area * (radius**2 + inner**2) / 4
                return _Section(area, inertia, inertia, 2 * radius, 2 * radius, None, None)
        case _:
            raise _Unsupported(UNSUPPORTED_PROFILE_REASON)
    return None


def _i_section(profile: entity_instance, scale: float) -> _Section | None:
    width, depth = profile.OverallWidth * scale, profile.OverallDepth * scale
    web, flange = profile.WebThickness * scale, profile.FlangeThickness * scale
    clear = depth - 2 * flange
    if not all(_positive(v) for v in (width, clear, web, flange)) or web >= width:
        return None
    # Idealise the section as three rectangles. The flange fillets are omitted.
    area = 2 * width * flange + web * clear
    ix = (2 * width * flange**3 + web * clear**3) / 12 + 2 * width * flange * ((depth - flange) / 2) ** 2
    iy = (2 * flange * width**3 + clear * web**3) / 12
    # strong axis: tau = V / A_web, A_web = tw * (d - 2 tf) clear web; weak axis shear is not derived
    return _Section(area, ix, iy, width, depth, web * clear, None)


def _curve_points(curve: entity_instance, scale: float) -> list[tuple[float, float]]:
    """Vertices of a closed polyline or straight-segment IfcIndexedPolyCurve, scaled to metres."""
    if curve.is_a("IfcPolyline"):
        raw = [tuple(p.Coordinates[:2]) for p in curve.Points]
    elif curve.is_a("IfcIndexedPolyCurve"):
        coords = curve.Points.CoordList
        order: list[int] = list(range(1, len(coords) + 1)) if curve.Segments is None else []
        for seg in curve.Segments or ():
            if seg.is_a("IfcArcIndex"):
                raise _Unsupported(CURVED_REASON)
            order += list(seg.wrappedValue)
        raw = [tuple(coords[i - 1][:2]) for i in order]
    else:
        raise _Unsupported(f"{curve.is_a()} outline not supported")
    points = [(x * scale, y * scale) for x, y in raw]
    points = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        raise _Unsupported("profile outline has fewer than 3 vertices")
    return points


def _polygon_moments(points: list[tuple[float, float]]) -> tuple[float, float, float, float, float, float]:
    """Shoelace sums about the origin: area, moments sx, sy, then ixx, iyy, ixy; orientation-normalised."""
    a = sx = sy = ixx = iyy = ixy = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1], strict=True):
        cross = x0 * y1 - x1 * y0
        a += cross / 2
        sx += (y0 + y1) * cross / 6
        sy += (x0 + x1) * cross / 6
        ixx += (y0 * y0 + y0 * y1 + y1 * y1) * cross / 12
        iyy += (x0 * x0 + x0 * x1 + x1 * x1) * cross / 12
        ixy += (x0 * y1 + 2 * x0 * y0 + 2 * x1 * y1 + x1 * y0) * cross / 24
    sign = -1.0 if a < 0 else 1.0
    return tuple(sign * v for v in (a, sx, sy, ixx, iyy, ixy))  # type: ignore[return-value]


def _shifted(points: list[tuple[float, float]], dx: float, dy: float) -> list[tuple[float, float]]:
    return [(x - dx, y - dy) for x, y in points]


def _arbitrary_section(profile: entity_instance, scale: float) -> _Section | None:
    """Polygon section: outline minus voids, I about the centroid; shear only for a plain rectangle.

    shortcut: voids are assumed inside the outline and disjoint; self-intersecting outlines are not checked.
    """
    outer = _curve_points(profile.OuterCurve, scale)
    voids = [_curve_points(c, scale) for c in getattr(profile, "InnerCurves", None) or ()]
    # Work about the outline's mean point to keep the sums well conditioned.
    ox = sum(p[0] for p in outer) / len(outer)
    oy = sum(p[1] for p in outer) / len(outer)
    total = list(_polygon_moments(_shifted(outer, ox, oy)))
    for hole in voids:
        total = [t - h for t, h in zip(total, _polygon_moments(_shifted(hole, ox, oy)), strict=True)]
    area, sx, sy, ixx, iyy, ixy = total
    if not _positive(area):
        return None
    cx, cy = sy / area, sx / area
    ix, iy = ixx - area * cy**2, iyy - area * cx**2
    pxy = ixy - area * cx * cy
    outline = tuple((x - ox - cx, y - oy - cy) for x, y in outer)
    c_y = max(abs(y - oy - cy) for _, y in outer)
    c_x = max(abs(x - ox - cx) for x, _ in outer)
    # axis-aligned rectangle (RV 1.2 writers send it for IfcRectangleProfileDef): tau_max = 1.5 V / A
    edges = zip(outer, outer[1:] + outer[:1], strict=True)
    rect = not voids and len(outer) == 4 and all(_axis_aligned(a, b) for a, b in edges)
    shear = area / 1.5 if rect else None
    return _Section(area, ix, iy, 2 * c_x, 2 * c_y, shear, shear, c_y, c_x, pxy, outline)


def _axis_aligned(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] == b[0] or a[1] == b[1]


def _positive(value: object) -> bool:
    return type(value) in (int, float) and isfinite(value) and value > 0


def _project_unit(model: file, unit_type: str) -> entity_instance | None:
    return unit.get_project_unit(model, unit_type) if model.by_type("IfcProject") else None


def _material_value(model: file, material: entity_instance, pset_name: str, name: str) -> IfcValue | None:
    if model.schema == "IFC2X3":
        psets = (item for item in model.get_inverse(material) if item.is_a("IfcExtendedMaterialProperties"))
        property_attr = "ExtendedProperties"
    else:
        psets = material.HasProperties
        property_attr = "Properties"
    props = [
        prop
        for pset in psets
        if pset.Name == pset_name
        for prop in getattr(pset, property_attr) or ()
        if prop.Name == name
    ]
    if len(props) != 1 or not props[0].is_a("IfcPropertySingleValue"):
        return None
    prop = props[0]
    value = prop.NominalValue.wrappedValue if prop.NominalValue is not None else None
    if not _positive(value):
        return None
    if name in ("YoungModulus", "YieldStress"):
        declared = prop.Unit or _project_unit(model, "MODULUSOFELASTICITYUNIT")
        declared = declared or _project_unit(model, "PRESSUREUNIT")
        dimensions = _PRESSURE
    else:
        declared = prop.Unit or _project_unit(model, "MASSDENSITYUNIT")
        dimensions = _MASS_DENSITY
    if declared is None or tuple(unit.get_unit_dimensions(declared)) != dimensions:
        # Without a property or project unit the magnitude is ambiguous; leave it missing.
        return None
    try:
        value *= _si_scale(declared)
    except (OverflowError, ZeroDivisionError):
        return None
    if _positive(value):
        return IfcValue(value, f"IfcMaterial #{material.id()} · {pset_name}.{name}")
    return None


def _si_scale(declared: entity_instance) -> float:
    if declared.is_a("IfcDerivedUnit"):
        return prod(_si_scale(el.Unit) ** el.Exponent for el in declared.Elements)
    if declared.is_a("IfcConversionBasedUnit"):
        factor = declared.ConversionFactor
        return factor.ValueComponent.wrappedValue * _si_scale(factor.UnitComponent)
    if declared.is_a("IfcSIUnit"):
        scale = unit.get_unit_scale(declared)
        # IFC stores mass prefixes on grams. The SI base unit here is kilograms.
        return scale / 1000 if declared.Name == "GRAM" else scale
    return float("nan")
