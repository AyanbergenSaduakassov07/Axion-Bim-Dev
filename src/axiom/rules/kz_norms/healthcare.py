from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult

from .common import (
    CORRIDOR,
    HEALTHCARE_STANDARD,
    UNMATCHED,
    dimension,
    floor_area,
    labels,
    matches,
    rule,
    space_width,
    undecided,
)

ROOM_WIDTH, ROOM_WIDTH_LIMITS = "Таблица 1", (2.4, 2.9, 3.2, 4.0, 5.0)
CORRIDOR_WIDTH, CORRIDOR_WIDTH_LIMITS = "Таблица 2", (2.4, 2.0, 2.8, 3.2, 1.8)
STAFF_AREA, STAFF_AREA_LIMITS = "4.3.6.17.2", (12.0, 14.0)
LIMITS = (
    (f"{HEALTHCARE_STANDARD[0]} {ROOM_WIDTH}", ROOM_WIDTH_LIMITS),
    (f"{HEALTHCARE_STANDARD[0]} {CORRIDOR_WIDTH}", CORRIDOR_WIDTH_LIMITS),
    (f"{HEALTHCARE_STANDARD[0]} {STAFF_AREA}", STAFF_AREA_LIMITS),
)

DOCTOR_OFFICE = (
    "doctor office",
    "doctor s office",
    "physician office",
    "кабинет врача",
    "кабинет приема врача",
    "дәрігер кабинеті",
)
SINGLE_BED_WARD = (
    "single bed ward",
    "single bed patient room",
    "single occupancy ward",
    "однокоечная палата",
    "одноместная палата",
    "бір төсектік палата",
    "бір орынды палата",
)

# Use the table's specific room types. For example, an unqualified "procedure room" has no unique row.
ROOM_USES = (
    DOCTOR_OFFICE,
    SINGLE_BED_WARD,
    (
        "minor operating room",
        "dressing room clinical",
        "gynaecology examination room",
        "urology examination room",
        "orthopaedic examination room",
        "малая операционная",
        "перевязочная",
        "гинекологический кабинет",
        "урологический кабинет",
        "ортопедический кабинет",
        "процедурная с урологическим креслом",
    ),
    ("рентгенофлюорографическая процедурная", "рентгенотерапевтическая процедурная", "x ray therapy room"),
    (
        "operating theatre",
        "operating room",
        "intensive care room",
        "delivery room",
        "операционная",
        "реанимационная",
        "родовая",
        "процедурная рентгенодиагностики со столом",
        "кабинет дистанционной лучевой терапии",
        "кабинет внутриполостной лучевой терапии",
    ),
)
CORRIDOR_USES = (
    (
        "ward corridor",
        "коридор палатного отделения",
        "коридор палатной секции",
        "палатный коридор",
        "палата бөлімінің дәлізі",
    ),
    (
        "outpatient corridor",
        "laboratory corridor",
        "коридор поликлиники",
        "коридор амбулаторного отделения",
        "коридор лабораторного отделения",
        "емхана дәлізі",
    ),
    (
        "operating suite corridor",
        "maternity corridor",
        "intensive care corridor",
        "dispensary corridor",
        "womens consultation corridor",
        "коридор операционного блока",
        "коридор родового отделения",
        "коридор реанимации",
        "коридор диспансера",
        "коридор женской консультации",
    ),
    (
        "neurological rehabilitation waiting corridor",
        "orthopaedic rehabilitation waiting corridor",
        "коридор ожидания неврологической реабилитации",
        "коридор ожидания ортопедической реабилитации",
    ),
    (
        "storage corridor",
        "milk kitchen corridor",
        "pharmacy corridor",
        "коридор склада",
        "коридор молочной кухни",
        "коридор аптеки",
    ),
)
STAFF = (
    "staff room",
    "комната персонала",
    "комната для персонала",
    "помещение персонала",
    "қызметкерлер бөлмесі",
    "қызметкерлерге арналған бөлме",
)
INFECTIOUS = ("infectious", "infectious diseases", "инфекционного отделения", "жұқпалы аурулар")


def _table_width(
    room: entity_instance,
    texts: tuple[str, ...],
    uses: tuple[tuple[str, ...], ...],
    limits: tuple[float, ...],
) -> CheckResult:
    hits = [
        (keyword, limit)
        for group, limit in zip(uses, limits, strict=True)
        for keyword in group
        if matches(texts, (keyword,))
    ]
    # A qualified use such as "малая операционная" takes precedence over its shorter alias.
    resolved = {
        limit
        for keyword, limit in hits
        if not any(f" {keyword} " in f" {other} " for other, _ in hits if other != keyword)
    }
    if len(resolved) != 1:
        return UNMATCHED
    return dimension(space_width(room), "м", minimum=resolved.pop())


def _room_width(room: entity_instance) -> CheckResult:
    use = labels(room)
    if matches(use, CORRIDOR):
        return UNMATCHED
    return _table_width(room, use, ROOM_USES, ROOM_WIDTH_LIMITS)


def _corridor_width(room: entity_instance) -> CheckResult:
    return _table_width(room, labels(room), CORRIDOR_USES, CORRIDOR_WIDTH_LIMITS)


def _staff_area(room: entity_instance) -> CheckResult:
    use = labels(room)
    if not matches(use, STAFF):
        return UNMATCHED
    general, infectious = STAFF_AREA_LIMITS
    area = dimension(floor_area(room), "м²", minimum=infectious if matches(use, INFECTIOUS) else general)
    if area.status is CheckStatus.PASS:
        return undecided(
            "оснащение комнаты персонала (цитата в реестре обрывается на «оборудованная»)",
            "полный текст п. 4.3.6.17.2",
        )
    return area


RULES = tuple(
    rule(HEALTHCARE_STANDARD, clause, name, ("healthcare",), "IfcSpace", inputs, check)
    for clause, name, inputs, check in (
        (ROOM_WIDTH, "Ширина помещений лечебных учреждений", ("Тип помещения", "ClearWidth"), _room_width),
        (
            CORRIDOR_WIDTH,
            "Ширина коридоров лечебных учреждений",
            ("Тип отделения", "ClearWidth"),
            _corridor_width,
        ),
        (STAFF_AREA, "Площадь комнаты персонала", ("Тип помещения и отделения", "NetFloorArea"), _staff_area),
    )
)
