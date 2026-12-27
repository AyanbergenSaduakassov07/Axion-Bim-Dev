"""Pre-check report in the shape of an expert conclusion (Order 225, п. 6 and п. 10).

Advisory only: nothing here feeds the gate or the certificate. Quotes come verbatim from
standards/kz/norm-register.yaml; a clause without a register row has `quote=None`, never a paraphrase.
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta, timezone
from functools import cache
from typing import Any, Literal

import yaml
from pydantic import BaseModel, PrivateAttr

from axiom.findings import Finding
from axiom.i18n import tr
from axiom.services.precheck import PreCheckLine
from axiom.standards import standards_root

DISCLAIMER = (
    "Предварительная проверка Axiom, не является экспертным заключением (Приказ МПС РК № 225, п. 7–8)"
)
NOT_IN_MODEL = "в модели не указано"
NEEDS_INPUT = "needs_input"

# code -> (title, ИТЗ section codes carried by models of this section)
SECTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "АР": ("Архитектурные решения", ("АР",)),
    "КЖ/КР": ("Конструктивные решения", ("КЖ", "КР", "КМ", "КМД")),
    "ОВ": ("Отопление и вентиляция", ("ОВ",)),
    "ВК": ("Водоснабжение и канализация", ("ВК",)),
    "ЭО": ("Электрооборудование", ("ЭЛ", "ЭО")),
    "ПБ": ("Пожарная безопасность", ()),
    "ГП": ("Генеральный план", ()),
}
_RULE_SECTION = {"KZ-FIRE-": "ПБ", "KZ-MGN-": "АР"}
_MISSING_INPUT_RU = {
    "corridor:class_unknown": "класс функциональной пожарной опасности здания",
    "corridor:geometry_unknown": "геометрия контура коридора",
    "corridor:height_unknown": "высота коридора в свету или геометрия для её измерения",
    "corridor:length_unknown": "геометрия коридора для измерения длины секции",
    "corridor:occupancy_unknown": "число людей в помещениях, выходящих в коридор",
    "door:route_unknown": "признак принадлежности двери к доступному маршруту",
    "door:width_unknown": "ширина дверного проёма в свету",
    "exit:class_unknown": "класс функциональной пожарной опасности помещения",
    "exit:corridor_length_unknown": "геометрия коридора для измерения его длины",
    "exit:fire_exit_unknown": "признак эвакуационного выхода у дверей (Pset_DoorCommon.FireExit)",
    "exit:height_unknown": "высота выхода в свету и признак выхода с технического этажа",
    "exit:occupancy_unknown": "число людей в помещениях, обслуживаемых выходом",
    "exit:perimeter_unknown": "геометрия помещения для измерения периметра",
    "exit:position_unknown": "координаты эвакуационных выходов и единица длины проекта",
    "exit:width_unknown": "ширина эвакуационного выхода в свету",
    "landing:geometry_unknown": "геометрия площадки и лестничных маршей, единица длины проекта",
    "object_type:unknown": "функциональное назначение здания",
    "ramp:exception_unknown": "условия стеснённой площадки и высота подъёма марша пандуса",
    "ramp:slope_unknown": "уклон марша пандуса с единицей измерения или его трёхмерная ось",
    "ramp:width_unknown": "ширина марша пандуса в свету",
    "stair:headroom_unknown": "высота прохода над лестничным маршем в свету",
    "stair:occupancy_partial": "недостающие данные о числе людей в помещениях этажа",
    "stair:occupancy_unknown": "отметки этажей и число людей в помещениях",
    "stair:rise_unknown": "геометрия лестницы или маршей для измерения высоты подъёма",
    "stair:riser_unknown": "высота подступенка",
    "stair:storeys_unknown": "отметки этажей и единица длины проекта",
    "stair:tread_unknown": "глубина проступи",
    "stair:width_unknown": "измеримая ширина лестничного марша",
    "travel:position_unknown": "координаты двери квартиры и единица длины проекта",
    "travel:target_unknown": "геометрия лестничного марша или расположение наружной двери на этаже",
}
_CUSTOMER = {"CLIENT", "OWNER", "BUILDINGOWNER"}
_DESIGNER = {"ARCHITECT", "ENGINEER", "CONSULTANT", "STRUCTURALENGINEER", "MECHANICALENGINEER"}
_DESIGNER |= {"ELECTRICALENGINEER", "CIVILENGINEER", "PLUMBINGENGINEER", "HVACENGINEER"}
_CONTRACTOR = {"CONTRACTOR", "MAINCONTRACTOR", "SUBCONTRACTOR"}
_LEVEL_KEYS = ("ResponsibilityLevel", "УровеньОтветственности", "Уровень ответственности")
_SZZ_KEYS = ("SanitaryProtectionZone", "SZZ", "СЗЗ")

Verdict = Literal["no_blocking_remarks", "remarks_to_fix", "cannot_assess"]
SectionVerdict = Literal["conforms", "partly_assessed", "remarks", "cannot_assess"]
_VERDICT_RU = {
    "no_blocking_remarks": "Блокирующих замечаний по выполненным проверкам нет",
    "remarks_to_fix": "Есть замечания к устранению",
    "cannot_assess": "Оценить невозможно",
}
_SECTION_VERDICT_RU = {
    "conforms": "Замечаний по выполненным проверкам нет",
    "partly_assessed": "Проверено частично: по выполненным проверкам замечаний нет, нужны исходные данные",
    "remarks": "Есть замечания",
    "cannot_assess": "Оценить невозможно",
}
_CHECK_RU = {"ok": "замечаний нет", "issues": "есть замечания", "not_checked": "не проверено"}
_ITZ_RU = {
    "ok": "раздел есть в модели",
    "missing": "раздела нет в модели",
    "not_required": "не требуется ИТЗ",
}


class BasicField(BaseModel):
    key: str
    label: str
    values: list[str]
    status: Literal["declared", "not in model"]  # API token, not shown to the reader


class Remark(BaseModel):
    kind: Literal["remark", "needs_input"]
    rule_id: str
    document: str | None
    edition: str | None
    clause: str | None
    quote: str | None
    register_status: str | None
    global_ids: list[str]
    element_count: int
    measured: str | None
    required: str | None
    message: str
    fix: str


class SectionBlock(BaseModel):
    code: str
    title: str
    verdict: SectionVerdict
    itz: Literal["ok", "missing", "not_required"]
    remarks: list[Remark]
    needs_input: list[Remark]
    expert_name: str = ""  # unused, never printed; kept so the API schema is unchanged
    expert_certificate: str = ""


class TepRow(BaseModel):
    key: str
    label: str
    measured: float | None
    unit: str
    declared: list[str]
    status: str
    clause: str
    global_id: str | None


class Declared(BaseModel):
    status: Literal["declared", "needs_input"]
    value: str | None


class Summary(BaseModel):
    verdict: Verdict
    remark_count: int
    needs_input_count: int
    checks: list[PreCheckLine]
    tep: list[TepRow]
    responsibility_level: Declared
    szz: Declared


class Conclusion(BaseModel):
    disclaimer: str
    audit_id: int
    basic_data: list[BasicField]
    sections: list[SectionBlock]
    summary: Summary
    _run: tuple[tuple[str, str], ...] = PrivateAttr(default=())  # export header; kept out of the API schema
    _advisory_kz: int = PrivateAttr(default=0)  # open findings of unverified KZ norms; set by the service


@cache
def register() -> dict[str, dict[str, Any]]:
    """Register rows by id, each with its document's edition and review status."""
    data = yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))
    return {
        row["id"]: {**row, "edition": doc["edition"], "doc_status": doc["status"]}
        for doc in data["documents"]
        for row in doc["clauses"]
    }


