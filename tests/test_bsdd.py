"""bSDD cache downloads with a fake HTTP response and a real CLI invocation."""

import json
import urllib.request
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from typer.testing import CliRunner

from axiom.cli import app

URI = "https://identifier.buildingsmart.org/uri/nbs/uniclass2015/1"


def test_cli_caches_all_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(request: urllib.request.Request, *, timeout: float) -> BytesIO:
        url = urlsplit(request.full_url)
        assert url.netloc == "api.bsdd.buildingsmart.org"
        assert url.path == "/api/Dictionary/v1/Classes"
        assert timeout > 0
        query = parse_qs(url.query)
        assert query["Uri"] == [URI]
        offset = int(query["Offset"][0])
        codes = {0: ["Ss_25_10_30", "Pr_20_93_52_14"], 2: ["EF_25_10"]}[offset]
        return BytesIO(json.dumps({"classesTotalCount": 3, "classes": [{"code": c} for c in codes]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    result = CliRunner().invoke(app, ["bsdd-cache", URI])
    assert result.exit_code == 0, result.output
    cache = json.loads((tmp_path / "bsdd" / "nbs-uniclass2015-1.json").read_text())
    assert cache == {
        "dictionary_uri": URI,
        "fetched_at": cache["fetched_at"],
        "codes": ["EF_25_10", "Pr_20_93_52_14", "Ss_25_10_30"],
    }
    assert datetime.fromisoformat(cache["fetched_at"]).utcoffset() == timedelta(0)


def test_bad_second_page_keeps_previous_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = iter([b'{"classesTotalCount": 2, "classes": [{"code": "Ss_25_10_30"}]}', b'{"classes": [42]}'])

    def urlopen(request: urllib.request.Request, *, timeout: float) -> BytesIO:
        return BytesIO(next(pages))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    cache = tmp_path / "cache.json"
    cache.write_text("previous cache")
    result = CliRunner().invoke(app, ["bsdd-cache", URI, "--out", str(cache)])
    assert result.exit_code != 0
    assert "Invalid bSDD response" in result.output
    assert cache.read_text() == "previous cache"
