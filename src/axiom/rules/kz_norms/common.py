"""Shared IFC evidence and provenance for the advisory register checks."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import replace
from functools import cache, wraps
from typing import Literal, NamedTuple, NotRequired

import yaml
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import get_project_unit
from shapely import get_coordinates
from shapely.geometry import Polygon
from typing_extensions import TypedDict

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.engine import CheckResult, RuleMeta, Scope
from axiom.rules.kz_fire.common import PASS, _greater, _scaled
from axiom.rules.kz_fire.geometry import _footprint_sides, _space_footprint
from axiom.rules.kz_mgn import _width
from axiom.rules.provenance import RuleSource
from axiom.standards import standards_root

PUBLIC_TYPES = ("public", "school", "healthcare", "preschool", "administrative")
PUBLIC_STANDARD = ("СП РК 3.02-107-2014", "Астана 2026, официальное издание")
PRESCHOOL_STANDARD = ("СП РК 3.02-110-2012", "Астана 2025, официальное издание")
HEALTHCARE_STANDARD = ("СП РК 3.02-113-2014", "Астана 2026, официальное издание")
ACCESS_STANDARD = ("СП РК 3.06-101-2012", "Нұр-Сұлтан 2019, официальное издание")

SPACE_QTO = "Qto_SpaceBaseQuantities"
UNMATCHED = CheckResult(CheckStatus.NOT_EVALUATED, "room_use:unknown")
DRAFT = "черновик, не проверено"
Measurement = tuple[float | None, str]
type BuildingUse = Literal[
    "school", "preschool", "healthcare", "residential", "public", "administrative", "multifunctional"
]

BUILDING_USES = {
    "school": ("school", "secondary education", "школа", "общеобразовательная школа", "мектеп"),
    "preschool": ("preschool", "kindergarten", "детский сад", "одво", "балабақша", "мектепке дейінгі"),
    "healthcare": (
        "healthcare",
        "clinic",
        "hospital",
        "medical center",
        "medical centre",
        "больница",
        "клиника",
        "поликлиника",
        "медицинский центр",
        "аурухана",
        "емхана",
    ),
    "residential": ("residential", "apartment building", "жилой дом", "жилое здание", "тұрғын үй"),
    "public": ("public building", "public", "общественное здание", "қоғамдық ғимарат"),
    "administrative": ("administrative", "office building", "административное здание", "әкімшілік ғимарат"),
    "multifunctional": (
        "multifunctional",
        "multi functional",
        "mixed use",
        "многофункциональное здание",
        "многофункциональный",
        "многофункциональное",
        "көпфункциялы",
    ),
}

CLASSROOM = (
    "classroom",
    "teaching room",
    "учебный кабинет",
    "учебное помещение",
    "классная комната",
    "учебный класс",
    "оқу кабинеті",
    "оқу бөлмесі",
    "сынып бөлмесі",
)
GROUP_ROOM = ("group room", "group unit", "групповая", "групповая ячейка", "топ бөлмесі", "топтық ұяшық")
KITCHEN = ("kitchen", "кухня", "ас үй", "асүй")
BEDROOM = ("bedroom", "sleeping room", "спальня", "жатын бөлме")
PLAYROOM = ("playroom", "игровая", "ойын бөлмесі")
EGRESS_CORRIDOR = (
    "egress corridor",
    "escape corridor",
    "egress gallery",
    "эвакуационный коридор",
    "эвакуационная галерея",
    "эвакуациялық дәліз",
    "эвакуация дәлізі",
)
ACCESSIBLE = ("accessible", "wheelchair accessible", "доступный", "доступная", "мгн", "қолжетімді")
CORRIDOR = ("corridor", "коридор", "дәліз")


class NormRule(NamedTuple):
    meta: RuleMeta
    object_types: tuple[str, ...]
    check: Callable[[entity_instance], CheckResult]


DECLARED_BASIS = (
    "заявлено автором модели (флаг Axiom_KzNorm); независимо не проверено "
    "(declared by the model author (Axiom_KzNorm flag); not independently verified)"
)


@cache
def _register_basis() -> dict[str, str]:
    data = yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))
    return {
        c["implemented"]: c["basis"] for d in data["documents"] for c in d["clauses"] if c.get("implemented")
    }


def register_basis(rule_id: str) -> str | None:
    """The register's `basis:` (derived or declared) of an implemented rule id."""
    return _register_basis().get(rule_id)


_USED_INPUTS: ContextVar[list[str] | None] = ContextVar("_USED_INPUTS", default=None)