def _names(passport: dict | None, roles: set[str]) -> list[str]:
    found = []
    for party in (*(passport or {}).get("organisations", ()), *(passport or {}).get("actors", ())):
        attrs = party["attributes"]
        declared = {str(r["attributes"].get("Role") or "").upper() for r in party.get("roles", ())}
        if declared & roles and (name := attrs.get("Name") or attrs.get("FamilyName")):
            found.append(str(name))
    return sorted(set(found))


def _document_names(items: Iterable[dict]) -> list[str]:
    names = (i["attributes"].get("Name") or i["attributes"].get("Identification") for i in items)
    return sorted({str(n) for n in names if n})


def basic_data(passport: dict | None) -> list[BasicField]:
    p = passport or {}
    rows = [
        ("project", "Наименование проекта", _document_names(p.get("projects", ()))),
        ("customer", "Заказчик", _names(passport, _CUSTOMER)),
        ("designer", "Проектная организация", _names(passport, _DESIGNER)),
        ("contractors", "Подрядчик, генподрядчик, субподрядчики", _names(passport, _CONTRACTOR)),
        ("source_documents", "Исходные материалы", _document_names(p.get("documents", ()))),
        ("permit_documents", "Разрешительные документы", _document_names(p.get("approvals", ()))),
    ]
    return [
        BasicField(key=k, label=label, values=v, status="declared" if v else "not in model")
        for k, label, v in rows
    ]


