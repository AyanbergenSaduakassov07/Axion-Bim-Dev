from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult

from .common import (
    ACCESSIBLE,
    BEDROOM,
    EGRESS_CORRIDOR,
    GROUP_ROOM,
    KITCHEN,
    PLAYROOM,
    PRESCHOOL_STANDARD,
    UNMATCHED,
    dimension,
    floor_area,
    labels,
    matches,
    missing,
    quantity_area,
    room_height,
    rule,
    space_width,
    undecided,
)
from .measure import checks
from .school import exit_width

GROUP_EXIT, GROUP_EXIT_LIMITS = "4.3.5", (0.9, 1.2, 15)
EGRESS, EGRESS_LIMITS = "4.3.6", (1.4, 1.6)
HEIGHT, HEIGHT_LIMITS = "4.1.4", (3.0, 6.0)
MAIN_CORRIDOR, MAIN_CORRIDOR_LIMITS = "4.4.1.21", (2.0, 2.45)
KITCHEN_AREA, KITCHEN_AREA_LIMITS = "4.4.3.9", (15.0,)
LIGHT, LIGHT_LIMITS = "4.4.4.18", (1 / 5,)
LIMITS = tuple(
    (f"{PRESCHOOL_STANDARD[0]} {clause}", limits)
    for clause, limits in (
        (GROUP_EXIT, GROUP_EXIT_LIMITS),
        (EGRESS, EGRESS_LIMITS),
        (HEIGHT, HEIGHT_LIMITS),
        (MAIN_CORRIDOR, MAIN_CORRIDOR_LIMITS),
        (KITCHEN_AREA, KITCHEN_AREA_LIMITS),
        (LIGHT, LIGHT_LIMITS),
    )
)

MAIN = ("main corridor", "основной коридор", "главный коридор", "негізгі дәліз")
SPECIAL_HALL = (
    "sports hall",
    "physical education hall",
    "music arena",
    "физкультурный зал",
    "зал арена",
    "дене шынықтыру залы",
    "музыка аренасы",
)
DAYLIT = GROUP_ROOM + BEDROOM + PLAYROOM
ORDINARY = DAYLIT + KITCHEN + EGRESS_CORRIDOR + MAIN + ("office", "кабинет", "кеңсе")


def _group_exit(door: entity_instance) -> CheckResult:
    base, occupied, persons = GROUP_EXIT_LIMITS
    return exit_width(door, GROUP_ROOM, persons, occupied, base)


def _egress(room: entity_instance) -> CheckResult:
    use = labels(room)
    if not matches(use, EGRESS_CORRIDOR):
        return UNMATCHED
    ordinary, accessible = EGRESS_LIMITS
    limit = accessible if matches(use, ACCESSIBLE) else ordinary
    return dimension(space_width(room), "м", minimum=limit)


def _height(room: entity_instance) -> CheckResult:
    use = labels(room)
    ordinary, hall = HEIGHT_LIMITS
    if matches(use, SPECIAL_HALL):
        return dimension(room_height(room), "м", minimum=hall)
    if matches(use, ORDINARY):
        return dimension(room_height(room), "м", minimum=ordinary)
    return UNMATCHED


def _main_corridor(room: entity_instance) -> CheckResult:
    if not matches(labels(room), MAIN):
        return UNMATCHED
    lower, upper = MAIN_CORRIDOR_LIMITS
    return dimension(space_width(room), "м", minimum=lower, maximum=upper)


def _kitchen_area(room: entity_instance) -> CheckResult:
    if not matches(labels(room), KITCHEN):
        return UNMATCHED
    return dimension(floor_area(room), "м²", minimum=KITCHEN_AREA_LIMITS[0])


def _light_ratio(room: entity_instance) -> CheckResult:
    if not matches(labels(room), DAYLIT):
        return UNMATCHED
    windows = {
        element
        for boundary in room.BoundedBy
        if boundary.PhysicalOrVirtualBoundary == "PHYSICAL"
        and boundary.InternalOrExternalBoundary == "EXTERNAL"
        and (element := boundary.RelatedBuildingElement) is not None
        and element.is_a("IfcWindow")
    }
    if not windows:
        return missing("windows:unknown", "наружные световые проёмы через IfcRelSpaceBoundary")
    floor, source = floor_area(room)
    if floor is None:
        return missing("measurement:unknown", source)
    glazing = [quantity_area(window, "Qto_WindowBaseQuantities", "GlazedArea")[0] for window in windows]
    if any(area is None for area in glazing):
        return missing("glazing:unknown", "GlazedArea для каждого связанного наружного окна")
    area = sum(a for a in glazing if a is not None)
    ratio = dimension(
        (area / floor, f"GlazedArea ({area:g} м²) / {source} ({floor:g} м²)"),
        "",
        minimum=LIGHT_LIMITS[0],
    )
    # КЕО (1,5 %, 1 %, 2,5 %, 2 %) needs a daylight calculation this rule cannot read
    daylight = undecided("КЕО по расчёту естественного освещения", "расчёт КЕО (1,5 % / 1 % / 2,5 % / 2 %)")
    return checks(ratio, daylight)


RULES = tuple(
    rule(PRESCHOOL_STANDARD, clause, name, ("preschool",), ifc_class, inputs, check)
    for clause, name, ifc_class, inputs, check in (
        (
            GROUP_EXIT,
            "Ширина двери выхода из групповой ячейки",
            "IfcDoor",
            ("IfcRelSpaceBoundary", "FireExit", "OccupancyNumber", "ClearWidth"),
            _group_exit,
        ),
        (EGRESS, "Ширина пути эвакуации в детском саду", "IfcSpace", ("Назначение", "ClearWidth"), _egress),
        (
            HEIGHT,
            "Высота помещений детского сада",
            "IfcSpace",
            ("Назначение", "FinishCeilingHeight"),
            _height,
        ),
        (
            MAIN_CORRIDOR,
            "Ширина основных коридоров детского сада",
            "IfcSpace",
            ("Назначение", "ClearWidth"),
            _main_corridor,
        ),
        (
            KITCHEN_AREA,
            "Площадь кухни детского сада",
            "IfcSpace",
            ("Назначение", "NetFloorArea"),
            _kitchen_area,
        ),
        (
            LIGHT,
            "Световой коэффициент основных помещений детского сада",
            "IfcSpace",
            ("IfcRelSpaceBoundary", "GlazedArea", "NetFloorArea"),
            _light_ratio,
        ),
    )
)
