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
    profile, mapped_scale, vertical = _beam_profile(beam, members)
    material = _beam_material(association, members, profile)
    result = _section_inputs(model, profile, mapped_scale, vertical)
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
) -> tuple[entity_instance | None, float, Literal["x", "y"] | None]:
    """The swept profile, its mapping scale and which profile axis points up (None if not derivable)."""
    reps = getattr(beam.Representation, "Representations", ()) or ()
    bodies = [rep for rep in reps if rep.RepresentationIdentifier == "Body"]
    if not bodies and len(members) == 1:
        return members[0].Profile, 1.0, None  # no placement chain to the profile axes
    if len(bodies) != 1 or len(bodies[0].Items) != 1:
        return None, 1.0, None
    item = bodies[0].Items[0]
    scale, mapped = 1.0, None
    if item.is_a("IfcMappedItem"):
        target = item.MappingTarget
        scale = 1.0 if target.Scale is None else target.Scale
        items = item.MappingSource.MappedRepresentation.Items
        # shortcut: only one uniform mapping, revisit for nested or nonuniform mappings.
        if len(items) != 1 or not _positive(scale):
            return None, 1.0, None
        if any(getattr(target, axis, None) not in (None, scale) for axis in ("Scale2", "Scale3")):
            return None, 1.0, None
        mapped, item = item, items[0]
    # Exclude tapered extrusions, which do not have a constant section.
    if item.is_a() != "IfcExtrudedAreaSolid":
        return None, 1.0, None
    return item.SweptArea, scale, _vertical_axis(beam, mapped, item)


def _directions(matrix: np.ndarray) -> np.ndarray:
    rotation = matrix[:3, :3]
    return rotation / np.linalg.norm(rotation, axis=0)


def _vertical_axis(
    beam: entity_instance, mapped: entity_instance | None, solid: entity_instance
) -> Literal["x", "y"] | None:
    """The profile axis that points along world Z, from placement, mapping, solid and profile frames."""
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
    if abs(up[1]) >= VERTICAL:
        return "y"
    return "x" if abs(up[0]) >= VERTICAL else None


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


def _load_section(model: file, profile: entity_instance | None, mapped_scale: float) -> _Section | None:
    if profile is None or profile.ProfileType != "AREA":
        return None
    length_unit = _project_unit(model, "LENGTHUNIT")
    if length_unit is None:
        return None
    scale = unit.get_unit_scale(length_unit) * mapped_scale
    if not _positive(scale):
        return None
    try:
        section = _section(profile, scale)
    except (TypeError, OverflowError):
        # Malformed IFC may omit a mandatory dimension, giving None in the numeric formulas.
        return None
    if section is None or not all(_positive(v) for v in (section.area, section.ix, section.iy)):
        return None
    return section


def _section_inputs(
    model: file, profile: entity_instance | None, mapped_scale: float, vertical: Literal["x", "y"] | None
) -> dict[str, IfcValue]:
    section = _load_section(model, profile, mapped_scale)
    if section is None or profile is None:
        return {}
    evidence = f"{profile.is_a()} #{profile.id()}"
    note = "fillets_ignored" if profile.is_a() == "IfcIShapeProfileDef" else None
    result = {"a_m2": IfcValue(section.area, evidence, note)}
    if vertical is None:
        return result  # never fall back to the stronger axis
    up_y = vertical == "y"
    inertia, depth = (section.ix, section.ext_y) if up_y else (section.iy, section.ext_x)
    shear = section.shear_y_up if up_y else section.shear_x_up
    result["i_m4"] = IfcValue(inertia, evidence, note)
    result["w_m3"] = IfcValue(inertia / (depth / 2), evidence, note)  # doubly symmetric sections
    if shear is not None:
        result["shear_area_m2"] = IfcValue(shear, evidence, note)
    return result


def _section(profile: entity_instance, scale: float) -> _Section | None:
    match profile.is_a():
        case "IfcIShapeProfileDef":
            return _i_section(profile, scale)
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
    # strong axis: tau = V / A_web with A_web = tw * d; weak axis shear is carried by the flanges, not derived
    return _Section(area, ix, iy, width, depth, web * depth, None)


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
