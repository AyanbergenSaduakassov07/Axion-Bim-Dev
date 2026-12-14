"""ТЭП by the Kazakhstan calculation rules, quoted in standards/kz/norm-register.yaml.

Clauses: СП РК 3.02-101-2012 Прил. А (residential), СП РК 3.02-107-2014* Прил. Б (public).
Only classification and area sums live here; the geometry is gathered in axiom.tep.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum
from typing import Literal

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset, get_psets

from axiom.rules.kz_norms.common import matches, normalize, resolve_building_use

RuleSet = Literal["axiom", "kz_residential", "kz_public"]
RULE_SETS = ("axiom", "kz_residential", "kz_public")
RESIDENTIAL = "СП РК 3.02-101-2012 Прил. А"
PUBLIC = "СП РК 3.02-107-2014* Прил. Б"

# Space classes, first match wins. Names are matched as whole words after normalisation
# (Name, LongName, ObjectType, Pset_SpaceCommon.Category), Russian, English and German.
SPACE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("lift", ("лифт", "лифтовая шахта", "lift", "elevator", "aufzug", "fahrstuhl")),
    ("stair", ("лестничная клетка", "лестница", "лестничный", "stair", "stairs", "stairwell", "treppenhaus")),
    ("ramp", ("пандус", "ramp", "rampe")),
    ("vestibule", ("тамбур", "vestibule", "windfang", "schleuse")),
    ("corridor", ("коридор", "переход", "проход", "corridor", "passage", "flur", "fluchtflur", "gang")),
    (
        "engineering",
        (
            "венткамера",
            "электрощитовая",
            "щитовая",
            "насосная",
            "тепловой пункт",
            "ито",
            "котельная",
            "машинное помещение",
            "технический",
            "техническое",
            "шахта",
            "mechanical",
            "electrical",
            "plant",
            "boiler",
            "shaft",
            "mep",
            "hvac",
            "schacht",
            "technik",
            "rlt raum",
            "heizzentrale",
            "hausanschluss",
            "nshv",
            "bmz",
            "verteilung",
        ),
    ),  # fmt: skip
    ("balcony", ("балкон", "balcony", "balkon")),
    ("loggia", ("лоджия", "loggia")),
    ("veranda", ("веранда", "veranda")),
    ("terrace", ("терраса", "terrace", "terrasse")),
    ("porch", ("крыльцо", "портик", "porch", "portico")),
    ("attic", ("чердак", "технический чердак", "подполье", "attic", "crawl space")),
)
# СП РК 3.02-101 А.8 reduction coefficients for open rooms.
OPEN_COEFFICIENT = {"balcony": 0.3, "terrace": 0.3, "loggia": 0.5, "veranda": 0.8}
COMBINED_COEFFICIENT = 0.4  # "совмещенные лоджии, балконы"
# Б.4: removed from the total, useful and design areas.
OUTSIDE_B4 = {"balcony", "loggia", "veranda", "terrace", "porch", "vestibule"}
ATTIC_MIN_HEIGHT_M = 1.8  # Б.4
TECHNICAL_STOREY = ("технический", "техэтаж", "technical", "mechanical", "plant", "technik")
# Slab names that mark projecting parts, excluded from the building volume (А.6, Б.6).
PROJECTING_SLAB = (
    "балкон",
    "лоджия",
    "терраса",
    "портик",
    "крыльцо",
    "козырек",
    "balcony",
    "terrace",
    "porch",
)


def space_text(space: entity_instance) -> tuple[str, ...]:
    category = get_psets(space).get("Pset_SpaceCommon", {}).get("Category")
    return tuple(normalize(v) for v in (space.Name, space.LongName, space.ObjectType, category))


def is_floor_void(space: entity_instance) -> bool:
    return any(normalize(value).strip() in {"empty", "void"} for value in (space.Name, space.LongName))


def _named(text: str, kind: str) -> bool:
    return matches((text,), tuple(normalize(w).strip() for w in dict(SPACE_KEYWORDS)[kind]))


def classify_space(space: entity_instance) -> str:
    """Return a SPACE_KEYWORDS class, "room" for any other described space, "unnamed" for none."""
    texts = space_text(space)
    for kind, _ in SPACE_KEYWORDS:
        if any(_named(text, kind) for text in texts):
            return kind
    return "room" if any(ch.isalpha() for text in texts for ch in text) else "unnamed"


def is_technical_storey(name: str | None) -> bool:
    return matches((normalize(name),), TECHNICAL_STOREY)


def is_projecting_slab(slab: entity_instance) -> bool:
    return matches((normalize(slab.Name), normalize(slab.ObjectType)), PROJECTING_SLAB)


def detect_rule_set(building: entity_instance, building_use: str | None = None) -> tuple[RuleSet, str]:
    """Pick the rule set from the IFC declaration or the project fallback."""
    use = resolve_building_use(building, building_use)
    kind = use["building_use"]
    if kind is None:
        text = "; ".join(str(v) for v in (get_pset(building, "Pset_BuildingCommon", "OccupancyType"),) if v)
        return "axiom", (
            " Набор правил СП РК не определён: назначение здания не задано "
            f"(OccupancyType{', ' + text if text else ' пуст'}); применён метод axiom."
        )
    note = f" Назначение здания: {kind} ({use['building_use_source']})."
    return ("kz_residential" if kind == "residential" else "kz_public"), note


@dataclass(frozen=True)
class SpaceMeasure:
    kind: str
    area: float | None
    name: str  # normalised Name, LongName, ObjectType and category
    height: float | None = None


def _sum(rows: Iterable[SpaceMeasure]) -> float | None:
    rows = list(rows)
    return fsum(r.area for r in rows) if rows and all(r.area is not None for r in rows) else None


def _unmeasured(rows: list[SpaceMeasure]) -> str:
    count = sum(r.area is None for r in rows)
    return f" Помещений без площади: {count}, сумма не определена." if count else ""


def _unnamed(rows: list[SpaceMeasure]) -> str:
    unnamed = [r for r in rows if r.kind == "unnamed"]
    if not unnamed:
        return ""
    return f" Помещения без названия учтены как помещения: {len(unnamed)} (нужен ввод назначения)."


def _low_attics(rows: list[SpaceMeasure]) -> tuple[set[int], str]:
    attics = [r for r in rows if r.kind == "attic"]
    low = {id(r) for r in attics if r.height is not None and r.height < ATTIC_MIN_HEIGHT_M}
    unknown = sum(r.height is None for r in attics)
    note = f" Чердак/техподполье без высоты: {unknown} (нужен ввод), учтены." if unknown else ""
    return low, note


def public_areas(rows: list[SpaceMeasure]) -> dict[str, tuple[float | None, str]]:
    """Б.2 useful and Б.3 design area (Б.4 exclusions applied), with notes."""
    low, attic_note = _low_attics(rows)
    useful_rows = [
        r
        for r in rows
        if r.kind not in {"stair", "lift", "ramp"} | OUTSIDE_B4 and id(r) not in low
    ]  # fmt: skip
    design_rows = [r for r in useful_rows if r.kind not in {"corridor", "engineering"}]
    corridors = _sum(r for r in useful_rows if r.kind == "corridor") or 0.0
    common = _unmeasured(rows) + _unnamed(rows) + attic_note
    kinds = Counter(r.kind for r in rows if r.kind in {"stair", "lift", "ramp"} | OUTSIDE_B4)
    return {
        "useful_area": (
            _sum(useful_rows),
            f" Исключены (Б.2, Б.4): {_counts(kinds)}; низкие чердаки: {len(low)}. "
            "Внутренние балконы и антресоли от наружных не отличаются: нужен ввод." + common,
        ),
        "design_area": (
            _sum(design_rows),
            f" Б.2 минус коридоры, переходы и инженерные помещения (Б.3). "
            f"Коридоры {corridors:.1f} м² исключены; "
            "рекреационные коридоры школ и больниц включаются — нужен ввод, не угадывается. "
            "Ниши и встроенные шкафы, площадь в проёмах дверей: нет данных в IFC." + common,
        ),
    }


def _counts(counter: Counter) -> str:
    return ", ".join(f"{k} {n}" for k, n in sorted(counter.items())) or "нет"


def residential_areas(rows: list[SpaceMeasure]) -> dict[str, tuple[float | None, str]]:
    """А.7 building area and А.8 weighted open rooms."""
    closed = [r for r in rows if r.kind not in OPEN_COEFFICIENT and r.kind != "porch"]
    open_rows = [r for r in rows if r.kind in OPEN_COEFFICIENT]
    combined = {
        id(r)
        for r in open_rows
        if len({k for k in OPEN_COEFFICIENT if _named(r.name, k)}) > 1
    }  # fmt: skip
    weighted = [
        None
        if r.area is None
        else r.area * (COMBINED_COEFFICIENT if id(r) in combined else OPEN_COEFFICIENT[r.kind])
        for r in open_rows
    ]  # fmt: skip
    return {
        "gross_area": (
            _sum(closed),
            " Сумма площадей закрытых помещений, включая общее имущество (А.7); разбивка по квартирам "
            "(IfcZone) не определена: нужен ввод." + _unmeasured(closed) + _unnamed(closed),
        ),
        "open_area": (
            fsum(weighted) if all(w is not None for w in weighted) else None,
            f" Коэффициенты А.8: балкон и терраса 0,3, лоджия 0,5, веранда 0,8. Помещений: {len(open_rows)}."
            " Совмещённые лоджии и балконы (0,4) определяются по названию.",
        ),
    }


def _ref(base: str, clause: str) -> str:
    return f"{base} {clause}"


# key -> (clause reference, method text); the text paraphrases the quote in standards/kz/norm-register.yaml.
KZ_METHOD: dict[str, dict[str, tuple[str, str]]] = {
    "kz_public": {
        "storeys": (
            _ref(PUBLIC, "Б.8"),
            "Надземные этажи, включая технический и мансардный; цокольный — если верх перекрытия не ниже 2 м "
            "над средней планировочной отметкой земли; технический этаж над верхним не учитывается.",
        ),
        "height": (
            _ref(PUBLIC, "Б.9"),
            "Высота определяется по СП РК 3.02-101-2012 §3.1 (не реализовано); метод Axiom: верхняя точка "
            "элементов минус отметка нижнего надземного этажа.",
        ),
        "footprint": (
            _ref(PUBLIC, "Б.7"),
            "Горизонтальное сечение по внешнему обводу на уровне цоколя, включая выступающие части: "
            "объединение контуров плит надземных этажей.",
        ),
        "gross_area": (
            _ref(PUBLIC, "Б.1"),
            "Сумма площадей всех этажей (включая технические, мансардный, цокольный, подвальные) в пределах "
            "внутренних поверхностей наружных стен; балконы и лоджии (Б.4) исключены; "
            "многосветные пространства считаются на одном этаже.",
        ),
        "storey_gross_area": (
            _ref(PUBLIC, "Б.1"),
            "Плиты этажа в пределах внутренних поверхностей наружных стен.",
        ),
        "useful_area": (
            _ref(PUBLIC, "Б.2, Б.4"),
            "Сумма площадей помещений за исключением лестничных клеток, лифтовых шахт, открытых лестниц, "
            "пандусов, лоджий, тамбуров, балконов, портиков, крылец и низких (< 1,8 м) чердаков.",
        ),
        "design_area": (
            _ref(PUBLIC, "Б.3, Б.4"),
            "Полезная площадь без коридоров, переходов и помещений инженерного оборудования.",
        ),
        "volume": (
            _ref(PUBLIC, "Б.6"),
            "Надземная плюс подземная часть: контур плит этажа на высоту этажа от отметки чистого пола, "
            "для верхнего — до верхней точки элементов; без балконов, террас, портиков.",
        ),
        "volume_above": (_ref(PUBLIC, "Б.6"), "Надземная часть объёма, выше ±0.00."),
        "volume_below": (_ref(PUBLIC, "Б.6"), "Подземная часть объёма, ниже ±0.00."),
    },
    "kz_residential": {
        "storeys": (
            _ref(RESIDENTIAL, "А.5*"),
            "Надземные этажи, включая мансардный; цокольный — если верх перекрытия не ниже 2 м над средней "
            "планировочной отметкой земли. Исключение технического этажа над верхним относится только к "
            "расчёту числа лифтов и здесь не применяется.",
        ),
        "footprint": (
            _ref(RESIDENTIAL, "А.4"),
            "Горизонтальное сечение по внешнему обводу на уровне цоколя, включая выступающие части: "
            "объединение контуров плит надземных этажей.",
        ),
        "gross_area": (
            _ref(RESIDENTIAL, "А.7"),
            "Сумма площадей закрытых помещений: жилых, нежилых и общего имущества; "
            "открытые помещения — отдельно (А.8).",
        ),
        "open_area": (
            _ref(RESIDENTIAL, "А.8"),
            "Площади балконов, лоджий, веранд и террас с понижающими коэффициентами.",
        ),
        "volume": (
            _ref(RESIDENTIAL, "А.6"),
            "Надземная плюс подземная часть: контур плит этажа на высоту этажа от отметки чистого пола, "
            "для верхнего — до верхней точки элементов; без балконов, террас, портиков.",
        ),
        "volume_above": (_ref(RESIDENTIAL, "А.6"), "Надземная часть объёма, выше отметки 0,000."),
        "volume_below": (_ref(RESIDENTIAL, "А.6"), "Подземная часть объёма, ниже отметки 0,000."),
    },
}
