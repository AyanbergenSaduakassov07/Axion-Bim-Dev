"""Progress from inside a job child (G-32): kinds call `report`, the runner installs where it goes."""

from __future__ import annotations

from collections.abc import Callable

_slot: dict[str, Callable[[float], None]] = {}  # one job per child process, so one module slot is enough


def install(reporter: Callable[[float], None] | None) -> None:
    _slot.clear()
    if reporter is not None:
        _slot["reporter"] = reporter


def report(done: int, total: int) -> None:
    """Fraction of the job done; a no-op outside a job child (tests, CLI)."""
    reporter = _slot.get("reporter")
    if reporter is not None and total > 0:
        reporter(done / total)
