"""Axiom's geometric comparison of declared and measured building indicators."""

import logging
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from math import fsum, isfinite
from typing import Literal

import ifcopenshell.geom
import numpy as np
from ifcopenshell import entity_instance, file
from ifcopenshell.util.element import get_parent, get_predefined_type, get_pset
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.shape import get_vertices
from ifcopenshell.util.unit import calculate_unit_scale, get_property_unit, get_unit_scale
from shapely import box, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from axiom.extract.extractor import EXCLUDED_CLASSES, has_length_unit
from axiom.inspect import _property_definitions
from axiom.passport import containing_building
from axiom.quantities.geometry import plan_projection, plan_shape, space_footprint, worker_threads
from axiom.tep_kz import (
    KZ_METHOD,
    RULE_SETS,
    RuleSet,
    SpaceMeasure,
    classify_space,
    detect_rule_set,
    is_floor_void,
    is_projecting_slab,
    is_technical_storey,
    public_areas,
    residential_areas,
    space_text,
)

TepStatus = Literal["agree", "differ", "not declared", "not measurable"]
_AREA_RESOLUTION_M2 = 0.01
_VERTICAL_DATUM = (
    " Отметки по мировой оси Z относительно начала размещения IfcBuilding "
    "(при отсутствии размещения — ноль модели), без преобразования IfcMapConversion."
)
PENDING_SOURCE = (
    "СП РК для жилых зданий — общая площадь здания и этажей: границы обмера, включение технических "
    "этажей, балконов и лоджий изменят площадь этажей и суммарную площадь.",
    "СП РК для общественных зданий — общая, полезная и расчётная площадь: состав помещений, "
    "исключения и коэффициенты изменят площади помещений и их суммы по зданию.",
    "СП РК для жилых и общественных зданий — площадь застройки: контур, выступы и части на опорах "
    "изменят площадь застройки.",
    "СП РК для жилых и общественных зданий — строительный объём: границы наружного обмера и "
    "отдельный учёт надземной и подземной частей изменят оценку объёма.",
    "СП РК для жилых и общественных зданий — этажность и высота: определения уровня земли, "
    "учитываемых этажей и верхней точки изменят этажность и высоту.",
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TepDeclaration:
    value: float
    source: str


@dataclass(frozen=True)
class TepItem:
    key: str
    label: str
    measured: float | None
    unit: str
    method: str
    declared: tuple[TepDeclaration, ...]
    status: TepStatus
    tolerance: float
    ifc_class: str
    step_id: int
    global_id: str | None
    name: str | None


@dataclass(frozen=True)
class _Metric:
    label: str
    unit: str
    tolerance: float
    method: str
    paths: tuple[tuple[str, str], ...] = ()


_METRICS = {
    "storeys": _Metric(
        "Надземные этажи",
        "1",
        0,
        "Число надземных этажей с элементами. Отметки из размещения этажа или IfcBuildingStorey.Elevation.",
        (("Pset_BuildingCommon", "NumberOfStoreys"),),
    ),
    "height": _Metric(
        "Высота здания",
        "m",
        0.10,
        "Верхняя точка элементов минус отметка нижнего надземного этажа с элементами.",
        (("Qto_BuildingBaseQuantities", "Height"), ("Qto_BuildingBaseQuantities", "GrossHeight")),
    ),
    "footprint": _Metric(
        "Площадь застройки",
        "m²",
        1.0,
        "Объединение проекций элементов надземных этажей: "
        "контуры плит и габаритные прямоугольники остальных элементов.",
        (("Qto_BuildingBaseQuantities", "GrossFootprintArea"),),
    ),
    "gross_area": _Metric(
        "Площадь этажей, суммарная",
        "m²",
        1.0,
        "Сумма площадей этажей с плитами перекрытия или помещениями.",
        (("Pset_BuildingCommon", "GrossPlannedArea"), ("Qto_BuildingBaseQuantities", "GrossFloorArea")),
    ),
    "storey_gross_area": _Metric(
        "Площадь этажа",
        "m²",
        1.0,
        "Объединение проекций плит перекрытия. На этаже без таких плит — объединение проекций помещений.",
        (("Qto_BuildingStoreyBaseQuantities", "GrossFloorArea"),),
    ),
    "net_area": _Metric(
        "Чистая площадь помещений, суммарная",
        "m²",
        1.0,
        "Сумма чистых площадей IfcSpace здания без явно обозначенных пустот вне контура перекрытия этажа.",
        (("Pset_BuildingCommon", "NetPlannedArea"), ("Qto_BuildingBaseQuantities", "NetFloorArea")),
    ),
    "net_area_excess": _Metric(
        "Превышение чистой площади над площадью этажей",
        "m²",
        _AREA_RESOLUTION_M2,
        "Чистая площадь помещений минус геометрическая площадь этажей по базовому методу Axiom.",
    ),
    "space_net_area": _Metric(
        "Чистая площадь помещения",
        "m²",
        0.10,
        "Площадь контура IfcSpace (FootPrint или объединение проекций треугольников тела).",
        (
            ("Pset_SpaceCommon", "NetFloorArea"),
            ("Pset_SpaceCommon", "NetPlannedArea"),
            ("Qto_SpaceBaseQuantities", "NetFloorArea"),
        ),
    ),
    "volume": _Metric(
        "Строительный объём",
        "m³",
        5.0,
        "Сумма произведений площади проекций элементов "
        "этажа на высоту до следующего этажа; для верхнего — до верхней точки элементов.",
        (("Qto_BuildingBaseQuantities", "GrossVolume"),),
    ),
    "useful_area": _Metric("Полезная площадь", "m²", 1.0, "Сумма площадей помещений по классам IfcSpace."),
    "design_area": _Metric("Расчётная площадь", "m²", 1.0, "Сумма площадей помещений по классам IfcSpace."),
    "open_area": _Metric("Площадь открытых помещений с коэффициентами", "m²", 1.0, "Сумма по IfcSpace."),
    "volume_above": _Metric("Строительный объём, надземная часть", "m³", 5.0, "Объём выше ±0.000."),
    "volume_below": _Metric("Строительный объём, подземная часть", "m³", 5.0, "Объём ниже ±0.000."),
    "elevation": _Metric("Отметка этажа", "m", 0.02, "Самая низкая из верхних точек плит этажа."),
}
_UNIT_TYPE = {"m": "LENGTHUNIT", "m²": "AREAUNIT", "m³": "VOLUMEUNIT"}


def _number(value: object) -> float | None:
    return float(value) if type(value) in (float, int) and isfinite(value) else None


def _values(
    entity: entity_instance, key: str, metric: _Metric, scales: dict[str, float]
) -> tuple[TepDeclaration, ...]:
    scale = scales.get(metric.unit, 1.0)
    if key == "elevation":
        value = _number(entity.Elevation)
        return () if value is None else (TepDeclaration(value * scale, "IfcBuildingStorey.Elevation"),)
    values = []
    paths = {(name, field) for name, field in metric.paths}
    legacy = {field for name, field in paths if name.startswith("Qto_")}
    for definition in _property_definitions(entity):
        name = definition.Name
        if definition.is_a("IfcElementQuantity"):
            members = (q for q in definition.Quantities or () if q.is_a("IfcPhysicalSimpleQuantity"))
            candidates = ((q, q[3]) for q in members)
        elif definition.is_a("IfcPropertySet"):
            members = (p for p in definition.HasProperties or () if p.is_a("IfcPropertySingleValue"))
            candidates = ((p, p.NominalValue.wrappedValue) for p in members if p.NominalValue is not None)
        else:
            continue
        for prop, raw in candidates:
            if (name, prop.Name) not in paths and (name != "BaseQuantities" or prop.Name not in legacy):
                continue
            value = _number(raw)
            if value is None:
                continue
            explicit_unit = get_property_unit(prop, entity.file, use_cache=True)
            factor = get_unit_scale(explicit_unit) if explicit_unit is not None else scale
            if isfinite(value * factor):
                values.append(TepDeclaration(value * factor, f"{name}.{prop.Name}"))
    return tuple(sorted(values, key=lambda v: (v.source, v.value)))


def _item(
    entity: entity_instance,
    key: str,
    value: float | None,
    scales: dict[str, float],
    method_detail: str = "",
    *,
    head: str | None = None,
) -> TepItem:
    metric = _METRICS[key]
    declared = _values(entity, key, metric, scales)
    if value is None:
        status = "not measurable"
    elif key == "net_area_excess":
        status = "differ"
    elif not declared:
        status = "not declared"
    elif any(abs(v.value - value) > metric.tolerance + 1e-9 for v in declared):
        status = "differ"
    else:
        status = "agree"
    return TepItem(
        key,
        metric.label,
        value,
        metric.unit,
        f"{head or 'Геометрический метод Axiom. ' + metric.method}{method_detail}",
        declared,
        status,
        metric.tolerance,
        entity.is_a(),
        entity.id(),
        entity.GlobalId,
        entity.Name,
    )


def _placement_z(placement: entity_instance, length_scale: float) -> float | None:
    root = placement
    seen = set()
    while placement is not None:
        if (
            placement in seen
            or not placement.is_a("IfcLocalPlacement")
            or placement.RelativePlacement is None
        ):
            return None
        seen.add(placement)
        placement = placement.PlacementRelTo
    return _number(float(get_local_placement(root)[2, 3]) * length_scale)


def _relative_z(z: float | None, zero: float | None) -> float | None:
    return z - zero if z is not None and zero is not None else None


def _datum(storey: entity_instance, length_scale: float, zero: float | None) -> float | None:
    if zero is None:
        return None
    if storey.ObjectPlacement is not None:
        return _relative_z(_placement_z(storey.ObjectPlacement, length_scale), zero)
    value = _number(storey.Elevation)
    return value * length_scale if value is not None else None


def _parent_of(entity: entity_instance, targets: dict[entity_instance, object]) -> entity_instance | None:
    seen = {entity}
    parent = get_parent(entity)
    while parent is not None and parent not in seen:
        if parent in targets:
            return parent
        seen.add(parent)
        parent = get_parent(parent)
    return None


@dataclass
class _Storey:
    datum: float | None
    element_count: int = 0
    projections: list[BaseGeometry] = field(default_factory=list)
    floors: list[BaseGeometry] = field(default_factory=list)
    floor_count: int = 0
    space_plans: list[BaseGeometry] = field(default_factory=list)
    space_count: int = 0
    slab_top: float | None = None
    name: str = ""
    projecting: list[BaseGeometry] = field(default_factory=list)  # balcony, porch and similar slabs
    ext_walls: list[BaseGeometry] = field(default_factory=list)  # IsExternal wall plans

    def inner_gross(self) -> tuple[float | None, str]:
        """СП РК 3.02-107 Б.1: slab outline inside external walls, projecting slabs out (Б.4)."""
        keep = [plan for plan in self.floors if not any(plan is skipped for skipped in self.projecting)]
        if not self.floor_count or len(self.floors) != self.floor_count or not keep:
            return None, " Не определена: на этаже нет плит перекрытия."
        if not self.ext_walls:
            return None, " Не определена: наружные стены (Pset_WallCommon.IsExternal) на этаже не заданы."
        try:
            plan = union_all(keep)
            value = plan.area - plan.intersection(union_all(self.ext_walls)).area
        except GEOSException:
            return None, ""
        return (
            value if isfinite(value) and value > 0 else None
        ), " Источник измерения — плиты и наружные стены."

    def gross(self) -> tuple[float | None, str]:
        if self.floor_count:
            value = _area(self.floors) if len(self.floors) == self.floor_count else None
            return value, " Источник измерения — плиты."
        value = _area(self.space_plans) if len(self.space_plans) == self.space_count else None
        return value, " Источник измерения — помещения." if self.space_count else ""


def _area(plans: list[BaseGeometry]) -> float | None:
    if not plans:
        return None
    try:
        value = union_all(plans).area
    except GEOSException:
        return None
    return value if isfinite(value) and value > 0 else None


def _is_external_wall(entity: entity_instance) -> bool:
    return (
        entity.is_a("IfcWall")
        and get_pset(entity, "Pset_WallCommon", "IsExternal") is True
        or entity.is_a("IfcCurtainWall")
    )


@dataclass(frozen=True)
class _Measure:
    """What one element contributes; applied to its storey later, in element order."""

    top: float
    projection: BaseGeometry | None = None
    slab_top: float | None = None
    floor_plan: BaseGeometry | None = None
    projecting: bool = False
    wall_plan: BaseGeometry | None = None


def _measure(
    entity: entity_instance,
    shape: ifcopenshell.ifcopenshell_wrapper.triangulation_element | None,
    *,
    slab: bool,
    floor: bool,
    collect_walls: bool,
    in_storey: bool,
) -> _Measure | None:
    """Pure: reads the shape and entity only, so it can run as each shape arrives."""
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry)
    if not len(vertices) or not np.isfinite(vertices).all():
        return None
    minimum, maximum = vertices.min(axis=0), vertices.max(axis=0)
    top = float(maximum[2])
    if not in_storey:
        return _Measure(top)
    wall_plan = None
    if collect_walls and _is_external_wall(entity):
        wall_plan = plan_projection(entity, shape, vertices[:, :2])
        if wall_plan is not None and wall_plan.is_empty:
            wall_plan = None
    if slab:
        plan = plan_projection(entity, shape, vertices[:, :2])
        if plan is None or plan.is_empty:
            return _Measure(top, slab_top=top, wall_plan=wall_plan)
        return _Measure(
            top,
            plan,
            slab_top=top,
            floor_plan=plan if floor else None,
            projecting=floor and is_projecting_slab(entity),
            wall_plan=wall_plan,
        )
    projection = box(*minimum[:2], *maximum[:2]) if (maximum[:2] > minimum[:2]).all() else None
    return _Measure(top, projection, wall_plan=wall_plan)


