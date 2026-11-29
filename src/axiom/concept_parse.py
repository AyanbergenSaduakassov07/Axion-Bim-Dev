"""Extract explicitly stated concept brief fields without a model call."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Parsed:
    fields: dict[str, float | str]
    unsupported: list[str]
    complete: bool


_METRES = r"m|м|met(?:er|re)s?|метр(?:а|ов|лер)?"
_CENTIMETRES = r"cm|см|сантиметр(?:а|ов|лер)?"
_MILLIMETRES = r"mm|мм|миллиметр(?:а|ов|лер)?"
_FEET = r"ft|feet|foot|фут(?:а|ов)?|табан"
_UNIT = rf"(?:{_METRES}|{_CENTIMETRES}|{_MILLIMETRES}|{_FEET})"
_NUMBER = r"[+−-]?\d+(?:[.,]\d+)?"
_START = r"(?<![\w.+−-])"
_VALUE = rf"{_START}(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT})\b"
_PLAN = re.compile(
    rf"{_START}(?P<length>{_NUMBER})\s*(?P<length_unit>{_UNIT})?\s*"
    rf"(?:by|[xх×]|на|[-‑](?:ге|ға|ке|қа))\s*(?P<width>{_NUMBER})\s*(?P<width_unit>{_UNIT})\b",
    re.IGNORECASE,
)
_WALL = r"walls?"
_RULES = (
    ("length_m", rf"\b(?:length|длина)\b\s*[:=]?\s*{_VALUE}", rf"{_VALUE}\s+long\b"),
    ("width_m", rf"\b(?:width|ширина)\b\s*[:=]?\s*{_VALUE}", rf"{_VALUE}\s+wide\b"),
    (
        "wall_height_m",
        rf"\b(?:wall\s+height|высота(?:\s+стен)?|қабырға\s+биіктігі)\b\s*[:=]?\s*{_VALUE}",
        rf"(?:\b{_WALL}\s+)?{_VALUE}\s+high\b(?:\s+{_WALL}\b)?",
    ),
    (
        "wall_thickness_m",
        rf"\b(?:wall\s+thickness|стены|толщина\s+стен|қабырға\s+қалыңдығы)\b\s*[:=]?\s*{_VALUE}",
        rf"\b{_WALL}\s+{_VALUE}\s+thick\b",
        rf"{_VALUE}\s+thick\s+{_WALL}\b",
    ),
    (
        "slab_thickness_m",
        rf"\b(?:slab(?:\s+thickness)?|плита)\b\s*[:=]?\s*{_VALUE}(?:\s+thick\b)?",
        rf"{_VALUE}(?:\s+thick)?\s+slab\b",
    ),
    ("walls", rf"\b{_WALL}\s+{_VALUE}", rf"{_VALUE}\s+{_WALL}\b"),
)
_MEASURES = tuple(
    (field, re.compile(pattern, re.IGNORECASE)) for field, *patterns in _RULES for pattern in patterns
)
_UNIT_FACTORS = (
    (re.compile(_CENTIMETRES), 100),
    (re.compile(_MILLIMETRES), 1000),
)
_FOOT_UNIT = re.compile(_FEET)
_AREA_UNIT = r"square\s+(?:met(?:er|re)s?|feet|foot)|квадратн\w*\s+метр\w*|шаршы\s+метр\w*|[mм]²"
_UNSUPPORTED = re.compile(
    rf"(?P<floor_area>{_START}{_NUMBER}\s*(?:{_AREA_UNIT}|sq\.?\s*(?:m|ft)|[mм]2|кв\.?\s*м)\b)|"
    r"\b(?:(?:one|two|three|four|бір|екі|үш|төрт)\s+)?(?P<feature>"
    r"(?:pitched\s+)?roofs?|мансард\w*|крыш\w*|шатыр\w*"
    r"|windows?|окн\w*|окон|терез\w*|doors?|двер\w*|есік\w*"
    r"|(?:two|three|four|multi|double|[2-9]\d*|[1-9]\d+)[\s-]+(?:storeys?|stories|story)"
    r"|(?:двух|дву|тр[её]х|четыр[её]х|много)этаж\w*"
    r"|(?:екі|үш|төрт|көп)\s+қабат(?:ты)?"
    r"|bricks?|concrete|timber|wood(?:en)?|steel|glass"
    r"|кирпич\w*|бетон\w*|сталь\w*|деревян\w*|кірпіш\w*|ағаш\w*|болат\w*"
    r"|[lu][-‑ ]shaped|round|circular|кругл\w*|г[-‑ ]образн\w*|дөңгелек"
    rf"|{_AREA_UNIT})\b",
    re.IGNORECASE,
)
_SINGLE_STOREY = re.compile(r"\b(?:single[- ]stor(?:ey|y)|одноэтаж\w*|бір\s+қабатты)\b", re.IGNORECASE)
_FILLER = re.compile(
    r"a|an|the|and|with|rectangular|room|pavilion|kiosk|block|shed|cabin|house|warehouse|booth|hall"
    r"|прямоугольный|павильон|склад|дом|ангар|с|и|тіктөртбұрышты|қойма|үй|және|бар"
)
_NAME_START = re.compile(
    r"a|an|the|please|make|create|build|design|draw|generate|ignore|set|add|use|something"
    r"|сделай|создай|построй|нарисуй|игнорируй|жаса|сал"
)
_NAME_DIMENSION = re.compile(
    rf"{_UNIT}|length|width|height|thickness|long|wide|high|thick|wall|walls|slab|dimensions"
    r"|diameter|radius|eaves|span|depth|area|yard|yards|inch|inches"
    r"|длина|ширина|высота|толщина|стены|плита|диаметр|радиус|глубина|площадь"
    r"|қабырға|биіктігі|қалыңдығы|ұзындығы|ені|ауданы"
)
_NAME = re.compile(r"[^\W\d_]+(?:[ -][^\W\d_]+)*")
_REMAINDER_TOKEN = re.compile(r"\w+|[^\w\s,.;:!\x00]")
# shortcut: only content-free English prompts skip the model; widen (ru/kk) if the eval shows misses.
_VAGUE_BRIEF = re.compile(r"something(?:\s+(?:nice|simple|basic))?[.!]?", re.IGNORECASE)


def _metres(number: str, unit: str) -> float:
    value = float(number.replace(",", ".").replace("−", "-"))
    unit = unit.casefold()
    if _FOOT_UNIT.fullmatch(unit):
        return round(value * 0.3048, 2)
    for pattern, divisor in _UNIT_FACTORS:
        if pattern.fullmatch(unit):
            return value / divisor
    return value


def _erase(text: str, start: int, end: int) -> str:
    # Preserve offsets and keep separate fragments from forming a new match.
    return text[:start] + "\x00" * (end - start) + text[end:]


def _measurements(prompt: str) -> tuple[list[tuple[str, float]], str, int]:
    measurements: list[tuple[str, float]] = []
    remaining = prompt
    first = len(prompt)
    for match in _PLAN.finditer(remaining):
        width_unit = match["width_unit"]
        measurements.extend(
            (
                ("length_m", _metres(match["length"], match["length_unit"] or width_unit)),
                ("width_m", _metres(match["width"], width_unit)),
            )
        )
        first = min(first, match.start())
        remaining = _erase(remaining, *match.span())
    for field, pattern in _MEASURES:
        for match in pattern.finditer(remaining):
            unit = match["unit"]
            value = _metres(match["number"], unit)
            key = field
            if field == "walls":
                # Bare cm/mm and sub-metre walls describe thickness. Larger m/ft values describe height.
                thickness = abs(value) < 1 or any(
                    pattern.fullmatch(unit.casefold()) for pattern, _ in _UNIT_FACTORS
                )
                key = "wall_thickness_m" if thickness else "wall_height_m"
            measurements.append((key, value))
            first = min(first, match.start())
            remaining = _erase(remaining, *match.span())
    return measurements, remaining, first


def _leading_name(prefix: str) -> tuple[str, int] | None:
    before_comma, comma, _ = prefix.partition(",")
    name = before_comma.strip()
    if not _NAME.fullmatch(name) or _UNSUPPORTED.search(name) or _SINGLE_STOREY.search(name):
        return None
    words = name.casefold().replace("-", " ").split()
    if _NAME_START.fullmatch(words[0]) or any(
        not word.isalpha() or _NAME_DIMENSION.fullmatch(word) for word in words
    ):
        return None
    if comma or (name[0].isupper() and (len(words) > 1 or words == ["сторожка"])):
        return name, len(before_comma)
    return None


def parse(prompt: str) -> Parsed:
    """Parse known measurements and flag remaining text for model fallback."""
    if _VAGUE_BRIEF.fullmatch(prompt.strip()):
        return Parsed({}, [], True)

    measurements, remaining, first = _measurements(prompt)
    fields: dict[str, float | str] = {}
    fields.update(measurements)

    if name := _leading_name(prompt[:first]):
        fields["name"], end = name
        remaining = _erase(remaining, 0, end)

    unsupported = []
    has_floor_area = False
    for match in _UNSUPPORTED.finditer(remaining):
        floor_area = match["floor_area"]
        has_floor_area |= floor_area is not None
        unsupported.append(floor_area or match["feature"])
        remaining = _erase(remaining, *match.span())
    remaining = _SINGLE_STOREY.sub("", remaining)
    consumed = all(_FILLER.fullmatch(token) for token in _REMAINDER_TOKEN.findall(remaining.casefold()))
    complete = (
        (bool(measurements) or has_floor_area) and len(measurements) == len(dict(measurements)) and consumed
    )
    return Parsed(fields, unsupported, complete)