def _declared_property(passport: dict | None, keys: tuple[str, ...]) -> Declared:
    scopes = [*(passport or {}).get("buildings", ()), *(passport or {}).get("sites", ())]
    for scope in scopes:
        for pset in scope.get("property_sets", ()):
            for member in pset.get("members", ()):
                attrs = member["attributes"]
                if attrs.get("Name") in keys and attrs.get("NominalValue") not in (None, ""):
                    return Declared(status="declared", value=str(attrs["NominalValue"]))
    return Declared(status=NEEDS_INPUT, value=None)


def _tep_rows(tep: list[dict]) -> list[TepRow]:
    return [
        TepRow(
            key=i["key"],
            label=i["label"],
            measured=i["measured"],
            unit=i["unit"],
            declared=[f"{d['value']:g} ({d['source']})" for d in i["declared"]],
            status=i["status"],
            clause=i["method"],
            global_id=i["global_id"],
        )
        for i in tep
        if i["ifc_class"] == "IfcBuilding"
    ]


def _citation(rule: dict | None, finding: Finding) -> tuple[str | None, str | None]:
    src = (rule or {}).get("source") or {}
    document = finding.evidence.get("document") or src.get("reference")
    clause = finding.evidence.get("clause") or src.get("clause")
    return document, clause


def _register_key(rule: dict | None, finding: Finding) -> str | None:
    if rid := finding.evidence.get("register_row_id"):
        return rid
    if finding.rule_id.startswith("KZ-FIRE-"):
        document, clause = _citation(rule, finding)
    else:
        src = (rule or {}).get("source") or {}
        document, clause = src.get("reference"), src.get("clause")
    return f"{document} {clause}" if document and clause else None


def _section_of(rule_id: str, key: str | None) -> str | None:
    for prefix, code in _RULE_SECTION.items():
        if rule_id.startswith(prefix):
            return code
    row = register().get(key or "")
    tag = row.get("section") if row else None
    return next((code for code, (_, tags) in SECTIONS.items() if tag == code or tag in tags), None)


def _needs_input_message(finding: Finding, message: str, document: str | None) -> str:
    if message and message != finding.message:
        return message
    if finding.issue_key == "object_type:unknown":
        message = message.replace(" (needs input: object type)", "")
    prose = message
    if " §" in message or (document and message.startswith(document)):
        prose = message.partition(". ")[2]
    if re.match(r"[А-ЯЁа-яё]{2,}\b", prose):
        return message
    missing = _MISSING_INPUT_RU.get(finding.issue_key, f"данные модели для проверки {finding.rule_id}")
    return f"Требуются исходные данные: {missing}."


def _remark(group: list[Finding], rule: dict | None, key: str | None) -> Remark:
    first = group[0]
    row = register().get(key or "")
    src = (rule or {}).get("source") or {}
    document, clause = _citation(rule, first)
    needs_input = first.status not in ("fail", "warning")
    ids = sorted(
        {g for f in group for g in ([f.global_id] if f.global_id else f.evidence.get("element_ids", []))}
    )
    required, measured = tr("ru", first.expected), tr("ru", first.actual)
    message = tr("ru", first.message) or ""
    return Remark(
        kind="needs_input" if needs_input else "remark",
        rule_id=first.rule_id,
        document=document,
        edition=first.evidence.get("edition") or src.get("edition"),
        clause=clause,
        quote=row["quote"] if row else None,
        register_status=row["doc_status"] if row else None,
        global_ids=ids,
        element_count=sum(f.evidence.get("count", 1) if f.global_id is None else 1 for f in group),
        measured=measured,
        required=required,
        message=_needs_input_message(first, message, document) if needs_input else message,
        fix=(
            f"Указать в модели: {required or first.issue_key}"
            if needs_input
            else f"Привести к требованию: {required}"
            if required
            else "Устранить отклонение от нормы"
        ),
    )


def _remarks(
    findings: Iterable[Finding], rules: dict[str, dict]
) -> tuple[dict[str, list[Remark]], dict[str, list[Remark]]]:
    groups: dict[tuple, list[Finding]] = defaultdict(list)
    for f in findings:
        if f.status in ("pass", "not_applicable"):
            continue
        key = _register_key(rules.get(f.rule_id), f)
        if (code := _section_of(f.rule_id, key)) and f.rule_id.startswith(
            ("KZ-FIRE-", "KZ-MGN-", "KZ-NORM-")
        ):
            groups[(code, f.rule_id, f.issue_key, f.status in ("fail", "warning"), key)].append(f)
    found: dict[str, list[Remark]] = defaultdict(list)
    needed: dict[str, list[Remark]] = defaultdict(list)
    for (code, rule_id, _issue, is_remark, key), group in groups.items():
        (found if is_remark else needed)[code].append(_remark(group, rules.get(rule_id), key))
    return found, needed