def _apply(storey: _Storey, m: _Measure) -> None:
    if m.wall_plan is not None:
        storey.ext_walls.append(m.wall_plan)
    if m.slab_top is not None:
        storey.slab_top = m.slab_top if storey.slab_top is None else min(storey.slab_top, m.slab_top)
    if m.floor_plan is not None:
        storey.floors.append(m.floor_plan)
        if m.projecting:
            storey.projecting.append(m.floor_plan)
    if m.projection is not None:
        storey.projections.append(m.projection)


def _sum(values: list[float | None]) -> float | None:
    return fsum(values) if values and all(v is not None for v in values) else None


# СП РК 3.02-101-2012 Прил. А А.5: a plinth storey counts as above ground when the top of its
# overlying slab is at least 2 m above the mean ground mark. shortcut: ±0.000 stands in for the
# ground mark (IFC has none); upgrade when the site ground elevation is captured.
PLINTH_SLAB_ABOVE_GROUND_M = 2.0


def _above_ground(occupied: list[_Storey], top: float | None) -> list[_Storey]:
    datums = sorted({level.datum for level in occupied})
    ceiling = dict(zip(datums, [*datums[1:], top], strict=True))
    return [
        level
        for level in occupied
        if level.datum >= -1e-9
        or (ceiling[level.datum] is not None and ceiling[level.datum] >= PLINTH_SLAB_ABOVE_GROUND_M - 1e-9)
    ]