def note_input(key: str) -> None:
    """Input readers call this once a model-declared Axiom_KzNorm value was read AND passed validation."""
    used = _USED_INPUTS.get()
    if used is not None and key not in used:
        used.append(key)


def declared_value(element: entity_instance, key: str, allowed: tuple[str, ...] | None = None) -> object:
    """A raw Axiom_KzNorm value, noted as used; with `allowed`, only a listed code counts."""
    value = get_pset(element, "Axiom_KzNorm", key)
    if value is not None and (allowed is None or value in allowed):
        note_input(key)
    return value


def label_declared(
    check: Callable[[entity_instance], CheckResult], basis: str | None, inputs: tuple[str, ...] = ()
) -> Callable[[entity_instance], CheckResult]:
    """A PASS, FAIL or WARNING cites only the Axiom_KzNorm inputs the check read (`note_input`)."""
    if basis != "declared":
        return check

    @wraps(check)
    def labelled(element: entity_instance) -> CheckResult:
        used: list[str] = []
        token = _USED_INPUTS.set(used)
        try:
            result = check(element)
        finally:
            _USED_INPUTS.reset(token)
        if (
            result.status not in (CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.WARNING)
            or "basis" in result.evidence
            or not used
        ):
            return result
        return replace(result, evidence={**result.evidence, "basis": DECLARED_BASIS, "declared_inputs": used})

    return labelled


def rule(  # noqa: PLR0917 - positional table of register columns
    standard: tuple[str, str],
    clause: str,
    name: str,
    object_types: tuple[str, ...],
    ifc_class: str | tuple[str, ...],
    inputs: tuple[str, ...],
    check: Callable[[entity_instance], CheckResult],
) -> NormRule:
    document, edition = standard
    slug = {
        "Таблица 1": "table-1",
        "Таблица 2": "table-2",
        "Прил. Б Таблица Б.1 прим. 3": "annex-b-table-b1-note-3",
    }.get(clause, clause)
    meta = RuleMeta(
        f"KZ-NORM-{document.split()[-1]}-{slug}",
        "1",
        name,
        Category.GEOMETRY,
        Severity.MEDIUM,
        Category.GEOMETRY,
        Scope.ELEMENT,
        (ifc_class,) if isinstance(ifc_class, str) else ifc_class,
        f"{document}, {edition}, {clause}. Рекомендательная проверка ({DRAFT}).",
        RuleSource(kind="project_rule", reference=document, edition=edition, clause=clause, review="draft"),
        ("IfcBuilding usage", *inputs),
    )
    return NormRule(meta, object_types, label_declared(check, register_basis(meta.id), inputs))


