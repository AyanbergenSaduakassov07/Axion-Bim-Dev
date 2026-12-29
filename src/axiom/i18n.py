# ruff: noqa: E501 - translation tables read better unwrapped
"""Display translation of backend texts (rule messages, expected/actual, report labels).

Stored findings stay English: translation happens only when a response or report is rendered with
`lang=ru`. Tokens (status, severity, event, rule ids, IFC classes) are never translated here.
Text without a matching entry passes through unchanged (e.g. IDS facet results, which come from the IDS file).
"""

from __future__ import annotations

import re
from typing import Literal

Lang = Literal["en", "ru", "kk"]
LANGS: tuple[str, ...] = ("en", "ru", "kk")

_C = r"(Ifc\w+)"
# (pattern, Russian template using \1, \2 ...); patterns are matched against the whole text
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(p), r)
    for p, r in (
        (rf"{_C} has no material assigned", r"\1: не назначен материал"),
        (rf"{_C} has no Name", r"\1: не заполнено имя (Name)"),
        (rf"{_C} has no classification reference", r"\1: нет ссылки на классификатор"),
        (rf"{_C} has no base quantity set", r"\1: нет базового набора количеств"),
        (rf"{_C} has no geometric representation", r"\1: нет геометрического представления"),
        (rf"{_C} is not located in any building storey", r"\1: не размещён ни на одном этаже"),
        (
            rf"{_C} is not located in any facility or spatial element",
            r"\1: не размещён ни в одном пространственном элементе",
        ),
        (r"GlobalId (\S+) is shared by (\d+) elements", r"GlobalId \1 используется \2 элементами"),
        (rf"{_C} is (\d+) m from the rest of the model", r"\1 находится в \2 м от остальной модели"),
        (r"within (\d+) m of the model centre", r"в пределах \1 м от центра модели"),
        (r"(\d+) m", r"\1 м"),
        (
            r"declared volume disagrees with geometry; likely unit-scale error \((x[\d.e+]+)\)",
            r"заявленный объём расходится с геометрией; вероятна ошибка масштаба единиц (\1)",
        ),
        (r"(\d+) elements", r"элементов: \1"),
        (r"container (?!none$)(\S+)", r"контейнер \1"),
        (
            r"(\S+)\.(\S+) within (x[\d.e+]+) of geometry volume",
            r"\1.\2 в пределах \3 от объёма по геометрии",
        ),
        (r"(\S+) (\S+) m3 vs geometry (\S+) m3 \((x\S+)\)", r"\1 \2 м³, по геометрии \3 м³ (\4)"),
        (r"(\d+) subtype entities skipped", r"пропущено подтипов: \1"),
        (r"(\w+) present", r"\1 присутствует"),
        (
            r"at least (\d+) entity matching the applicability",
            r"не менее \1 объекта, подходящего под применимость",
        ),
        (r"all (\S+) subtypes checked", r"проверены все подтипы \1"),
    )
)

