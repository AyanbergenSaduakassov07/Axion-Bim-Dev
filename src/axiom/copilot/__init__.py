from contextvars import ContextVar
from threading import Event

# The threadpool copies this request context through the synchronous copilot service.
cancel_event: ContextVar[Event | None] = ContextVar("copilot_cancel_event", default=None)
