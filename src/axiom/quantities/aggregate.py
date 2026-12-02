"""Quantity take-off totals and ranges per group (P07). Geometry volumes are passed in.

Rows are keyed by (group, qto, quantity, method): a total never mixes Qto sets or methods (qto|geometry).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from axiom.extract.snapshot import Element, Snapshot
from axiom.quantities.plausibility import quantity_issues
from axiom.quantities.rebar import (
    REBAR_CLASSES,
    STEEL_DENSITY_ASSUMPTION,
    STEEL_DENSITY_KG_M3,
    RebarDetails,
    declared_mass,
    is_mass_unit,
    mass_kg,
)

Method = Literal["qto", "geometry"]
RowKey = tuple[str, str, str, str]
GEOMETRY_QTO = "(geometry)"
REBAR_QTO = "(rebar)"
NONE = "(none)"
SI_UNITS = (("CUBIC_", "m3"), ("SQUARE_", "m2"))
# Perimeter is an element boundary, so adjacent elements can share edges.
NON_ADDITIVE = frozenset({"height", "width", "depth", "thickness", "perimeter"})


@dataclass(frozen=True)
class QuantityRow:
    group: str
    qto: str
    quantity: str
    method: Method
    unit: str | None  # SI unit of the total or bounds
    total: float | None
    count: int  # elements contributing
    missing: tuple[str, ...]  # GlobalIds in the group, of a class that carries this quantity, without a value
    min: float | None = None
    max: float | None = None
    suspect: bool = False
    suspect_reason: str | None = None
    assumption: str | None = None


@dataclass(frozen=True)
class QuantityDelta:
    group: str
    qto: str
    quantity: str
    method: Method
    unit: str | None
    old: float | None
    new: float | None


@dataclass
class _RowValues:
    unit: str | None
    values: dict[int, float] = field(default_factory=dict)
    suspects: dict[int, tuple[str, ...]] = field(default_factory=dict)
    assumed_density: bool = False


def si_unit(raw: str | None) -> str | None:
    """si_value is already scaled to SI by the extractor; this only names the unit."""
    if raw is None:
        return None
    for prefix, unit in SI_UNITS:
        if prefix in raw or prefix.replace("_", " ") in raw:
            return unit
    if raw.endswith("METRE") or raw in {"FOOT", "INCH", "YARD", "MILE"}:
        return "m"
    return "kg" if is_mass_unit(raw) else raw


GROUPS = ("class", "storey", "material", "classification", "property")


def _property_group(element: Element, pset: str, prop: str) -> str:
    value = next((p.value for p in element.properties if (p.pset, p.name) == (pset, prop)), None)
    return NONE if value is None else str(value)


def _grouper(snap: Snapshot, by: str, pset: str | None, prop: str | None) -> Callable[[Element], str]:
    if by == "property":
        if pset is None or prop is None or not pset.strip() or not prop.strip():
            raise ValueError("pset and prop are required when by=property")
        return lambda e: _property_group(e, pset, prop)
    if by not in GROUPS:
        raise ValueError(f"unknown grouping {by!r}; use one of {', '.join(GROUPS)}")
    storeys = {n.global_id: n.name or n.global_id for n in snap.spatial}
    return {
        "class": lambda e: e.ifc_class,
        "storey": lambda e: storeys.get(e.storey_global_id or "", NONE),
        "material": lambda e: " + ".join(sorted({m.name for m in e.materials})) or NONE,
        "classification": lambda e: (
            ", ".join(sorted(f"{c.system or '?'}:{c.identification or '?'}" for c in e.classifications))
            or NONE
        ),
    }[by]


def aggregate(
    snap: Snapshot,
    by: str = "class",
    geometry: Mapping[int, float] | None = None,
    *,
    include_suspect: bool = False,
    rebar: Mapping[int, RebarDetails] | None = None,
    pset: str | None = None,
    prop: str | None = None,
) -> tuple[QuantityRow, ...]:
    """Aggregate Qto, geometry volume and reinforcement mass without mixing measurement methods."""
    group_of = _grouper(snap, by, pset, prop)
    rows: dict[RowKey, _RowValues] = {}
    members: dict[tuple[str, str], set[int]] = defaultdict(set)
    for e in snap.elements:
        group, step_id = group_of(e), e.step_id
        members[group, e.ifc_class].add(step_id)
        issues = quantity_issues(e, geometry, snap.meta.schema_name)
        for q in e.quantities:
            key = (group, q.qto, q.name, q.method)
            row = rows.setdefault(key, _RowValues(si_unit(q.unit)))
            row.values[step_id] = mass_kg(q) if is_mass_unit(q.unit) else q.si_value
            if q in issues:
                row.suspects[step_id] = tuple(issue.message for issue in issues[q])
        volume = geometry.get(step_id) if geometry is not None else None
        if volume is not None:
            key = (group, GEOMETRY_QTO, "Volume", "geometry")
            rows.setdefault(key, _RowValues("m3")).values[step_id] = volume
        if e.ifc_class in REBAR_CLASSES:
            details = rebar.get(step_id, RebarDetails()) if rebar else RebarDetails()
            mass_group = f"{group} · {details.label}" if by != "property" and details.label else group
            members[mass_group, e.ifc_class].add(step_id)
            mass = declared_mass(tuple(q for q in e.quantities if include_suspect or q not in issues))
            if mass is not None:
                key = (mass_group, REBAR_QTO, "Mass", "qto")
                row = rows.setdefault(key, _RowValues("kg"))
                row.values[step_id] = mass_kg(mass)
                if mass in issues:
                    row.suspects[step_id] = tuple(issue.message for issue in issues[mass])
            elif volume is not None and volume > 0:
                key = (mass_group, REBAR_QTO, "Mass", "geometry")
                density = details.density or STEEL_DENSITY_KG_M3
                row = rows.setdefault(key, _RowValues("kg"))
                row.values[step_id] = volume * density
                row.assumed_density |= details.density is None
    elements = {e.step_id: e for e in snap.elements}
    return tuple(_row(k, row, include_suspect, members, elements) for k, row in sorted(rows.items()))


def _row(
    key: RowKey,
    row: _RowValues,
    include_suspect: bool,
    members: Mapping[tuple[str, str], set[int]],
    elements: Mapping[int, Element],
) -> QuantityRow:
    group, qto, name, method = key
    vals, suspects, unit = row.values, row.suspects, row.unit
    pool = set().union(*(members[group, cls] for cls in {elements[i].ifc_class for i in vals}))
    missing = tuple(sorted({elements[i].global_id for i in pool - vals.keys()}))
    measures = [v for i, v in vals.items() if include_suspect or i not in suspects]
    additive = name.casefold() not in NON_ADDITIVE
    reason = None
    if suspects:
        summary = f"{len(suspects)} suspect element(s)"
        if additive:
            subtotal = f"{math.fsum(vals[i] for i in suspects):,.2f}"
            summary += f" ({subtotal}{' ' + unit if unit else ''})"
        reasons = {reason for messages in suspects.values() for reason in messages}
        reason = ". ".join((summary, *sorted(reasons)))
    return QuantityRow(
        group,
        qto,
        name,
        method,
        unit,
        math.fsum(measures) if additive and measures else None,
        len(measures),
        missing,
        min(measures, default=None) if not additive else None,
        max(measures, default=None) if not additive else None,
        bool(suspects),
        reason,
        STEEL_DENSITY_ASSUMPTION if row.assumed_density else None,
    )


def quantity_delta(old: tuple[QuantityRow, ...], new: tuple[QuantityRow, ...]) -> tuple[QuantityDelta, ...]:
    a = {(r.group, r.qto, r.quantity, r.method): r for r in old}
    b = {(r.group, r.qto, r.quantity, r.method): r for r in new}
    return tuple(
        QuantityDelta(
            *k, (b.get(k) or a[k]).unit, a[k].total if k in a else None, b[k].total if k in b else None
        )
        for k in sorted(a.keys() | b.keys())
    )