RU: dict[str, str] = {
    "Pre-check for Госэкспертиза (СП РК 1.02-117)": "Предварительная проверка для Госэкспертизы (СП РК 1.02-117)",
    "Pre-check, not a Госэкспертиза conclusion": "Предварительная проверка, не заключение Госэкспертизы",
    "IFC file reads without schema errors": "Файл IFC читается без ошибок схемы",
    "ITZ sections and IDS requirements present in model": "Наличие разделов и требований ИТЗ (IDS) в модели",
    "Passport and ТЭП filled in the model (not compared with drawings)": "Паспорт и ТЭП в модели заполнены (сверка с чертежами не выполняется)",
    "No open hard clashes": "Открытых физических коллизий нет",
    "Automated information check result (not an acceptance decision)": "Результат автоматической проверки информации модели (не является решением о приёмке)",
    "No blocking findings": "Без блокирующих замечаний",
    "Findings, none blocking": "Есть замечания (не блокирующие)",
    "Blocking findings": "Есть блокирующие замечания",
    "Not enough data to assess": "Недостаточно данных для оценки",
    "Result of an automated check of the information in the model. It is not an expert conclusion, an acceptance decision or confirmation of building safety. KZ norm clauses are a draft not verified by a KZ specialist; some results rest on data declared by the designer.": "Результат автоматической проверки информации в модели. Не является экспертным заключением, решением о приёмке или подтверждением безопасности здания. Пункты норм РК — черновик, не проверенный специалистом РК; часть результатов основана на данных, заявленных проектировщиком.",
    "No issues found": "Замечаний не выявлено",
    "Index {score} of 100 over {covered}% of checks run; {rest}% not checked": "Индекс {score} из 100 по {covered}% выполненных проверок; {rest}% не проверено",
    "Run data": "Данные запуска",
    "Program version": "Версия программы",
    "Rule set version": "Версия набора правил",
    "File checksum": "Контрольная сумма файла",
    "Audit time": "Время проверки",
    "Standards packs": "Пакеты стандартов",
    "Geometry checked": "Геометрия проверялась",
    "Building use": "Назначение здания",
    "Declared by the designer": "Заявлено проектировщиком",
    "{n} KZ-norm findings are advisory: they do not block acceptance but still appear as findings, and the norm register is not verified by a KZ specialist.": "Замечаний по нормам РК: {n}. Они не блокируют приёмку, но остаются в списке замечаний: реестр норм не проверен специалистом РК.",
    "Requirements file checksum": "Контрольная сумма файла требований",
    "Scoring config version": "Версия настроек оценки",
    "OK": "Замечаний не выявлено",
    "Issues found": "Есть замечания",
    "Check": "Проверка",
    "Evidence": "Данные проверки",
    "Section coverage": "Состав разделов",
    "Evaluated {checked} IFC schema, GlobalId uniqueness and bSI checks. {blocking} of {total} findings block delivery.": "Выполнено проверок схемы IFC, уникальности GlobalId и bSI: {checked}. Блокируют приёмку {blocking} из {total} замечаний.",
    "Missing {missing_sections} of {required_sections} required sections. {untagged_models} untagged models. {ids_issues} IDS issues across {ids_checked} evaluated checks.": "Отсутствуют {missing_sections} из {required_sections} требуемых разделов. Моделей без раздела: {untagged_models}. Замечаний IDS: {ids_issues} по {ids_checked} проверкам.",
    "Evaluated {passport_checked} passport and {tep_checked} ТЭП checks. {issues} findings. No stored schedule or delivery-plan result. Not compared with drawings.": "Выполнено проверок паспорта: {passport_checked}, проверок ТЭП: {tep_checked}. Замечаний: {issues}. Результат сверки с ведомостью или планом поставки не сохранён. Сверка с чертежами не выполняется.",
    "{open_hard} of {hard_total} hard clashes open. Run on {date}.": "Открыто {open_hard} из {hard_total} физических коллизий. Дата проверки {date}.",
    "No hard-clash run for this revision.": "Для этой ревизии нет проверки физических коллизий.",
    "Clash resolution was not assessed.": "Устранение коллизий не проверено.",
    "Some elements were skipped by the run.": "Часть элементов была пропущена при проверке.",
    "The run stopped before checking every element.": "Проверка остановилась до обхода всех элементов.",
    "The run used filters or a looser tolerance than the default.": "При проверке использовались фильтры или более грубый допуск, чем по умолчанию.",
    "Not all partner models in this project were included in the run.": "В проверку вошли не все смежные модели проекта.",
    "IFC schema check did not run.": "Проверка схемы IFC не выполнена.",
    "Checks did not complete for {checks}.": "Не завершены проверки ({checks}).",
    "the IFC schema": "схема IFC",
    "IFC schema validation": "валидация схемы IFC",
    "bSI rules": "правила bSI",
    "GlobalId uniqueness": "уникальность GlobalId",
    "IDS conformance": "соответствие IDS",
    "required section coverage": "состав обязательных разделов",
    "the passport": "паспорт",
    "ТЭП": "ТЭП",
    "hard clashes": "физические коллизии",
    "Rule provenance": "Происхождение правил",
    "Norm coverage": "Покрытие норм",
    "Per norm: checks run in this audit, and register clauses by what is not checked. Implemented counts clauses whose rule gave a verdict in this audit; not run means a rule is registered but produced none. References have no limit and are never evaluated; needs-input clauses wait for data the model does not carry; not covered includes clauses out of scope.":
        "По каждой норме: проверки, выполненные в этой проверке, и пункты реестра по тому, что не проверяется. Реализовано — пункты, правило которых дало результат в этой проверке; «не запускалось» — правило есть в реестре, но результата нет. У справочных положений нет предела, они не оцениваются; пункты «нужны данные» ждут сведений, которых нет в модели; в «не охвачено» входят и пункты вне области применения.",
    "Norm": "Норма",
    "Checks run": "Выполнено проверок",
    "References (not evaluated)": "Справочные (не оцениваются)",
    "Needs input": "Нужны данные",
    "Not covered": "Не охвачено",
    "Implemented": "Реализовано",
    "Not run": "Не запускалось",
    "not catalogued": "не каталогизировано",
    "KZ norms not checked": "Нормы РК не проверялись",
    "Review": "Проверка",
    "draft, not verified by a KZ specialist": "черновик, не проверено специалистом по нормам РК",
    "IDS: {reason}": "IDS: {reason}",
    "Rule source": "Источник правила",
    "Required inputs": "Необходимые входные данные",
    "IFC specification": "Спецификация IFC",
    "IDS requirement": "Требование IDS",
    "Project rule": "Правило проекта",
    "Heuristic": "Эвристика",
    "Edition": "Редакция",
    "Clause": "Пункт",
    "Source reference unavailable": "Ссылка на источник отсутствует",
    "Source not recorded for this audit": "Источник не сохранён для этой проверки",
    "Not recorded": "Не сохранено",
    "Check completeness": "Полнота проверки",
    "Required checks complete": "Обязательные проверки завершены",
    "Unresolved rules: {rules}": "Правила без результата: {rules}",
    "Legacy audit — rerun required": "Старая проверка — требуется повторный запуск",
    "{n} required checks are unresolved: {rules}.": "Обязательных проверок без результата: {n}; правила: {rules}.",
    "Missing inputs": "Недостающие входные данные",
    "Evidence manifest SHA-256": "SHA-256 манифеста свидетельств",
    "SHA-256 digests are integrity hashes, not electronic digital signatures (ЭЦП).": "Значения SHA-256 являются хешами целостности, а не электронной цифровой подписью (ЭЦП).",
    "Not checked": "Не проверено",
    "Unavailable input": "Недоступны входные данные",
    "Execution error": "Ошибка выполнения",
    "not checked": "не проверено",
    "unavailable input": "недоступны входные данные",
    "execution error": "ошибка выполнения",
    "rule unresolved in head": "правило без результата в новой ревизии",
    "rule unresolved in base": "правило без результата в базовой ревизии",
    # rule texts
    "none": "нет",
    "container none": "контейнер отсутствует",
    "body representation": "представление Body",
    "unique GlobalId": "уникальный GlobalId",
    "contained in a storey": "размещён на этаже",
    "contained in a spatial element": "размещён в пространственном элементе",
    "material association": "назначенный материал",
    "non-empty Name": "непустое имя (Name)",
    "classification reference": "ссылка на классификатор",
    "Qto_*BaseQuantities": "Qto_*BaseQuantities",
    "declared volume disagrees with geometry": "заявленный объём расходится с геометрией",
    "model has no IfcBuildingStorey or IfcFacility; containment cannot be assessed":
        "в модели нет IfcBuildingStorey или IfcFacility; размещение проверить нельзя",
    "no entities matching the applicability": "нет объектов, подходящих под применимость",
    "0 matching entities": "подходящих объектов: 0",
    # report labels
    "Axiom audit report": "Отчёт Axiom о проверке",
    "Model audit report": "Отчёт о проверке модели",
    "Unnamed project": "Проект без названия",
    "Concept only — not for construction.": "Только концепция — не для строительства.",
    "revision": "ревизия",
    "audited": "проверено",
    "Model Health Index": "Индекс качества модели (MHI)",
    "Score withheld: blocking findings ({ids}) must be fixed first.":
        "Балл не рассчитан: сначала нужно устранить блокирующие замечания ({ids}).",
    "checks evaluated": "проверок выполнено",
    "findings": "замечаний",
    "Dimension": "Критерий",
    "Score": "Балл",
    "Weight": "Вес",
    "Passed": "Выполнено",
    "Failed": "Нарушено",
    "Not evaluated": "Не проверено",
    "The MHI measures information completeness and consistency of the model file. It is not a structural or "
    "safety assessment.": "MHI оценивает полноту и согласованность информации в файле модели. Это не оценка "
    "конструкций и не оценка безопасности.",
    "Findings": "Замечания",
    "Model passport and ТЭП": "Паспорт модели и ТЭП",
    "No declared units": "Единицы измерения не заданы",
    "Authoring applications": "Программы-источники",
    "Organisations": "Организации",
    "Project creation time": "Дата создания проекта",
    "IFC declarations and linked records": "Объявления IFC и связанные записи",
    "Axiom geometric method": "Геометрический метод Axiom",
    "Indicator": "Показатель",
    "Measured": "Измерено",
    "Declared": "Заявлено",
    "Method": "Метод",
    "No building indicators in this model": "В модели нет показателей здания",
    "Calculation rules: source pending": "Расчётные правила: источник уточняется",
    "Model Health Index, 0–100": "Индекс качества модели (MHI), 0–100",
    "Declared-basis passes rest on model-author flags (Axiom_KzNorm) and are not independently verified.": "Выполнено по заявленному признаку автора модели (Axiom_KzNorm), независимо не проверено.",
    "Model passport and indicators were not recorded for this audit. Rerun the audit to include them.": (
        "Паспорт модели и показатели не записаны для этой проверки. Повторите проверку, чтобы их получить."
    ),
    "No findings: every evaluated check passed or did not apply.":
        "Замечаний нет: все выполненные проверки пройдены или неприменимы.",
    "{n} more of rule {rule} not listed; see the app":
        "Ещё {n} замечаний по правилу {rule} не показано; см. приложение",
    "Severity": "Критичность",
    "Status": "Статус",
    "Rule": "Правило",
    "Element": "Элемент",
    "Expected": "Ожидалось",
    "Actual": "Фактически",
    "model": "модель",
    "Changes since revision {n}": "Изменения с ревизии {n}",
    "GlobalIds look regenerated for {classes}. Element continuity cannot be trusted, so all finding events are "
    "marked uncertain.": "Похоже, GlobalId пересозданы для {classes}. Соответствие элементов ненадёжно, поэтому "
    "все изменения замечаний помечены как неоднозначные.",
    "The two audits used different IDS files; affected events are uncertain.":
        "В двух проверках использованы разные файлы IDS; затронутые изменения неоднозначны.",
    "The two audits used different rule sets; affected events are uncertain.":
        "В двух проверках использованы разные наборы правил; затронутые изменения неоднозначны.",
    "Elements": "Элементы",
    "no element changes": "элементы не изменялись",
    "Event": "Событие",
    "Note": "Примечание",
    "No new, resolved or recurring findings.": "Нет новых, устранённых или повторных замечаний.",
    "Property changes": "Изменения свойств",
    "Change": "Изменение",
    "Path": "Путь",
    "Old": "Было",
    "New": "Стало",
    "Reproducibility": "Воспроизводимость",
    "Generated by Axiom BIM ({fmt}). Re-running the same file with the same rule set, IDS and scoring config gives "
    "the same findings.": "Сформировано Axiom BIM ({fmt}). Повторная проверка того же файла с теми же правилами, IDS "
    "и настройками оценки даёт те же замечания.",
    "Delivery decision": "Решение по выдаче",
    "{n} open findings at severity {severity} or above block acceptance.":
        "Открытых замечаний с критичностью «{severity}» и выше: {n}. Они блокируют приёмку.",
    "MHI {score} is below the project minimum of {minimum}.": "MHI {score} ниже минимума проекта ({minimum}).",
    "No client requirement (IDS) was checked against this model, so the delivery cannot be accepted.":
        "Ни одно требование заказчика (IDS) не проверено на этой модели, поэтому поставка модели не может быть принята.",
    "Only {coverage}% of checks reached a verdict (minimum {minimum}%), so the delivery cannot be accepted.":
        "Только {coverage}% проверок дали результат (минимум {minimum}%), поэтому поставка модели не может быть принята.",
    "The MHI was not computed, so the delivery cannot be accepted.":
        "MHI не рассчитан, поэтому поставка модели не может быть принята.",
    "{n} findings remain open.": "Открытых замечаний: {n}.",
    "{n} findings were accepted as they are by the reviewer.": "Принято проверяющим без исправления: {n}.",
    "{n} IFC schema where-rule findings from the exporter are reported but do not block at this stage.":
        "Замечаний по правилам WHERE схемы IFC от экспортёра: {n}. На этой стадии они отображаются, но не блокируют приёмку.",
    "Gate policy: minimum MHI {minimum}; blocking severity {severity}; requirements file required: {ids}.":
        "Правила приёмки: минимальный MHI {minimum}; блокирующая критичность «{severity}»; файл требований "
        "обязателен: {ids}.",
    "The decision concerns the information in the model file. It is not a structural or safety assessment.":
        "Решение относится к информации в файле модели. Это не оценка конструкций или безопасности.",
    "yes": "да", "no": "нет",
    "accepted": "без блокирующих замечаний", "accepted with comments": "есть замечания (не блокирующие)",
    "rejected": "есть блокирующие замечания", "undecided": "недостаточно данных для оценки",
    # tokens shown in reports (display only)
    "critical": "критично", "high": "высокая", "medium": "средняя", "low": "низкая", "info": "инфо",
    "pass": "выполнено", "fail": "нарушение", "warning": "предупреждение", "error": "ошибка",
    "not evaluated": "не проверено", "not applicable": "неприменимо",
    "new": "новое", "resolved": "устранено", "persistent": "сохраняется", "recurring": "повторное",
    "withdrawn": "снято",
    "changed": "изменено", "uncertain": "неоднозначно", "added": "добавлено", "removed": "удалено",
    "modified": "изменено", "element removed": "элемент удалён", "rule version changed": "изменилась версия правила",
    "property completeness": "полнота свойств", "ids compliance": "соответствие IDS",
    "geometry integrity": "целостность геометрии", "spatial integrity": "пространственная структура",
    "material completeness": "полнота материалов", "classification quality": "качество классификации",
    "model consistency": "согласованность модели",
}  # fmt: skip