def _outline(level: _Storey, *, drop_projecting: bool = False) -> list[BaseGeometry]:
    # Element bounding boxes overshoot on diagonal or long elements; floor slab outlines are the enclosure.
    if drop_projecting and level.floors:
        return [plan for plan in level.floors if not any(plan is skipped for skipped in level.projecting)]
    return level.floors or level.projections


@dataclass(frozen=True)
class _Envelope:
    storeys: int | None = None
    height: float | None = None
    footprint: float | None = None
    volume: float | None = None
    above: float | None = None
    below: float | None = None
    notes: str = ""


def _volume_bands(
    bands: dict[float, list[BaseGeometry]], top: float | None
) -> list[tuple[float, float | None, float | None]]:
    elevations = sorted(bands)
    ceilings = [*elevations[1:], top] if elevations else []
    result = []
    for bottom, ceiling in zip(elevations, ceilings, strict=True):
        area = _area(bands[bottom])
        usable = area is not None and ceiling is not None and ceiling >= bottom
        result.append((bottom, ceiling, area * (ceiling - bottom) if usable else None))
    return result


def _split_volume(
    bands: dict[float, list[BaseGeometry]], top: float | None
) -> tuple[float | None, float | None]:
    """Volume above and below ±0.000, each from the finished floor of its storeys (А.6, Б.6)."""
    above, below = [], []
    for bottom, ceiling, volume in _volume_bands(bands, top):
        if volume is None or ceiling is None:
            above.append(None)
            below.append(None)
            continue
        thickness = ceiling - bottom
        share_above = max(ceiling - max(bottom, 0.0), 0.0) / thickness if thickness > 0 else 0.0
        above.append(volume * share_above)
        below.append(volume * (1 - share_above))
    return _sum(above), _sum(below)


