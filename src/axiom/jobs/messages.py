"""Localized messages for queue admission errors."""

LIMIT_MESSAGES = {
    "queue_full": (
        "You already have {limit} jobs queued or running; wait for one to finish.",
        "У вас уже {limit} задач в очереди; дождитесь завершения.",
        "Кезекте {limit} тапсырма бар; біреуі аяқталғанша күтіңіз.",
    ),
    "upload_rate_limited": (
        "Upload limit of {limit} per hour reached; try again later.",
        "Лимит загрузок {limit} в час исчерпан; повторите позже.",
        "Сағатына {limit} жүктеу шегі таусылды; кейінірек қайталаңыз.",
    ),
}
