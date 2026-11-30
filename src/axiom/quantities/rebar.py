"""Reinforcement mass in kilograms and declared grouping attributes."""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import ifcopenshell
from ifcopenshell.util import element, unit

from axiom.extract.snapshot import Quantity

REBAR_CLASSES = ("IfcReinforcingBar", "IfcReinforcingMesh")
STEEL_DENSITY_KG_M3 = 7850  # Nominal steel density when the IFC has no usable material density.
STEEL_DENSITY_ASSUMPTION = f"{STEEL_DENSITY_KG_M3} kg/m³ assumed where material density is unavailable"
GRAMS_PER_KG = 1000
MASS_NAMES = ("netweight", "netmass", "weight", "mass", "grossweight", "grossmass")


class RebarDetails(NamedTuple):
    label: str = ""
    density: float | None = None


def load_rebar_details(path: Path, length_scale: float) -> dict[int, RebarDetails]:
    f = ifcopenshell.open(str(path))
    legacy_densities = (
        {p.Material.id(): p.MassDensity for p in f.by_type("IfcGeneralMaterialProperties") if p.Material}
        if f.schema == "IFC2X3"
        else {}
    )
    return {
        el.id(): RebarDetails(_label(el, length_scale), _material_density(el, legacy_densities))
        for ifc_class in REBAR_CLASSES
        for el in f.by_type(ifc_class)
    }


def _label(el: ifcopenshell.entity_instance, length_scale: float) -> str:
    el_type = element.get_type(el)
    grade = getattr(el, "SteelGrade", None) or getattr(el_type, "SteelGrade", None)
    attrs = (
        ("NominalDiameter",)
        if el.is_a("IfcReinforcingBar")
        else ("LongitudinalBarNominalDiameter", "TransverseBarNominalDiameter")
    )
    diameters = (getattr(el, attr, None) or getattr(el_type, attr, None) for attr in attrs)
    mm = " × ".join(f"{value * length_scale * 1000:g}" for value in diameters if value is not None)
    return " · ".join(part for part in (grade, f"{mm} mm" if mm else "") if part)


def _material_density(
    el: ifcopenshell.entity_instance, legacy_densities: Mapping[int, float | None]
) -> float | None:
    materials = element.get_materials(el)
    if len(materials) != 1:
        return None
    material = materials[0]
    prop = element.get_pset(material, "Pset_MaterialCommon", "MassDensity", verbose=True)
    value = prop["value"] if prop else legacy_densities.get(material.id())
    if not isinstance(value, int | float):
        return None
    explicit = unit.get_property_unit(el.file.by_id(prop["id"]), el.file) if prop else None
    density_unit = explicit or unit.get_project_unit(el.file, "MASSDENSITYUNIT")
    # IfcOpenShell's mass conversion uses grams, including mass-based derived units.
    density = value * unit.get_unit_scale(density_unit) / GRAMS_PER_KG if density_unit else value
    return density if math.isfinite(density) and density > 0 else None


def declared_mass(quantities: tuple[Quantity, ...]) -> Quantity | None:
    def priority(q: Quantity) -> int:
        name = q.name.casefold()
        return MASS_NAMES.index(name) if name in MASS_NAMES else len(MASS_NAMES)

    return min(
        (
            q
            for q in quantities
            if q.method == "qto"
            and (q.name.casefold() in MASS_NAMES or is_mass_unit(q.unit))
            and math.isfinite(q.si_value)
            and q.si_value >= 0
        ),
        key=priority,
        default=None,
    )


def is_mass_unit(raw: str | None) -> bool:
    return raw is not None and (raw.endswith("GRAM") or raw in {"POUND", "OUNCE", "TON"})


def mass_kg(q: Quantity) -> float:
    return q.si_value / GRAMS_PER_KG if q.unit else q.si_value