def _evaluated(counts: dict[str, dict[str, int]], rules: dict[str, dict]) -> set[str]:
    """Sections where at least one norm rule returned pass, warning or fail."""
    done = set()
    for rule_id, outcomes in counts.items():
        if not rule_id.startswith(("KZ-FIRE-", "KZ-MGN-", "KZ-NORM-")):
            continue
        if any(outcomes.get(s) for s in ("pass", "warning", "fail")):
            src = (rules.get(rule_id) or {}).get("source") or {}
            key = f"{src.get('reference')} {src.get('clause')}"
            if code := _section_of(rule_id, key):
                done.add(code)
    return done


def _itz(code: str, required: list[str], tagged: set[str]) -> Literal["ok", "missing", "not_required"]:
    mine = set(SECTIONS[code][1]) | {code}
    if not mine & set(required):
        return "not_required"
    return "ok" if mine & tagged else "missing"


def build_conclusion(  # noqa: PLR0913 - one input per source
    audit_id: int,
    *,
    passport: dict | None,
    tep: list[dict],
    findings: Iterable[Finding],
    summary: dict,
    required_sections: list[str],
    model_tags: set[str],
    checks: list[PreCheckLine],
    run: tuple[tuple[str, str], ...] = (),
) -> Conclusion:
    rules = {r["id"]: r for r in summary.get("rules", ())}
    found, needed = _remarks(findings, rules)
    evaluated = _evaluated(summary.get("counts", {}), rules)
    blocks = []
    for code, (title, _) in SECTIONS.items():
        itz = _itz(code, required_sections, model_tags)
        if found[code]:
            verdict: SectionVerdict = "remarks"
        elif code in evaluated and itz != "missing":
            verdict = "partly_assessed" if needed[code] else "conforms"
        else:
            verdict = "cannot_assess"
        blocks.append(
            SectionBlock(
                code=code,
                title=title,
                verdict=verdict,
                itz=itz,
                remarks=found[code],
                needs_input=needed[code],
            )
        )
    tep_rows = _tep_rows(tep)
    by_key = {c.key: c for c in checks}
    has_issue = (
        any(b.remarks for b in blocks)
        or any(r.status == "differ" for r in tep_rows)
        or any(by_key[k].status == "issues" for k in by_key if k != "documentation")
    )
    unchecked = any(b.verdict == "cannot_assess" for b in blocks) or any(
        c.status == "not_checked" for c in checks if c.key != "documentation"
    )
    verdict_all: Verdict = (
        "remarks_to_fix" if has_issue else "cannot_assess" if unchecked else "no_blocking_remarks"
    )
    result = Conclusion(
        disclaimer=DISCLAIMER,
        audit_id=audit_id,
        basic_data=basic_data(passport),
        sections=blocks,
        summary=Summary(
            verdict=verdict_all,
            remark_count=sum(len(b.remarks) for b in blocks),
            needs_input_count=sum(len(b.needs_input) for b in blocks),
            checks=checks,
            tep=tep_rows,
            responsibility_level=_declared_property(passport, _LEVEL_KEYS),
            szz=_declared_property(passport, _SZZ_KEYS),
        ),
    )
    result._run = run
    return result


_ASTANA = timezone(timedelta(hours=5))  # Kazakhstan has one zone, UTC+5, since 2024-03


@cache
def register_meta() -> tuple[str, str]:
    """(catalogue snapshot, review status) of the norm register file."""
    data = yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))
    return str(data.get("catalogue_snapshot", "—")), str(data.get("review_status", "—"))


def run_header(
    *, file_name: str, file_sha256: str, ruleset_version: str, engine_version: str, audited_at: str | None
) -> tuple[tuple[str, str], ...]:
    """Run data printed at the top of every export so the note traces back to one run."""
    snapshot, review = register_meta()
    when = "—"
    if audited_at:
        moment = datetime.fromisoformat(audited_at)
        if moment.tzinfo is None:  # stored audit times are UTC; astimezone would read naive as server-local
            moment = moment.replace(tzinfo=UTC)
        when = moment.astimezone(_ASTANA).strftime("%d.%m.%Y %H:%M (Астана)")
    return (
        ("Файл модели", file_name),
        ("Контрольная сумма файла (SHA-256)", file_sha256),
        ("Версия набора правил", ruleset_version),
        ("Реестр норм РК", f"выгрузка каталога {snapshot}, статус: {review} (не проверен специалистом РК)"),
        ("Версия программы", engine_version),
        ("Выполнил", "не фиксируется в данных проверки"),
        ("Дата и время проверки", when),
    )


