"""Column and summary headers of the CSV and XLSX exports; `en` keeps the machine names."""

# XLSX display headers per field; the CSV always keeps the machine names (stable for scripts).
FIELD_NAMES = (
    "global_id", "element_name", "ifc_class", "rule_id", "rule_version", "status", "severity", "category",
    "dimension", "expected", "actual", "message", "identity_key", "state", "assignee", "due_date", "note",
    "concept", "status_label", "basis", "fix_guidance",
)  # fmt: skip
XLSX_HEADERS = {
    "ru": (
        "Идентификатор элемента (GlobalId)", "Элемент", "Класс IFC", "Правило", "Версия правила", "Статус",
        "Критичность", "Категория", "Измерение", "Ожидалось", "Фактически", "Сообщение", "Ключ замечания",
        "Состояние", "Исполнитель", "Срок", "Примечание", "Концепт", "Статус (текст)", "Основание",
        "Как исправить",
    ),
    "kk": (
        "Элемент идентификаторы (GlobalId)", "Элемент", "IFC класы", "Ереже", "Ереже нұсқасы", "Күйі",
        "Маңыздылығы", "Санаты", "Өлшем", "Күтілген", "Нақты", "Хабарлама", "Ескертпе кілті",
        "Жай-күйі", "Орындаушы", "Мерзімі", "Ескертпе", "Концепт", "Күйі (мәтін)", "Негіз", "Түзету жолы",
    ),
}  # fmt: skip
SUMMARY_HEADERS = {
    "en": ("Gate decision", "Severity", "Status", "Count", "Rule", "Version", "Source kind", "Reference", "Edition", "Clause", "URI"),  # noqa: E501
    "ru": ("Решение шлюза", "Критичность", "Статус", "Количество", "Правило", "Версия", "Тип источника", "Ссылка", "Редакция", "Пункт", "URI"),  # noqa: E501
    "kk": ("Шлюз шешімі", "Маңыздылығы", "Күйі", "Саны", "Ереже", "Нұсқасы", "Дереккөз түрі", "Сілтеме", "Басылым", "Тармақ", "URI"),  # noqa: E501
}  # fmt: skip
