import re
from pathlib import Path

PILOT = Path(__file__).resolve().parents[1] / "docs" / "pilot"


def _numbers(name: str) -> set[str]:
    return set(re.findall(r"\d+", (PILOT / name).read_text(encoding="utf-8")))


def test_scope_kk_has_same_figures_as_scope_ru():
    assert _numbers("scope.kk.md") == _numbers("scope.ru.md")


def test_scope_kk_keeps_disclaimers():
    text = (PILOT / "scope.kk.md").read_text(encoding="utf-8")
    assert "ЭЦҚ емес" in text and "native linguist pass" in text