# Remaining backend texts use the existing Russian translations.
KK: dict[str, str] = {
    "Pre-check for Госэкспертиза (СП РК 1.02-117)": "Мемсараптамаға алдын ала тексеру (СП РК 1.02-117)",
    "Pre-check, not a Госэкспертиза conclusion": "Алдын ала тексеру, Мемсараптаманың қорытындысы емес",
    "IFC file reads without schema errors": "IFC файлы схема қатесіз оқылады",
    "ITZ sections and IDS requirements present in model": "Модельде ИТЗ бөлімдері мен IDS талаптары бар",
    "Passport and ТЭП filled in the model (not compared with drawings)": "Модельде паспорт пен ТЭП толтырылған (сызбалармен салыстырылмайды)",
    "No open hard clashes": "Ашық физикалық коллизиялар жоқ",
    "Automated information check result (not an acceptance decision)": "Модельдегі ақпаратты автоматты тексеру нәтижесі (қабылдау шешімі емес)",
    "No blocking findings": "Бұғаттайтын ескертпелер жоқ",
    "Findings, none blocking": "Ескертпелер бар (бұғаттамайтын)",
    "Blocking findings": "Бұғаттайтын ескертпелер бар",
    "Not enough data to assess": "Бағалауға деректер жеткіліксіз",
    "Result of an automated check of the information in the model. It is not an expert conclusion, an acceptance decision or confirmation of building safety. KZ norm clauses are a draft not verified by a KZ specialist; some results rest on data declared by the designer.": "Модельдегі ақпаратты автоматты тексеру нәтижесі. Сараптамалық қорытынды, қабылдау шешімі немесе ғимарат қауіпсіздігінің растамасы емес. ҚР нормаларының тармақтары — ҚР маманы тексермеген жоба; кейбір нәтижелер жобалаушы мәлімдеген деректерге негізделген.",
    "No issues found": "Ескертпелер анықталмады",
    "Index {score} of 100 over {covered}% of checks run; {rest}% not checked": "Индекс 100-ден {score}, орындалған тексерулердің {covered}%; {rest}% тексерілмеген",
    "Run data": "Іске қосу деректері",
    "Program version": "Бағдарлама нұсқасы",
    "Rule set version": "Ереже жиынының нұсқасы",
    "File checksum": "Файлдың бақылау сомасы",
    "Audit time": "Тексеру уақыты",
    "Standards packs": "Стандарт пакеттері",
    "Geometry checked": "Геометрия тексерілді",
    "Building use": "Ғимарат мақсаты",
    "Declared by the designer": "Жобалаушы мәлімдеген",
    "{n} KZ-norm findings are advisory: they do not block acceptance but still appear as findings, and the norm register is not verified by a KZ specialist.": "ҚР нормалары бойынша ескертпелер: {n}. Олар қабылдауға кедергі келтірмейді, бірақ ескертпелер тізімінде қалады: нормалар тізілімін ҚР маманы тексермеген.",
    "Requirements file checksum": "Талаптар файлының бақылау сомасы",
    "Scoring config version": "Бағалау баптауларының нұсқасы",
    "OK": "Ескертпелер анықталмады",
    "Issues found": "Ескертпелер бар",
    "Check": "Тексеру",
    "Status": "Күйі",
    "Evidence": "Тексеру деректері",
    "Section coverage": "Бөлімдер құрамы",
    "Evaluated {checked} IFC schema, GlobalId uniqueness and bSI checks. {blocking} of {total} findings block delivery.": "IFC схемасы, GlobalId бірегейлігі және bSI бойынша {checked} тексеру орындалды. {total} ескертпенің {blocking}-і қабылдауға кедергі.",
    "Missing {missing_sections} of {required_sections} required sections. {untagged_models} untagged models. {ids_issues} IDS issues across {ids_checked} evaluated checks.": "{required_sections} міндетті бөлімнің {missing_sections}-і жетіспейді. Бөлімі белгіленбеген модельдер саны {untagged_models}. IDS бойынша {ids_checked} тексеруде {ids_issues} ескертпе.",
    "Evaluated {passport_checked} passport and {tep_checked} ТЭП checks. {issues} findings. No stored schedule or delivery-plan result. Not compared with drawings.": "Паспорт бойынша {passport_checked}, ТЭП бойынша {tep_checked} тексеру орындалды. Ескертпелер саны {issues}. Тізімдемемен немесе жеткізу жоспарымен салыстыру нәтижесі сақталмаған. Сызбалармен салыстыру орындалмайды.",
    "{open_hard} of {hard_total} hard clashes open. Run on {date}.": "{hard_total} физикалық коллизияның {open_hard}-і ашық. Тексеру күні {date}.",
    "No hard-clash run for this revision.": "Бұл ревизия үшін физикалық коллизиялар тексерілмеген.",
    "Clash resolution was not assessed.": "Коллизиялардың жойылғаны тексерілмеді.",
    "Some elements were skipped by the run.": "Тексеру кезінде кейбір элементтер өткізіп жіберілді.",
    "The run stopped before checking every element.": "Тексеру барлық элементтерді қарап болмай тоқтады.",
    "The run used filters or a looser tolerance than the default.": "Тексеруде сүзгілер немесе әдепкі мәннен үлкенірек рұқсат етілген ауытқу қолданылды.",
    "Not all partner models in this project were included in the run.": "Тексеруге жобаның барлық серіктес модельдері енгізілмеген.",
    "IFC schema check did not run.": "IFC схемасы тексерілмеді.",
    "Checks did not complete for {checks}.": "Мына тексерулер аяқталмады ({checks}).",
    "the IFC schema": "IFC схемасы",
    "IFC schema validation": "IFC схемасын валидациялау",
    "bSI rules": "bSI ережелері",
    "GlobalId uniqueness": "GlobalId бірегейлігі",
    "IDS conformance": "IDS талаптарына сәйкестік",
    "required section coverage": "міндетті бөлімдер құрамы",
    "the passport": "паспорт",
    "ТЭП": "ТЭП",
    "hard clashes": "физикалық коллизиялар",
    "Concept only — not for construction.": "Тек тұжырымдама — құрылысқа арналмаған.",
    "Rule provenance": "Ережелердің шығу тегі",
    "Norm coverage": "Нормалар қамтуы",
    "Per norm: checks run in this audit, and register clauses by what is not checked. Implemented counts clauses whose rule gave a verdict in this audit; not run means a rule is registered but produced none. References have no limit and are never evaluated; needs-input clauses wait for data the model does not carry; not covered includes clauses out of scope.": "Әр норма бойынша: осы аудитте орындалған тексерулер және реестр тармақтарының тексерілмейтін бөлігі. Іске асырылған — осы аудитте ережесі нәтиже берген тармақтар; «орындалмады» — ереже тіркелген, бірақ нәтиже бермеген. Анықтамалық ережелерде шек жоқ, олар бағаланбайды; «дерек қажет» тармақтары модельде жоқ деректі күтеді; «қамтылмаған» ішінде өкілеттіктен тыс тармақтар да бар.",
    "Norm": "Норма",
    "Checks run": "Орындалған тексерулер",
    "References (not evaluated)": "Анықтамалық (бағаланбайды)",
    "Needs input": "Дерек қажет",
    "Not covered": "Қамтылмаған",
    "Implemented": "Іске асырылған",
    "Not run": "Орындалмады",
    "not catalogued": "каталогқа енгізілмеген",
    "KZ norms not checked": "ҚР нормалары тексерілмеді",
    "Review": "Тексеру",
    "draft, not verified by a KZ specialist": "жоба, ҚР нормалары жөніндегі маман тексермеген",
    "IDS: {reason}": "IDS: {reason}",
    "Rule source": "Ереже көзі",
    "Required inputs": "Қажетті бастапқы деректер",
    "IFC specification": "IFC спецификациясы",
    "IDS requirement": "IDS талабы",
    "Project rule": "Жоба ережесі",
    "Heuristic": "Эвристика",
    "Edition": "Басылым",
    "Clause": "Тармақ",
    "Source reference unavailable": "Дереккөз сілтемесі жоқ",
    "Source not recorded for this audit": "Бұл тексеру үшін дереккөз сақталмаған",
    "Not recorded": "Сақталмаған",
    "Check completeness": "Тексерудің толықтығы",
    "Required checks complete": "Міндетті тексерулер аяқталды",
    "Unresolved rules: {rules}": "Нәтижесі анықталмаған ережелер: {rules}",
    "Legacy audit — rerun required": "Бұрынғы тексеру — қайта іске қосу қажет",
    "{n} required checks are unresolved: {rules}.": "Нәтижесі анықталмаған міндетті тексерулер: {n}; ережелер: {rules}.",
    "Missing inputs": "Жетіспейтін кіріс деректер",
    "Evidence manifest SHA-256": "Дәлелдер манифесінің SHA-256 мәні",
    "Not checked": "Тексерілмеді",
    "Unavailable input": "Кіріс деректер қолжетімсіз",
    "Execution error": "Орындау қатесі",
    "not checked": "тексерілмеді",
    "unavailable input": "кіріс деректер қолжетімсіз",
    "execution error": "орындау қатесі",
    "revision": "ревизия",
    "rule unresolved in head": "жаңа ревизияда ереже нәтижесі анықталмаған",
    "rule unresolved in base": "базалық ревизияда ереже нәтижесі анықталмаған",
    "Changes since revision {n}": "{n}-ревизиядан бергі өзгерістер",
    "Score withheld: blocking findings ({ids}) must be fixed first.": (
        "Балл есептелмеді: алдымен қабылдауға кедергі келтіретін ескертпелерді ({ids}) түзету қажет."
    ),
    "findings": "ескертпе",
    "Findings": "Ескертпелер",
    "No findings: every evaluated check passed or did not apply.": (
        "Ескертпе жоқ: орындалған тексерулердің бәрі сәтті өтті немесе қолданылмады."
    ),
    "{n} more of rule {rule} not listed; see the app": (
        "{rule} ережесі бойынша тағы {n} ескертпе көрсетілмеген. Оларды қолданбадан қараңыз."
    ),
    "GlobalIds look regenerated for {classes}. Element continuity cannot be trusted, so all finding events are "
    "marked uncertain.": (
        "Мына IFC кластары үшін GlobalId мәндері қайта жасалған сияқты: {classes}. Элементтердің сәйкестігі "
        "сенімсіз, сондықтан ескертпелерге қатысты барлық оқиға белгісіз деп белгіленді."
    ),
    "No new, resolved or recurring findings.": "Жаңа, шешілген немесе қайталанған ескертпе жоқ.",
    "Generated by Axiom BIM ({fmt}). Re-running the same file with the same rule set, IDS and scoring config gives "
    "the same findings.": (
        "Axiom BIM ({fmt}) жасады. Сол файлды сол ережелер жиынтығымен, IDS файлымен және бағалау баптауларымен "
        "қайта тексергенде бірдей ескертпелер шығады."
    ),
    "{n} open findings at severity {severity} or above block acceptance.": (
        "Маңыздылығы «{severity}» және одан жоғары ашық ескертпелер: {n}. Олар қабылдауға кедергі келтіреді."
    ),
    "{n} findings remain open.": "Ашық ескертпелер: {n}.",
    "{n} findings were accepted as they are by the reviewer.": "Тексеруші {n} ескертпені түзетусіз қабылдады.",
    "pass": "өтті",
    "fail": "өтпеді",
    "warning": "ескерту",
    "not applicable": "қолданылмайды",
    "withdrawn": "қайтарып алынды",
    "{n} IFC schema where-rule findings from the exporter are reported but do not block at this stage.": (
        "Экспорттаушының IFC схемасының WHERE ережелері бойынша ескертпелер: {n}. "
        "Бұл кезеңде олар көрсетіледі, бірақ қабылдауды бұғаттамайды."
    ),
    # Machine-drafted, pending native review: docs/i18n-kk-machine-drafted.md
    "0 matching entities": "сәйкес объектілер: 0",
    "Actual": "Нақты",
    "Authoring applications": "Бастапқы бағдарламалар",
    "Axiom audit report": "Axiom тексеру есебі",
    "Axiom geometric method": "Axiom геометриялық әдісі",
    "Change": "Өзгеріс",
    "Declared": "Жарияланған",
    "Delivery decision": "Қабылдау шешімі",
    "Dimension": "Өлшем",
    "Element": "Элемент",
    "Elements": "Элементтер",
    "Event": "Оқиға",
    "Expected": "Күтілген",
    "Failed": "Өтпеді",
    "Gate policy: minimum MHI {minimum}; blocking severity {severity}; requirements file required: {ids}.": "Қабылдау ережелері: ең төменгі MHI {minimum}; бұғаттайтын маңыздылық «{severity}»; талаптар файлы міндетті: {ids}.",
    "IFC declarations and linked records": "IFC декларациялары және байланысты жазбалар",
    "Indicator": "Көрсеткіш",
    "MHI {score} is below the project minimum of {minimum}.": "MHI {score} жобаның ең төменгі мәнінен ({minimum}) төмен.",
    "Measured": "Өлшенген",
    "Method": "Әдіс",
    "Model Health Index": "Модель сапасының индексі (MHI)",
    "Model audit report": "Модельді тексеру есебі",
    "Model passport and indicators were not recorded for this audit. Rerun the audit to include them.": "Модель паспорты мен көрсеткіштері бұл тексеру үшін сақталмаған. Оларды алу үшін тексеруді қайта іске қосыңыз.",
    "Model passport and ТЭП": "Модель паспорты және ТЭП",
    "New": "Жаңа",
    "No building indicators in this model": "Модельде ғимарат көрсеткіштері жоқ",
    "No client requirement (IDS) was checked against this model, so the delivery cannot be accepted.": "Тапсырыс берушінің ешбір талабы (IDS) бұл модельде тексерілмеді, сондықтан модельді қабылдау мүмкін емес.",
    "No declared units": "Өлшем бірліктері көрсетілмеген",
    "Not evaluated": "Тексерілмеді",
    "Note": "Жазба",
    "Old": "Бұрынғы",
    "Only {coverage}% of checks reached a verdict (minimum {minimum}%), so the delivery cannot be accepted.": "Тексерулердің тек {coverage}% нәтиже берді (ең азы {minimum}%), сондықтан модельді қабылдау мүмкін емес.",
    "Organisations": "Ұйымдар",
    "Passed": "Өтті",
    "Path": "Жол",
    "Project creation time": "Жобаның жасалған күні",
    "Property changes": "Қасиеттердің өзгерістері",
    "Qto_*BaseQuantities": "Qto_*BaseQuantities",
    "Reproducibility": "Қайталанымдылық",
    "Rule": "Ереже",
    "SHA-256 digests are integrity hashes, not electronic digital signatures (ЭЦП).": "SHA-256 мәндері — тұтастық хештері, электрондық цифрлық қолтаңба (ЭЦҚ) емес.",
    "Score": "Балл",
    "Severity": "Маңыздылығы",
    "Calculation rules: source pending": "Есептеу ережелері: дереккөз нақтылануда",
    "Model Health Index, 0–100": "Модель сапасының индексі (MHI), 0–100",
    "Declared-basis passes rest on model-author flags (Axiom_KzNorm) and are not independently verified.": "Талапқа сәйкестік модель авторының жарияланған белгісіне (Axiom_KzNorm) негізделген, дербес тексерілмеген.",
    "The MHI measures information completeness and consistency of the model file. It is not a structural or safety assessment.": "MHI модель файлындағы ақпараттың толықтығы мен үйлесімділігін бағалайды. Бұл конструкцияларды немесе қауіпсіздікті бағалау емес.",
    "The MHI was not computed, so the delivery cannot be accepted.": "MHI есептелмеді, сондықтан модельді қабылдау мүмкін емес.",
    "The decision concerns the information in the model file. It is not a structural or safety assessment.": "Шешім модель файлындағы ақпаратқа қатысты. Бұл конструкцияларды немесе қауіпсіздікті бағалау емес.",
    "The two audits used different IDS files; affected events are uncertain.": "Екі тексеруде әртүрлі IDS файлдары қолданылды; қатысты оқиғалар белгісіз.",
    "The two audits used different rule sets; affected events are uncertain.": "Екі тексеруде әртүрлі ережелер жиынтығы қолданылды; қатысты оқиғалар белгісіз.",
    "Unnamed project": "Атауы жоқ жоба",
    "Weight": "Салмақ",
    "accepted": "бұғаттайтын ескертпелер жоқ",
    "accepted with comments": "ескертпелер бар (бұғаттамайтын)",
    "added": "қосылды",
    "audited": "тексерілді",
    "body representation": "Body көрінісі",
    "changed": "өзгерген",
    "checks evaluated": "тексеру орындалды",
    "classification quality": "жіктеу сапасы",
    "classification reference": "жіктеуішке сілтеме",
    "contained in a spatial element": "кеңістіктік элементте орналасқан",
    "contained in a storey": "қабатта орналасқан",
    "container none": "контейнер жоқ",
    "critical": "сыни",
    "declared volume disagrees with geometry": "жарияланған көлем геометриямен сәйкес келмейді",
    "element removed": "элемент жойылды",
    "error": "қате",
    "geometry integrity": "геометрияның тұтастығы",
    "high": "жоғары",
    "ids compliance": "IDS сәйкестігі",
    "info": "ақпарат",
    "low": "төмен",
    "material association": "тағайындалған материал",
    "material completeness": "материалдардың толықтығы",
    "medium": "орташа",
    "model": "модель",
    "model consistency": "модельдің үйлесімділігі",
    "model has no IfcBuildingStorey or IfcFacility; containment cannot be assessed": "модельде IfcBuildingStorey немесе IfcFacility жоқ; орналасуды тексеру мүмкін емес",
    "modified": "өзгертілді",
    "new": "жаңа",
    "no": "жоқ",
    "no element changes": "элементтер өзгерген жоқ",
    "no entities matching the applicability": "қолданылу аясына сәйкес объектілер жоқ",
    "non-empty Name": "бос емес атау (Name)",
    "none": "жоқ",
    "not evaluated": "тексерілмеді",
    "persistent": "сақталған",
    "property completeness": "қасиеттердің толықтығы",
    "recurring": "қайталанған",
    "rejected": "бұғаттайтын ескертпелер бар",
    "removed": "жойылды",
    "resolved": "шешілді",
    "rule version changed": "ереже нұсқасы өзгерді",
    "spatial integrity": "кеңістіктік құрылым",
    "uncertain": "белгісіз",
    "undecided": "бағалауға деректер жеткіліксіз",
    "unique GlobalId": "бірегей GlobalId",
    "yes": "иә",
}


def tr(lang: str, text: str | None, **vars: object) -> str | None:
    """Translate `text` for display; `{name}` placeholders are filled from `vars` in either language."""
    if text is None:
        return None
    out = KK.get(text, _ru(text)) if lang == "kk" else _ru(text) if lang == "ru" else text
    return out.format(**vars) if vars else out


def _ru(text: str) -> str:
    if text in RU:
        return RU[text]
    for pattern, template in _PATTERNS:
        m = pattern.fullmatch(text)
        if m:
            return m.expand(template)
    return text


def token(lang: str, value: str | None) -> str | None:
    """A machine token for display: `not_evaluated` -> "не проверено"."""
    labels = {
        "not_evaluated": "not checked",
        "insufficient_data": "unavailable input",
        "error": "execution error",
    }
    return None if value is None else tr(lang, labels.get(value, value.replace("_", " ")))


def localize_finding(finding: dict, lang: str) -> dict:
    if lang not in ("ru", "kk"):
        return finding
    return {**finding, **{k: tr(lang, finding.get(k)) for k in ("message", "expected", "actual")}}
