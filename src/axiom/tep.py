"""Axiom's geometric comparison of declared and measured building indicators."""

from collections import defaultdict
from dataclasses import dataclass, field
from math import fsum, isfinite
from typing import Literal

import ifcopenshell.geom
import numpy as np
from ifcopenshell import entity_instance, file
from ifcopenshell.util.element import get_parent, get_predefined_type
from ifcopenshell.util.placement import get_local_placement
from ifcopenshell.util.shape import get_vertices
from ifcopenshell.util.unit import calculate_unit_scale, get_property_unit, get_unit_scale
from shapely import box, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from axiom.extract.extractor import EXCLUDED_CLASSES
from axiom.inspect import _property_definitions
from axiom.passport import containing_building
from axiom.quantities.geometry import plan_projection, plan_shape, space_footprint

TepStatus = Literal["agree", "differ", "not declared", "not measurable"]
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
        "Число этажей с элементами на отметке ≥ 0 м (Elevation или Z локального размещения).",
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
        "Сумма чистых площадей всех IfcSpace здания.",
        (("Pset_BuildingCommon", "NetPlannedArea"), ("Qto_BuildingBaseQuantities", "NetFloorArea")),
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
) -> TepItem:
    metric = _METRICS[key]
    declared = _values(entity, key, metric, scales)
    if value is None:
        status = "not measurable"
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
        f"Геометрический метод Axiom. {metric.method}{method_detail}",
        declared,
        status,
        metric.tolerance,
        entity.is_a(),
        entity.id(),
        entity.GlobalId,
        entity.Name,
    )


def _datum(storey: entity_instance, length_scale: float) -> float | None:
    if (value := _number(storey.Elevation)) is not None:
        return value * length_scale
    placement = storey.ObjectPlacement
    if placement is None:
        return None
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
    return _number(float(get_local_placement(storey.ObjectPlacement)[2, 3]) * length_scale)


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


def _slab_projection(
    slab: entity_instance,
    shape: ifcopenshell.ifcopenshell_wrapper.triangulation_element,
    vertices: np.ndarray,
    storey: _Storey,
    *,
    floor: bool,
) -> BaseGeometry | None:
    top = float(vertices[:, 2].max())
    storey.slab_top = top if storey.slab_top is None else min(storey.slab_top, top)
    plan = plan_projection(slab, shape, vertices[:, :2])
    if plan is None or plan.is_empty:
        return None
    if floor:
        storey.floors.append(plan)
    return plan


def _element_geometry(
    entity: entity_instance,
    storey: _Storey | None,
    slab_settings: ifcopenshell.geom.settings,
    bounds_settings: ifcopenshell.geom.settings,
) -> float | None:
    slab = storey is not None and entity.is_a("IfcSlab")
    floor = slab and get_predefined_type(entity) not in {"ROOF", "LANDING"}
    if storey is not None:
        storey.element_count += 1
        storey.floor_count += floor
    shape = plan_shape(entity, settings=slab_settings if slab else bounds_settings)
    if shape is None:
        return None
    vertices = get_vertices(shape.geometry)
    if not len(vertices) or not np.isfinite(vertices).all():
        return None
    minimum, maximum = vertices.min(axis=0), vertices.max(axis=0)
    if storey is not None:
        if slab:
            projection = _slab_projection(entity, shape, vertices, storey, floor=floor)
        elif (maximum[:2] > minimum[:2]).all():
            projection = box(*minimum[:2], *maximum[:2])
        else:
            projection = None
        if projection is not None:
            storey.projections.append(projection)
    return float(maximum[2])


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


def _outline(level: _Storey) -> list[BaseGeometry]:
    # Element bounding boxes overshoot on diagonal or long elements; floor slab outlines are the enclosure.
    return level.floors or level.projections


