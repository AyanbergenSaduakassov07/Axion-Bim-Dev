"""Additional public and preschool room measurements."""

from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS, _greater

from .common import (
    CORRIDOR,
    PRESCHOOL_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    dimension,
    floor_area,
    labels,
    matches,
    missing,
    room_height,
    rule,
)
from .measure import INPUTS, checks, declared_length, measurement_missing, tagged_use

AUX, AUX_LIMITS = "4.1.7", (2.5,)
SERVICE, SERVICE_LIMITS = "4.1.10", (1.8,)
INTERSPACE, INTERSPACE_LIMITS = "4.1.11", (1.6,)
RETAIL, RETAIL_LIMITS = "4.2.2.35", (1.4, 1.6, 2.0, 2.5, 100, 150, 400)
VESTIBULE, VESTIBULE_LIMITS = "4.4.1.17", (1.6, 6)
ISOLATION, ISOLATION_LIMITS = "4.4.3.8", (6,)
SECURITY, SECURITY_LIMITS = "4.4.3.13", (5,)

AUXILIARY_USES = {
    "aux": (
        "auxiliary room",
        "вспомогательное помещение",
        "қосалқы бөлме",
        "public corridor",
        "коридор общественного здания",
        "қоғамдық ғимарат дәлізі",
    )
}
SERVICE_USES = {
    "service": (
        "technical storey service passage",
        "служебный проход технического этажа",
        "техникалық қабаттың қызметтік өткелі",
    )
}
INTERSPACE_USES = {
    "interspace": (
        "noncombustible services only interspace",
        "техническое подполье только для негорючих сетей",
        "жанбайтын желілерге ғана арналған техникалық қуыс",
    )
}
RETAIL_USES = {"retail": ("sales hall", "торговый зал", "сауда залы")}
VESTIBULE_USES = {
    "vestibule": ("preschool group airlock", "тамбур шлюз детской группы", "балалар тобының тамбур шлюзі")
}
ISOLATION_USES = {
    "isolation": (
        "single bed isolation ward",
        "two bed isolation ward",
        "одноместная палата изолятора",
        "двухместная палата изолятора",
        "однокоечная палата изолятора",
        "двухкоечная палата изолятора",
        "бір орындық оқшаулағыш палатасы",
        "екі орындық оқшаулағыш палатасы",
    )
}
SECURITY_USES = {
    "security": (
        "general preschool main entrance security room",
        "child development centre main entrance security room",
        "помещение охраны главного входа одво общего типа",
        "помещение охраны главного входа црр",
        "жалпы үлгідегі балабақшаның негізгі кіреберіс күзет бөлмесі",
        "балаларды дамыту орталығының негізгі кіреберіс күзет бөлмесі",
    )
}


def _auxiliary(space: entity_instance) -> CheckResult:
    if not tagged_use(space, AUXILIARY_USES) and not matches(labels(space), CORRIDOR):
        return UNMATCHED
    return dimension(room_height(space), "м", minimum=AUX_LIMITS[0])


def _service(space: entity_instance) -> CheckResult:
    if not tagged_use(space, SERVICE_USES):
        return UNMATCHED
    return dimension(declared_length(space, "Headroom"), "м", minimum=SERVICE_LIMITS[0])


def _interspace(space: entity_instance) -> CheckResult:
    if not tagged_use(space, INTERSPACE_USES):
        return UNMATCHED
    return dimension(room_height(space), "м", minimum=INTERSPACE_LIMITS[0])


def _retail(space: entity_instance) -> CheckResult:
    if not tagged_use(space, RETAIL_USES):
        return UNMATCHED
    area = floor_area(space)
    if area[0] is None:
        return measurement_missing(area)
    *widths, first, second, third = RETAIL_LIMITS
    band = sum(_greater(area[0], boundary) for boundary in (first, second, third))
    return dimension(declared_length(space, "MinEgressAisleWidth"), "м", minimum=widths[band])


def _vestibule(space: entity_instance) -> CheckResult:
    if not tagged_use(space, VESTIBULE_USES):
        return UNMATCHED
    minimum, maximum = VESTIBULE_LIMITS
    has_window = any(
        b.PhysicalOrVirtualBoundary == "PHYSICAL"
        and b.InternalOrExternalBoundary == "EXTERNAL"
        and b.RelatedBuildingElement is not None
        and b.RelatedBuildingElement.is_a("IfcWindow")
        for b in space.BoundedBy
    )
    return checks(
        dimension(declared_length(space, "ClearWidth", "Pset_SpaceCommon"), "м", minimum=minimum),
        dimension(declared_length(space, "RouteDepth"), "м", maximum=maximum),
        PASS if has_window else missing("daylight:unknown", "наружное окно через IfcRelSpaceBoundary"),
    )


def _isolation(space: entity_instance) -> CheckResult:
    if not tagged_use(space, ISOLATION_USES):
        return UNMATCHED
    return dimension(floor_area(space), "м²", minimum=ISOLATION_LIMITS[0])


def _security(space: entity_instance) -> CheckResult:
    if not tagged_use(space, SECURITY_USES):
        return UNMATCHED
    return dimension(floor_area(space), "м²", minimum=SECURITY_LIMITS[0])


RULES = tuple(
    rule(standard, clause, title, kinds, "IfcSpace", inputs, check)
    for standard, kinds, clause, title, inputs, check in (
        (
            PUBLIC_STANDARD,
            tuple(kind for kind in PUBLIC_TYPES if kind != "preschool"),
            AUX,
            "Высота вспомогательных помещений и коридоров",
            ("Назначение", "FinishCeilingHeight"),
            _auxiliary,
        ),
        (
            PUBLIC_STANDARD,
            PUBLIC_TYPES,
            SERVICE,
            "Высота служебного прохода технического этажа",
            ("Назначение", f"{INPUTS}.Headroom"),
            _service,
        ),
        (
            PUBLIC_STANDARD,
            PUBLIC_TYPES,
            INTERSPACE,
            "Высота технического подполья для негорючих сетей",
            ("Назначение", "FinishCeilingHeight"),
            _interspace,
        ),
        (
            PUBLIC_STANDARD,
            PUBLIC_TYPES,
            RETAIL,
            "Ширина основных эвакуационных проходов торгового зала",
            ("Назначение", "NetFloorArea", "MinEgressAisleWidth"),
            _retail,
        ),
        (
            PRESCHOOL_STANDARD,
            ("preschool",),
            VESTIBULE,
            "Габариты тамбура-шлюза детской группы",
            ("Назначение", "ClearWidth", "RouteDepth", "IfcRelSpaceBoundary"),
            _vestibule,
        ),
        (
            PRESCHOOL_STANDARD,
            ("preschool",),
            ISOLATION,
            "Площадь одноместной или двухместной палаты изолятора",
            ("Назначение", "NetFloorArea"),
            _isolation,
        ),
        (
            PRESCHOOL_STANDARD,
            ("preschool",),
            SECURITY,
            "Площадь помещения охраны главного входа ОДВО",
            ("Назначение", "NetFloorArea"),
            _security,
        ),
    )
)
