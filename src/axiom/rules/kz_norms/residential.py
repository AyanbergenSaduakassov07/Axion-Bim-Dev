"""Residential dimensions and dwelling-area recommendations from СП РК 3.02-101-2012."""

from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, _greater

from .common import UNMATCHED, dimension, floor_area, missing, room_height, rule
from .measure import (
    INPUTS,
    checks,
    condition,
    declared_bool,
    declared_length,
    measurement_missing,
    table_id,
    tagged_use,
)

STANDARD = ("СП РК 3.02-101-2012", "Астана 2026, официальное издание")
CORRIDOR, CORRIDOR_LIMITS = "4.2.21", (1.2, 40, 1.4, 1.6, 1.2, 1.8)
CONCIERGE, CONCIERGE_LIMITS = "4.4.2.5", (3.5,)
LOBBY, LOBBY_LIMITS = "4.4.3.24", (1.8, 2.1, 2.5)
AREAS, AREA_LIMITS = "Таблица 7", (28, 42, 54, 66)
AREA_NOTES = (6, 5, 1.2, 5)  # Table 7 notes: multilevel addition, kitchen m², entry m, tolerance %.
ROOM_WIDTH, ROOM_WIDTH_LIMITS = "4.4.4.10", (3.0, 2.4)
HALL_HEIGHT, HALL_HEIGHT_LIMITS = "4.4.4.25", (2.1,)
BALCONY, BALCONY_LIMITS = "4.6.5", (1.4,)
LIMITS = {
    CORRIDOR: CORRIDOR_LIMITS,
    CONCIERGE: CONCIERGE_LIMITS,
    LOBBY: LOBBY_LIMITS,
    AREAS: AREA_LIMITS,
    ROOM_WIDTH: ROOM_WIDTH_LIMITS,
    HALL_HEIGHT: HALL_HEIGHT_LIMITS,
    BALCONY: BALCONY_LIMITS,
}

LIVING = ("apartment living room", "гостиная квартиры", "пәтердің қонақ бөлмесі")
BEDROOM = ("apartment bedroom", "спальня квартиры", "пәтердің жатын бөлмесі")
KITCHEN = ("apartment kitchen", "кухня квартиры", "пәтердің ас үйі")
KITCHEN_DINING = ("apartment kitchen dining room", "кухня столовая квартиры", "пәтердің ас үй асханасы")
ENTRY = ("apartment entry hall", "квартирная прихожая", "пәтердің кіреберісі")
HALL = (
    "apartment corridor",
    "apartment hall",
    "внутриквартирный коридор",
    "внутриквартирный холл",
    "пәтер ішіндегі дәліз",
    "пәтер ішіндегі холл",
)
CORRIDOR_USES = {
    "common": ("common egress corridor", "общий эвакуационный коридор", "ортақ эвакуациялық дәліз"),
    "gallery": ("common egress gallery", "общая эвакуационная галерея", "ортақ эвакуациялық галерея"),
    "corridor_type": (
        "corridor-block egress segment",
        "участок коридора дома коридорного типа",
        "дәліз типті үйдің дәліз бөлігі",
    ),
    "accessible": ("accessible common corridor", "доступный внеквартирный коридор", "қолжетімді ортақ дәліз"),
}
CONCIERGE_USES = {
    "concierge": ("concierge workspace", "рабочее помещение консьержа", "консьерждің жұмыс бөлмесі")
}
LOBBY_USES = {
    "opposed": (
        "opposed lift bank lobby",
        "холл с двухрядным расположением лифтов",
        "лифтілер екі қатар орналасқан холл",
    )
}
BALCONY_USES = {
    "accessible": (
        "accessible apartment balcony",
        "accessible apartment loggia",
        "балкон доступной квартиры",
        "лоджия доступной квартиры",
        "қолжетімді пәтердің балконы",
        "қолжетімді пәтердің лоджиясы",
    )
}


def _corridor(space: entity_instance) -> CheckResult:
    use = tagged_use(space, CORRIDOR_USES)
    if use is None:
        return UNMATCHED
    common, split, short, long, gallery, accessible = CORRIDOR_LIMITS
    limits = {"common": common, "gallery": gallery, "accessible": accessible}
    limit = limits.get(use)
    if limit is None:
        measurement = declared_length(space, "RouteLength")
        length = measurement[0]
        if length is None:
            return measurement_missing(measurement)
        limit = long if _greater(length, split) else short
    return dimension(declared_length(space, "ClearWidth", "Pset_SpaceCommon"), "м", minimum=limit)


def _concierge(space: entity_instance) -> CheckResult:
    if not tagged_use(space, CONCIERGE_USES):
        return UNMATCHED
    return checks(
        dimension(floor_area(space), "м²", minimum=CONCIERGE_LIMITS[0]),
        condition(space, "HasWCWithSinkEnteredFromWorkRoom"),
        condition(space, "HasSleepingPlace", False),
    )