def _envelope(levels: list[_Storey], top: float | None, rule_set: RuleSet = "axiom") -> _Envelope:
    populated = [level for level in levels if level.element_count]
    if not populated or any(level.datum is None for level in populated):
        return _Envelope()
    occupied = sorted(populated, key=lambda level: level.datum)
    above = _above_ground(occupied, top)
    notes = ""
    if rule_set == "kz_public" and above and is_technical_storey(above[-1].name):
        # Б.8: a technical storey above the top storey is not counted.
        notes = f" Технический этаж над верхним не учтён: {above[-1].name}."
        above = above[:-1]
    height = top - above[0].datum if above and top is not None and top >= above[0].datum else None
    footprint = _area([plan for level in above for plan in _outline(level)])
    # Merge levels with the same datum before multiplying. This avoids double counting split spatial records.
    kz = rule_set != "axiom"
    bands = defaultdict(list)
    for level in occupied:
        bands[level.datum].extend(_outline(level, drop_projecting=kz))
    volume = _sum([v for _, _, v in _volume_bands(bands, top)])
    above_volume, below_volume = _split_volume(bands, top) if kz else (None, None)
    return _Envelope(len(above), height, footprint, volume, above_volume, below_volume, notes)


def _clear_height(space: entity_instance) -> float | None:
    shape = plan_shape(space)
    vertices = get_vertices(shape.geometry) if shape is not None else ()
    if not len(vertices) or not np.isfinite(vertices).all():
        return None
    return float(vertices[:, 2].max() - vertices[:, 2].min())


