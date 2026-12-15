"""Clinical clear openings and declared egress door hardware."""

from __future__ import annotations

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_type

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS
from axiom.rules.kz_fire.exits import _door_exit_role, _served_spaces
from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO

from .common import CORRIDOR, HEALTHCARE_STANDARD, PUBLIC_TYPES, UNMATCHED, dimension, missing, rule
from .healthcare import DOCTOR_OFFICE, SINGLE_BED_WARD
from .measure import INPUTS, checks, declared_bool, declared_length, table_id, tagged_use

CLINICAL, CLINICAL_LIMITS = "Таблица 3", (1.2, 1.0, 1.2, 1.5, 0.9)
FIRE_STANDARD = ("СН РК 2.02-01-2023", "Астана 2023, официальное издание")
CLOSING, CLOSING_REQUIRED = "5.3.46", True

# Exact tags leave ambiguous cases, such as unqualified toilets or procedure rooms, unresolved.
CLINICAL_USES = {
    "ward": (
        "ward",
        "patient ward",
        "isolation ward",
        "operating room",
        "delivery room",
        "палата",
        "палата изолятора",
        "пациентская палата",
        "перевязочная",
        "операционная",
        "родовая",
        "науқас палатасы",
        "оқшаулағыш палата",
        "операция бөлмесі",
        "босану бөлмесі",
    )
    + SINGLE_BED_WARD,
    "office": DOCTOR_OFFICE + ("laboratory", "лаборатория", "зертхана"),
    "equipment": (
        "radiology procedure room",
        "patient evacuation route",
        "процедурная рентгенодиагностики",
        "путь эвакуации больных",
        "рентген диагностикасының емшара бөлмесі",
        "науқастарды эвакуациялау жолы",
    ),
    "pressure": ("hyperbaric chamber room", "барозал", "барокамера бөлмесі"),
    "toilet": (
        "ward patient toilet",
        "туалет больных палатного отделения",
        "палата бөлімінің пациент дәретханасы",
    ),
}


def _leaf(door: entity_instance, use: str) -> CheckResult:
    if use not in {"ward", "equipment", "pressure"}:
        return PASS
    kind = get_type(door)
    operation = getattr(door, "OperationType", None)
    if operation in (None, "NOTDEFINED"):
        operation = getattr(kind, "OperationType", None)
    unequal = declared_bool(door, "UnequalLeaves")
    if operation in (None, "NOTDEFINED", "USERDEFINED") or (use == "ward" and unequal is None):
        return missing(
            "door_leaves:unknown", f"OperationType и, для полуторапольной двери, {INPUTS}.UnequalLeaves"
        )
    has_two = operation.startswith(("DOUBLE_DOOR_", "SWING_FIXED_"))
    if has_two and (use != "ward" or unequal is True):
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "door_leaves:configuration",
        "полуторапольная дверь" if use == "ward" else "двупольная дверь",
        operation,
        "Тип створок двери не соответствует строке таблицы.",
        {"operation_type": operation, "unequal_leaves": unequal},
    )


def _clinical(door: entity_instance) -> CheckResult:
    uses = {
        use
        for room in _served_spaces(door)
        if (use := tagged_use(room, CLINICAL_USES, exclude=CORRIDOR)) is not None
    }
    if not uses:
        return UNMATCHED
    widths = dict(zip(CLINICAL_USES, CLINICAL_LIMITS, strict=True))
    return checks(
        dimension(
            declared_length(door, "ClearWidth", DOOR_PSET, DOOR_QTO),
            "м",
            minimum=max(widths[use] for use in uses),
        ),
        *(_leaf(door, use) for use in sorted(uses)),
    )


def _self_closing(door: entity_instance) -> CheckResult:  # noqa: PLR0911 - distinct evidence states
    fire_exit = declared_bool(door, "FireExit", DOOR_PSET)
    if fire_exit is False:
        return NOT_APPLICABLE
    external = declared_bool(door, "IsExternal", DOOR_PSET)
    if fire_exit is None:
        role = _door_exit_role(door)
        if role == "unknown":
            return missing("exit_role:unknown", f"{DOOR_PSET}.FireExit")
        if role == "internal":
            return NOT_APPLICABLE
        if external is None:
            external = role == "exterior"
    discharge = declared_bool(door, "ExteriorDischarge")
    if discharge is True and external is not False:
        return NOT_APPLICABLE
    if discharge is True or (discharge is None and external is not False):
        return missing("discharge:unknown", f"{DOOR_PSET}.IsExternal и {INPUTS}.ExteriorDischarge")
    value = declared_bool(door, "SelfClosing", DOOR_PSET)
    if value is None:
        return missing("self_closing:unknown", f"{DOOR_PSET}.SelfClosing")
    if value is CLOSING_REQUIRED:
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "door:self_closing",
        "устройство для самозакрывания",
        "отсутствует",
        "Дверь эвакуационного выхода не оборудована устройством для самозакрывания.",
        {"measurement_source": f"{DOOR_PSET}.SelfClosing", "self_closing": value},
    )


RULES = (
    table_id(
        rule(
            HEALTHCARE_STANDARD,
            CLINICAL,
            "Ширина дверных проёмов и тип створок",
            ("healthcare",),
            "IfcDoor",
            ("IfcRelSpaceBoundary", "ClearWidth", "OperationType", "UnequalLeaves"),
            _clinical,
        ),
        3,
    ),
    rule(
        FIRE_STANDARD,
        CLOSING,
        "Самозакрывание дверей эвакуационных выходов",
        (*PUBLIC_TYPES, "residential"),
        "IfcDoor",
        ("FireExit", "IfcRelSpaceBoundary", "IsExternal", "ExteriorDischarge", "SelfClosing"),
        _self_closing,
    ),
)