def _envelope(
    levels: list[_Storey],
    top: float | None,
) -> tuple[int | None, float | None, float | None, float | None]:
    populated = [level for level in levels if level.element_count]
    if not levels or any(level.datum is None for level in populated):
        return None, None, None, None
    occupied = sorted(populated, key=lambda level: level.datum)
    above = _above_ground(occupied, top)
    height = top - above[0].datum if above and top is not None and top >= above[0].datum else None
    footprint = _area([plan for level in above for plan in _outline(level)])
    # Merge levels with the same datum before multiplying. This avoids double counting split spatial records.
    bands = defaultdict(list)
    for level in occupied:
        bands[level.datum].extend(_outline(level))
    elevations = sorted(bands)
    volumes = []
    ceilings = [*elevations[1:], top] if elevations else []
    for bottom, ceiling in zip(elevations, ceilings, strict=True):
        area = _area(bands[bottom])
        volume = None if area is None or ceiling is None or ceiling < bottom else area * (ceiling - bottom)
        volumes.append(volume)
    return len(above), height, footprint, _sum(volumes)


def _space_items(
    model: file,
    storeys: dict[entity_instance, _Storey],
    building_by_storey: dict[entity_instance, entity_instance | None],
    buildings: dict[entity_instance, list[_Storey]],
    scales: dict[str, float],
) -> tuple[list[TepItem], dict[entity_instance, list[float | None]]]:
    items = []
    net = defaultdict(list)
    for space in model.by_type("IfcSpace"):
        storey = _parent_of(space, storeys)
        building = building_by_storey[storey] if storey is not None else _parent_of(space, buildings)
        plan = space_footprint(space)
        measured = plan.area if plan is not None and plan.area > 0 and isfinite(plan.area) else None
        if storey is not None:
            storeys[storey].space_count += 1
            if measured is not None:
                storeys[storey].space_plans.append(plan)
        if building is not None:
            net[building].append(measured)
        items.append(_item(space, "space_net_area", measured, scales))
    return items, net


def measure_tep(model: file) -> list[TepItem]:
    """Measure in SI, keeping only 2D projections and extrema between element tessellations."""
    scales = {unit: calculate_unit_scale(model, kind) for unit, kind in _UNIT_TYPE.items()}
    storeys = {entity: _Storey(_datum(entity, scales["m"])) for entity in model.by_type("IfcBuildingStorey")}
    buildings = {entity: [] for entity in model.by_type("IfcBuilding")}
    building_by_storey = {entity: containing_building(entity) for entity in storeys}
    for entity, building in building_by_storey.items():
        if building is not None:
            buildings[building].append(storeys[entity])
    tops = _building_tops(model, buildings, storeys, building_by_storey)
    space_items, net = _space_items(model, storeys, building_by_storey, buildings, scales)
    areas = {entity: level.gross() for entity, level in storeys.items()}
    items = []
    for building, levels in buildings.items():
        count, height, footprint, volume = _envelope(levels, tops.get(building))
        gross = _sum(
            [
                areas[entity][0]
                for entity, storey in storeys.items()
                if building_by_storey[entity] == building and (storey.floor_count or storey.space_count)
            ]
        )
        for key, value in (
            ("storeys", count),
            ("height", height),
            ("footprint", footprint),
            ("gross_area", gross),
            ("net_area", _sum(net[building])),
            ("volume", volume),
        ):
            items.append(_item(building, key, value, scales))
    for entity, storey in storeys.items():
        gross, detail = areas[entity]
        items.append(_item(entity, "storey_gross_area", gross, scales, detail))
        items.append(_item(entity, "elevation", storey.slab_top, scales))
    return [*items, *space_items]


def _building_tops(
    model: file,
    buildings: dict[entity_instance, list[_Storey]],
    storeys: dict[entity_instance, _Storey],
    building_by_storey: dict[entity_instance, entity_instance | None],
) -> dict[entity_instance, float]:
    slab_settings = ifcopenshell.geom.settings()
    slab_settings.set("use-world-coords", True)
    bounds_settings = ifcopenshell.geom.settings()
    bounds_settings.set("use-world-coords", True)
    # Bounding boxes retain the outer extents of elements with window and door voids.
    bounds_settings.set("disable-opening-subtractions", True)
    tops = {}
    for entity in model.by_type("IfcElement"):
        if any(entity.is_a(kind) for kind in EXCLUDED_CLASSES):
            continue
        storey = _parent_of(entity, storeys)
        building = building_by_storey[storey] if storey is not None else _parent_of(entity, buildings)
        if storey is None and building is None:
            continue
        top = _element_geometry(entity, storeys.get(storey), slab_settings, bounds_settings)
        if building is not None and top is not None:
            tops[building] = max(tops.get(building, top), top)
    return tops