def _is_unsupported_void(space: entity_instance, plan: BaseGeometry, level: _Storey) -> bool:
    if not level.floors or len(level.floors) != level.floor_count or not is_floor_void(space):
        return False
    try:
        return plan.intersection(union_all(level.floors)).area <= _AREA_RESOLUTION_M2
    except GEOSException:
        return False


def _space_items(
    model: file,
    storeys: dict[entity_instance, _Storey],
    building_by_storey: dict[entity_instance, entity_instance | None],
    buildings: dict[entity_instance, list[_Storey]],
    scales: dict[str, float],
    *,
    kz_buildings: set[entity_instance],
) -> tuple[
    list[TepItem], dict[entity_instance, list[float | None]], dict[entity_instance, list[SpaceMeasure]]
]:
    items = []
    net = defaultdict(list)
    rows = defaultdict(list)
    for space in model.by_type("IfcSpace"):
        if get_pset(space, "Pset_SpaceCommon", "Category") == "Areas":
            continue  # Revit area-scheme zone (BTA etc.), overlaps the rooms; not a room
        storey = _parent_of(space, storeys)
        building = building_by_storey[storey] if storey is not None else _parent_of(space, buildings)
        plan = space_footprint(space)
        measured = plan.area if plan is not None and plan.area > 0 and isfinite(plan.area) else None
        if storey is not None and measured is not None and _is_unsupported_void(space, plan, storeys[storey]):
            items.append(_item(space, "space_net_area", measured, scales, " Пустота вне перекрытия этажа."))
            continue
        if storey is not None:
            storeys[storey].space_count += 1
            if measured is not None:
                storeys[storey].space_plans.append(plan)
        if building is not None:
            net[building].append(measured)
            if building in kz_buildings:
                kind = classify_space(space)
                height = _clear_height(space) if kind == "attic" else None
                rows[building].append(SpaceMeasure(kind, measured, " ".join(space_text(space)), height))
        items.append(_item(space, "space_net_area", measured, scales))
    return items, net, rows


def _resolve_rule_sets(
    buildings: dict[entity_instance, list[_Storey]], rule_set: str | None, building_use: str | None
) -> dict[entity_instance, tuple[RuleSet, str]]:
    if rule_set is not None and rule_set not in RULE_SETS:
        raise ValueError(f"unknown rule_set {rule_set!r}; expected one of {', '.join(RULE_SETS)}")
    return {b: (rule_set, "") if rule_set else detect_rule_set(b, building_use) for b in buildings}


