import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "pilot" / "institution-onboarding.md"
ENV_VAR = re.compile(rb"\bAXIOM_[A-Z0-9_]+\b")


def test_onboarding_environment_variables_exist() -> None:
    documented = set(ENV_VAR.findall(GUIDE.read_bytes()))
    found = {
        token
        for directory in (ROOT / "src" / "axiom", ROOT / "deploy")
        for path in directory.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
        for token in ENV_VAR.findall(path.read_bytes())
    }
    assert documented
    assert not (unknown := documented - found), sorted(unknown)


def test_onboarding_relative_links_resolve() -> None:
    blocks = MarkdownIt().parse(GUIDE.read_text(encoding="utf-8"))
    broken = []
    for block in blocks:
        for inline in block.children or []:
            if inline.type != "link_open":
                continue
            href = inline.attrGet("href")
            if href is None:
                continue
            url = urlsplit(href)
            if url.scheme or url.netloc or url.path.startswith("/") or not url.path:
                continue
            if not (GUIDE.parent / unquote(url.path)).exists():
                broken.append(href)
    assert not broken, broken
