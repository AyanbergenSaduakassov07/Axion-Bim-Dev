"""On-demand bSDD class downloads and offline dictionary caches."""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode

from pydantic import BaseModel, Field, ValidationError

log = logging.getLogger(__name__)
CLASSES_URL = "https://api.bsdd.buildingsmart.org/api/Dictionary/v1/Classes"
PAGE_SIZE = 1000
TIMEOUT_S = 30


class DictionaryCache(BaseModel):
    dictionary_uri: str = Field(min_length=1)
    fetched_at: str = Field(min_length=1)
    codes: frozenset[str]
    name: str | None = None


def cache_filename(dictionary_uri: str) -> str:
    identifier = dictionary_uri.strip().casefold().removeprefix("https://identifier.buildingsmart.org/uri/")
    slug = re.sub(r"[^a-z0-9.]+", "-", identifier).strip(".-")
    return f"{slug or 'dictionary'}.json"


def _fetch_page(dictionary_uri: str, offset: int) -> tuple[list[str], int | None]:
    query = urlencode({"Uri": dictionary_uri, "Offset": offset, "Limit": PAGE_SIZE})
    request = urllib.request.Request(f"{CLASSES_URL}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            page = json.load(response)
    except ValueError as exc:
        raise ValueError(f"Invalid bSDD response at offset {offset}: expected JSON") from exc

    error = f"Invalid bSDD response at offset {offset}"
    if not isinstance(page, dict):
        raise ValueError(f"{error}: expected a dictionary object")
    rows = page.get("classes")
    total = page.get("classesTotalCount")
    if "classes" in page and rows is None and total == offset:
        rows = []
    if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
        raise ValueError(f"{error}: expected a page of classes")
    if total is not None and (type(total) is not int or total < offset + len(rows)):
        raise ValueError(f"{error}: invalid classesTotalCount")
    if page.get("classesOffset") not in (None, offset):
        raise ValueError(f"{error}: unexpected classesOffset")
    codes = []
    for row in rows:
        code = row.get("code") if isinstance(row, dict) else None
        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"{error}: expected a non-empty class code")
        codes.append(code.strip())
    return codes, total


def fetch_dictionary(dictionary_uri: str, out_path: Path) -> None:
    """Fetch all flat class pages and atomically replace the cache after a complete download."""
    dictionary_uri = dictionary_uri.strip()
    if not dictionary_uri:
        raise ValueError("Dictionary URI must not be empty")
    codes: set[str] = set()
    offset = 0
    while True:
        page_codes, total = _fetch_page(dictionary_uri, offset)
        if page_codes and codes.issuperset(page_codes):
            raise ValueError(f"Invalid bSDD response at offset {offset}: repeated class page")
        codes.update(page_codes)
        offset += len(page_codes)
        if (total is None and len(page_codes) < PAGE_SIZE) or offset == total:
            break
        if not page_codes:
            raise ValueError(f"Invalid bSDD response at offset {offset}: missing classes")

    cache = {
        "dictionary_uri": dictionary_uri,
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "codes": sorted(codes),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=out_path.parent, delete_on_close=False) as tmp:
        json.dump(cache, tmp, indent=2)
        tmp.write("\n")
        tmp.close()
        Path(tmp.name).replace(out_path)


def load_dictionaries(cache_dir: Path) -> list[DictionaryCache]:
    dictionaries = []
    for path in sorted(cache_dir.glob("*.json")):
        try:
            dictionaries.append(DictionaryCache.model_validate_json(path.read_bytes()))
        except (OSError, ValidationError) as exc:
            log.warning("Ignoring invalid bSDD cache %s: %s", path, exc)
    return dictionaries