def _kz_items(
    building: entity_instance,
    rule_set: RuleSet,
    envelope: _Envelope,
    levels: list[_Storey],
    rows: list[SpaceMeasure],
) -> list[tuple[str, float | None, str]]:
    """Clause-specific values with their method details: (key, value, detail)."""
    areas = residential_areas(rows) if rule_set == "kz_residential" else public_areas(rows)
    ground = (
        " Допущение: средняя планировочная отметка земли = ±0.000; IfcSite.RefElevation и рельеф её "
        "не задают (нужен ввод), цокольный этаж проверяется по верху следующей отметки."
    )
    values = [
        ("storeys", envelope.storeys, ground + envelope.notes),
        ("footprint", envelope.footprint, ""),
        (
            "volume",
            envelope.volume,
            " Выступающие плиты определяются по названию (балкон, терраса, портик, крыльцо).",
        ),
        ("volume_above", envelope.above, ""),
        ("volume_below", envelope.below, ""),
        *((key, value, detail) for key, (value, detail) in areas.items()),
    ]
    if rule_set == "kz_public":
        populated = [level for level in levels if level.floor_count or level.space_count]
        parts = [level.inner_gross() for level in populated]
        reasons = sorted({note.strip() for value, note in parts if value is None and note})
        values.append(
            (
                "gross_area",
                _sum([value for value, _ in parts]),
                f" Этажей: {len(populated)}. {' '.join(reasons)}",
            )
        )
    return values


def measure_tep(
    model: file, rule_set: str | None = None, *, building_use: str | None = None
) -> list[TepItem]:
    """Measure in SI, keeping only 2D projections and extrema between element tessellations.

    rule_set: "axiom" (own method), "kz_residential" (СП РК 3.02-101-2012 Прил. А) or "kz_public"
    (СП РК 3.02-107-2014* Прил. Б). None picks one per building from its declared use or the project setting.
    A model without a declared length unit has no measurable or comparable values: returns [].
    """
    if not has_length_unit(model):
        return []
    scales = {unit: calculate_unit_scale(model, kind) for unit, kind in _UNIT_TYPE.items()}
    buildings = {entity: [] for entity in model.by_type("IfcBuilding")}
    building_by_storey = {
        entity: containing_building(entity) for entity in model.by_type("IfcBuildingStorey")
    }
    zeros = {
        entity: _placement_z(entity.ObjectPlacement, scales["m"]) if entity.ObjectPlacement else 0.0
        for entity in buildings
    }
    storeys = {}
    for entity, building in building_by_storey.items():
        level = _Storey(_datum(entity, scales["m"], zeros.get(building, 0.0)), name=entity.Name or "")
        storeys[entity] = level
        if building in buildings:
            buildings[building].append(level)
    resolved = _resolve_rule_sets(buildings, rule_set, building_use)
    kz_buildings = {b for b, (chosen, _) in resolved.items() if chosen != "axiom"}
    wall_buildings = {b for b, (chosen, _) in resolved.items() if chosen == "kz_public"}
    tops = _building_tops(model, buildings, storeys, building_by_storey, wall_buildings)
    space_items, net, rows = _space_items(
        model, storeys, building_by_storey, buildings, scales, kz_buildings=kz_buildings
    )
    areas = {entity: level.gross() for entity, level in storeys.items()}
    items = []
    for building, levels in buildings.items():
        chosen, note = resolved[building]
        envelope = _envelope(levels, _relative_z(tops.get(building), zeros[building]), chosen)
        gross = _sum(
            [
                areas[entity][0]
                for entity, storey in storeys.items()
                if building_by_storey[entity] == building and (storey.floor_count or storey.space_count)
            ]
        )
        net_area = _sum(net[building])
        values = {
            "storeys": (envelope.storeys, note),
            "height": (envelope.height, note),
            "footprint": (envelope.footprint, note),
            "gross_area": (gross, note),
            "net_area": (net_area, note),
            "volume": (envelope.volume, note),
        }
        if chosen != "axiom":
            values |= {
                key: (value, detail + note)
                for key, value, detail in _kz_items(building, chosen, envelope, levels, rows[building])
            }
        if net_area is not None and gross is not None and net_area - gross > _AREA_RESOLUTION_M2:
            values["net_area_excess"] = (net_area - gross, "")
        for key, (value, detail) in values.items():
            ref = KZ_METHOD.get(chosen, {}).get(key)
            head = f"Геометрический метод Axiom по {ref[0]}. {ref[1]}" if ref else None
            datum_note = (
                _VERTICAL_DATUM
                if key in {"storeys", "height", "footprint", "volume", "volume_above", "volume_below"}
                else ""
            )
            items.append(_item(building, key, value, scales, detail + datum_note, head=head))
    for entity, storey in storeys.items():
        gross, detail = areas[entity]
        head = None
        chosen, note = resolved.get(building_by_storey[entity], ("axiom", ""))
        if chosen == "kz_public":
            gross, detail = storey.inner_gross()
            head = "Геометрический метод Axiom по " + " ".join(KZ_METHOD["kz_public"]["storey_gross_area"])
            head += ". "
            detail += note
        items.append(_item(entity, "storey_gross_area", gross, scales, detail, head=head))
        elevation = _relative_z(storey.slab_top, zeros.get(building_by_storey[entity], 0.0))
        items.append(_item(entity, "elevation", elevation, scales, _VERTICAL_DATUM))
    return [*items, *space_items]