def normalize(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " " + re.sub(r"[\W_]+", " ", value.casefold().replace("ё", "е")).strip() + " "


def labels(element: entity_instance) -> tuple[str, ...]:
    category = get_pset(element, "Pset_SpaceCommon", "Category")
    return tuple(
        re.sub(r"^ (?:\d+ )+|(?: \d+)+ $", " ", normalize(value))
        for value in (element.LongName, element.Name, element.ObjectType, category)
    )


def matches(texts: tuple[str, ...], keywords: tuple[str, ...]) -> bool:
    return any(f" {word} " in text for word in keywords for text in texts)


PUBLIC_SUBTYPES = {"school", "preschool", "healthcare", "administrative"}


def _found(value: object) -> set[str]:
    text = normalize(" ".join(value) if isinstance(value, (list, tuple)) else value)
    found = {kind for kind, keywords in BUILDING_USES.items() if matches((text,), keywords)}
    # 'public' is the parent category of its subtypes, so "Public school" is a school.
    return found - {"public"} if found & PUBLIC_SUBTYPES else found


def _structured(value: object) -> str | None:
    found = _found(value)
    if "multifunctional" in found or len(found) > 1:
        return "multifunctional"
    return next(iter(found), None)


def _free_text(building: entity_instance) -> str | None:
    # Free text is too loose to infer a mixed building: several uses mean no answer.
    found = set().union(*(_found(v) for v in (building.ObjectType, building.Description)))
    return next(iter(found)) if len(found) == 1 else None


def object_type(building: entity_instance) -> str | None:
    return _candidates(building)[0]


def _candidates(building: entity_instance) -> tuple[str | None, dict[str, str | None]]:
    structured = {
        "declared": _structured(get_pset(building, "Axiom_KzNorm", "BuildingUse")),
        "occupancy": _structured(get_pset(building, "Pset_BuildingCommon", "OccupancyType")),
    }
    chosen = next((use for use in (*structured.values(), _free_text(building)) if use), None)
    return chosen, structured


class BuildingUseEvidence(TypedDict):
    building_use: str | None
    building_use_source: str | None
    building_use_project: NotRequired[str]
    building_use_declared: NotRequired[str]
    building_use_occupancy: NotRequired[str]


def resolve_building_use(building: entity_instance, project_use: str | None = None) -> BuildingUseEvidence:
    model_use, structured = _candidates(building)
    if model_use is not None:
        evidence: BuildingUseEvidence = {"building_use": model_use, "building_use_source": "из модели"}
        for name, use in structured.items():
            if use is not None and use != model_use:
                evidence[f"building_use_{name}"] = use  # type: ignore[literal-required]
        if project_use is not None and project_use != model_use:
            evidence["building_use_project"] = project_use
        return evidence
    if project_use in BUILDING_USES:
        return {"building_use": project_use, "building_use_source": "указано в проекте"}
    return {"building_use": None, "building_use_source": None}


def missing(key: str, input_name: str) -> CheckResult:
    return CheckResult(
        CheckStatus.INSUFFICIENT_DATA,
        key,
        expected=input_name,
        message=f"Не проверено. Требуется указать {input_name}.",
    )


def undecided(not_checked: str, decidable_after: str) -> CheckResult:
    """A clause part this rule cannot read: never a bare PASS (a confirmed FAIL elsewhere still wins)."""
    return CheckResult(
        CheckStatus.INSUFFICIENT_DATA,
        "clause:partial",
        expected=decidable_after,
        message=f"Не проверено полностью: {not_checked}. Decidable after: {decidable_after}.",
        evidence={"missing_inputs": [decidable_after], "not_checked": not_checked},
    )


def dimension(
    measurement: Measurement, units: str, *, minimum: float | None = None, maximum: float | None = None
) -> CheckResult:
    value, source = measurement
    expected = " … ".join(
        part
        for part in (
            f"≥ {minimum:g} {units}".rstrip() if minimum is not None else "",
            f"≤ {maximum:g} {units}".rstrip() if maximum is not None else "",
        )
        if part
    )
    if value is None:
        return missing("measurement:unknown", source)
    if minimum is not None and _greater(minimum, value) or maximum is not None and _greater(value, maximum):
        return CheckResult(
            CheckStatus.FAIL,
            "dimension:limit",
            expected,
            f"{value:g} {units}".rstrip(),
            "Измеренное значение выходит за пределы, указанные в норме.",
            {"measurement_source": source, "measured": value, "minimum": minimum, "maximum": maximum},
        )
    return PASS


def quantity_area(element: entity_instance, set_name: str, key: str) -> Measurement:
    data = get_pset(element, set_name, key, verbose=True)
    source = f"{set_name}.{key}"
    if not data or data["class"] != "IfcQuantityArea":
        return None, source
    model = element.file
    unit = model.by_id(data["id"]).Unit or get_project_unit(model, "AREAUNIT", use_cache=True)
    value = _scaled(data["value"], unit, "AREAUNIT")
    return (value if value is not None and value > 0 else None), source


def floor_area(space: entity_instance) -> Measurement:
    value, source = quantity_area(space, SPACE_QTO, "NetFloorArea")
    if value is not None:
        return value, source
    footprint = _space_footprint(space)
    if footprint is not None and math.isfinite(footprint.area) and footprint.area > 0:
        return footprint.area, "площадь контура IfcSpace"
    return None, source


def space_width(space: entity_instance) -> Measurement:
    width, source = _width(space, "ClearWidth", "Pset_SpaceCommon", SPACE_QTO)
    if width is not None:
        return width, source
    # shortcut: measure straight rectangular spaces; other layouts need a declared minimum clear width.
    footprint = _space_footprint(space)
    if isinstance(footprint, Polygon) and not footprint.is_empty and not footprint.interiors:
        sides = _footprint_sides(get_coordinates(footprint))
        if sides and min(sides) > 0 and math.isclose(footprint.area, math.prod(sides), rel_tol=1e-6):
            return min(sides), "меньшая сторона прямоугольного контура IfcSpace"
    return None, "минимальную ширину в свету (ClearWidth) или прямоугольный контур IfcSpace"


def room_height(space: entity_instance) -> Measurement:
    height, source = _width(space, "FinishCeilingHeight", SPACE_QTO)
    return height, source or f"{SPACE_QTO}.FinishCeilingHeight"