def _lobby(space: entity_instance) -> CheckResult:
    if not tagged_use(space, LOBBY_USES):
        return UNMATCHED
    depth = declared_length(space, "MaxCabinDepth")
    if depth[0] is None:
        return measurement_missing(depth)
    shallow, split, deep = LOBBY_LIMITS
    limit = shallow if _greater(split, depth[0]) else deep
    return dimension(declared_length(space, "ClearWidth", "Pset_SpaceCommon"), "м", minimum=limit)


def _housing_class(space: entity_instance) -> str | None:
    value = get_pset(space, INPUTS, "HousingClass")
    return value if value in ("I", "II", "III", "IV", "small") else None


def _apartment_area(space: entity_instance) -> CheckResult:
    count = get_pset(space, INPUTS, "HabitableRooms")
    multilevel = declared_bool(space, "Multilevel")
    if type(count) is not int or count <= 0 or multilevel is None:
        return missing("dwelling:unknown", f"{INPUTS}.HabitableRooms и {INPUTS}.Multilevel")
    if count > len(AREA_LIMITS):
        return missing("dwelling:brief", "норму площади по заданию на проектирование")
    addition, _, _, tolerance = AREA_NOTES
    minimum = (AREA_LIMITS[count - 1] + (addition if multilevel else 0)) * (1 - tolerance / 100)
    return dimension(floor_area(space), "м²", minimum=minimum)


def _areas(space: entity_instance) -> CheckResult:
    use = tagged_use(
        space,
        {
            "apartment": ("apartment total", "квартира целиком", "толық пәтер"),
            "kitchen": KITCHEN,
            "entry": ENTRY,
        },
    )
    if use is None:
        return UNMATCHED
    housing = _housing_class(space)
    if housing is None:
        return missing("housing_class:unknown", f"{INPUTS}.HousingClass")
    accessible = declared_bool(space, "AccessibleDwelling")
    if housing not in {"III", "IV"} or accessible is True:
        return NOT_APPLICABLE
    if accessible is None:
        return missing("dwelling:unknown", f"{INPUTS}.AccessibleDwelling")
    _, kitchen, entry, _ = AREA_NOTES
    if use == "apartment":
        return _apartment_area(space)
    if use == "kitchen":
        measurement, units, minimum = floor_area(space), "м²", kitchen
    else:
        measurement, units, minimum = declared_length(space, "ClearWidth", "Pset_SpaceCommon"), "м", entry
    return dimension(measurement, units, minimum=minimum)


def _room_width(space: entity_instance) -> CheckResult:
    use = tagged_use(space, {"living": LIVING, "bedroom": BEDROOM})
    if use is None:
        return UNMATCHED
    housing = _housing_class(space)
    if housing is None:
        return missing("housing_class:unknown", f"{INPUTS}.HousingClass")
    if housing not in {"III", "IV", "small"}:
        return NOT_APPLICABLE
    living, bedroom = ROOM_WIDTH_LIMITS
    return dimension(
        declared_length(space, "ClearWidth", "Pset_SpaceCommon"),
        "м",
        minimum=living if use == "living" else bedroom,
    )


def _hall_height(space: entity_instance) -> CheckResult:
    if not tagged_use(space, {"hall": HALL}):
        return UNMATCHED
    return dimension(room_height(space), "м", minimum=HALL_HEIGHT_LIMITS[0])


def _balcony(space: entity_instance) -> CheckResult:
    if not tagged_use(space, BALCONY_USES):
        return UNMATCHED
    return dimension(declared_length(space, "ClearWidth", "Pset_SpaceCommon"), "м", minimum=BALCONY_LIMITS[0])


RULES = tuple(
    table_id(norm, 7) if clause == AREAS else norm
    for clause, title, inputs, check in (
        (
            CORRIDOR,
            "Ширина внеквартирных путей эвакуации",
            ("Назначение", "ClearWidth", "RouteLength"),
            _corridor,
        ),
        (
            CONCIERGE,
            "Рабочее помещение и санузел консьержа",
            ("Назначение", "NetFloorArea", "HasWCWithSinkEnteredFromWorkRoom", "HasSleepingPlace"),
            _concierge,
        ),
        (LOBBY, "Ширина лифтового холла при двухрядной установке", ("ClearWidth", "MaxCabinDepth"), _lobby),
        (
            AREAS,
            "Рекомендуемая площадь квартир и габариты кухни и прихожей",
            (
                "HousingClass",
                "NetFloorArea",
                "ClearWidth",
                "HabitableRooms",
                "Multilevel",
                "AccessibleDwelling",
            ),
            _areas,
        ),
        (ROOM_WIDTH, "Ширина жилых комнат", ("HousingClass", "ClearWidth"), _room_width),
        (
            HALL_HEIGHT,
            "Высота внутриквартирных коридоров и холлов",
            ("Назначение", "FinishCeilingHeight"),
            _hall_height,
        ),
        (BALCONY, "Ширина балкона или лоджии доступной квартиры", ("Назначение", "ClearWidth"), _balcony),
    )
    for norm in (rule(STANDARD, clause, title, ("residential",), "IfcSpace", inputs, check),)
)