def _building_tops(
    model: file,
    buildings: dict[entity_instance, list[_Storey]],
    storeys: dict[entity_instance, _Storey],
    building_by_storey: dict[entity_instance, entity_instance | None],
    wall_buildings: set[entity_instance],
) -> dict[entity_instance, float]:
    slab_settings = ifcopenshell.geom.settings()
    slab_settings.set("use-world-coords", True)
    bounds_settings = ifcopenshell.geom.settings()
    bounds_settings.set("use-world-coords", True)
    # Bounding boxes retain the outer extents of elements with window and door voids.
    bounds_settings.set("disable-opening-subtractions", True)
    scoped = []
    for entity in model.by_type("IfcElement"):
        if any(entity.is_a(kind) for kind in EXCLUDED_CLASSES):
            continue
        storey = _parent_of(entity, storeys)
        building = building_by_storey[storey] if storey is not None else _parent_of(entity, buildings)
        if storey is not None or building is not None:
            scoped.append((entity, storeys.get(storey), building))
    slab_ids = {e.id() for e, level, _ in scoped if level is not None and e.is_a("IfcSlab")}

    def flags(entity: entity_instance, level: _Storey | None, building: entity_instance | None) -> dict:
        slab = level is not None and entity.id() in slab_ids
        return {
            "slab": slab,
            "floor": slab and get_predefined_type(entity) not in {"ROOF", "LANDING"},
            "collect_walls": building in wall_buildings,
            "in_storey": level is not None,
        }

    # Measure each shape as it arrives and drop it, so only small plans stay in memory.
    by_id = {e.id(): (e, level, building) for e, level, building in scoped}
    measured: dict[int, _Measure | None] = {}
    for settings, wanted in (
        (slab_settings, [e for e, _, _ in scoped if e.id() in slab_ids]),
        (bounds_settings, [e for e, _, _ in scoped if e.id() not in slab_ids]),
    ):
        for shape in _tessellate(model, wanted, settings):
            entity, level, building = by_id[shape.id]
            measured[shape.id] = _measure(entity, shape, **flags(entity, level, building))
    tops = {}
    for entity, level, building in scoped:
        f = flags(entity, level, building)
        if level is not None:
            level.element_count += 1
            level.floor_count += f["floor"]
        if entity.id() in measured:
            m = measured[entity.id()]
        else:  # the iterator skipped it: per-element path keeps the warning and None result
            shape = plan_shape(entity, settings=slab_settings if f["slab"] else bounds_settings)
            m = _measure(entity, shape, **f)
        if m is None:
            continue
        if level is not None:
            _apply(level, m)
        if building is not None:
            tops[building] = max(tops.get(building, m.top), m.top)
    return tops


TESSELLATION_CHUNK = 2000


def _tessellate(
    model: file, entities: list[entity_instance], settings: ifcopenshell.geom.settings
) -> Iterator[ifcopenshell.ifcopenshell_wrapper.triangulation_element]:
    """Shapes built on several cores, one bounded chunk of elements per iterator. Elements it cannot
    tessellate are not yielded: the caller falls back to plan_shape."""
    entities = [e for e in entities if e.Representation is not None]
    for start in range(0, len(entities), TESSELLATION_CHUNK):
        chunk = entities[start : start + TESSELLATION_CHUNK]
        it = ifcopenshell.geom.iterator(settings, model, worker_threads(), include=chunk)
        if not it.initialize():
            log.warning("TEP: parallel tessellation found no shapes in a chunk of %d elements", len(chunk))
            continue
        while True:
            yield it.get()
            if not it.next():
                break