def _remark_lines(r: Remark) -> list[tuple[str, str]]:
    cite = " ".join(p for p in (r.document, r.edition, f"п. {r.clause}" if r.clause else None) if p)
    lines = [("li", f"{cite or r.rule_id}")]
    if r.quote:
        lines.append(("q", f"«{r.quote}»"))
    elif r.document:
        lines.append(("q", f"цитата отсутствует в реестре норм ({r.rule_id})"))
    if r.global_ids:
        extra = f" (всего элементов: {r.element_count})" if r.element_count > len(r.global_ids) else ""
        lines.append(("p", f"Элементы (GlobalId): {', '.join(r.global_ids)}{extra}"))
    lines.append(("p", f"Измерено: {r.measured or '—'}; требуется: {r.required or '—'}"))
    lines.append(("p", f"Что исправить: {r.fix}"))
    return lines


def blocks(c: Conclusion) -> list[tuple[str, str]]:
    """Document as (kind, text) pairs; shared by the Markdown and HTML renderers."""
    out = [
        ("note", c.disclaimer),
        (
            "h1",
            "Справка автоматической предварительной проверки информационной модели "
            "(структура по Приказу МПС РК № 225, п. 6). Не является заключением экспертизы.",
        ),
    ]
    out += [("p", f"{k}: {v}") for k, v in c._run]
    out.append(("h2", "1. Основные данные по проекту (п. 6.1)"))
    out += [("p", f"{f.label}: {'; '.join(f.values) if f.values else NOT_IN_MODEL}") for f in c.basic_data]
    out.append(("h2", "2. Результаты автоматических проверок по разделам (п. 6.2)"))
    for s in c.sections:
        out.append(("h3", f"{s.code} — {s.title}"))
        out.append(("p", f"{_SECTION_VERDICT_RU[s.verdict]}. ИТЗ: {_ITZ_RU[s.itz]}."))
        for r in s.remarks:
            out += _remark_lines(r)
        for r in s.needs_input:
            out.append(("p", f"Нужен ввод: {r.rule_id}. {r.message}"))
    sm = c.summary
    out.append(("h2", "3. Итоги проверок и ТЭП (п. 6.3)"))
    out.append(
        (
            "p",
            f"Итог: {_VERDICT_RU[sm.verdict]}. Замечаний: {sm.remark_count}, "
            f"нужен ввод: {sm.needs_input_count}.",
        )
    )
    if c._advisory_kz:
        out.append(("p", _ADVISORY_RU.format(n=c._advisory_kz)))
    out += [("p", f"{k.label}: {_CHECK_RU[k.status]}. {k.evidence}") for k in sm.checks]
    for t in sm.tep:
        measured = f"{t.measured:g} {t.unit}" if t.measured is not None else "не измерено"
        declared = ", ".join(t.declared) or "не заявлено"
        out.append(("li", f"ТЭП {t.label}: заявлено {declared}; измерено {measured}; {t.status}. {t.clause}"))
    out.append(("p", f"Уровень ответственности: {sm.responsibility_level.value or 'требуются данные'}"))
    out.append(("p", f"СЗЗ (расстояние, класс опасности): {sm.szz.value or 'требуются данные'}"))
    out.append(("note", c.disclaimer))
    return out


_ADVISORY_RU = (
    "Замечаний по нормам РК: {n}. Они не блокируют приёмку, но остаются в списке замечаний: "
    "реестр норм не проверен специалистом РК."
)
_MD = {"h1": "# {}", "h2": "## {}", "h3": "### {}", "li": "- {}", "q": "  > {}", "p": "{}", "note": "*{}*"}


def render_markdown(c: Conclusion) -> str:
    return "\n\n".join(_MD[kind].format(text) for kind, text in blocks(c)) + "\n"


def render_html(c: Conclusion) -> str:
    tags = {"h1": "h1", "h2": "h2", "h3": "h3", "li": "p", "q": "blockquote", "p": "p", "note": "p"}
    body = "\n".join(
        f"<{tags[k]}{' class=note' if k == 'note' else ''}>{html.escape(t)}</{tags[k]}>" for k, t in blocks(c)
    )
    head = (
        '<!doctype html><html lang="ru"><meta charset="utf-8"><title>Справка предварительной проверки</title>'
    )
    return f"{head}<body>{body}</body></html>"
