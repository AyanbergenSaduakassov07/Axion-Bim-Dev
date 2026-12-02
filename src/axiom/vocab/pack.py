"""Vocabulary pack loader (P16, docs/archive/p16/contract.md §1).

A pack maps project words (en/ru/kk) to IFC classes and element data paths. Validation is strict: an
unknown key, a dangling reference or an unsupported path is a PackError naming its location, so a typo
can never widen what a query may read.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from functools import cache
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

from axiom.rules import builtin_rules

SCHEMA = "axiom-vocab/1"
LANGS = ("en", "ru", "kk")
SOURCE_KINDS = ("synthetic", "project", "standard", "vendor")
VALUE_TYPES = ("string", "number", "boolean")
ATTRIBUTES = ("name", "description", "object_type", "predefined_type", "tag", "ifc_class")
PATH_KEYS = {  # kind -> (required keys, optional keys)
    "attribute": ({"name"}, set()),
    "property": ({"pset", "name"}, set()),
    "quantity": ({"qto", "name"}, set()),
    "material": (set(), set()),
    "classification": (set(), {"system"}),
}
_ID = re.compile(r"[a-z0-9_]+")
_PACK_ID = re.compile(r"[a-z0-9-]+")
_NUM = r"(?:0|[1-9][0-9]*)"
_PRE = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"  # ASCII only: \d matches any Unicode digit
_SEMVER = re.compile(
    rf"{_NUM}\.{_NUM}\.{_NUM}(?:-{_PRE}(?:\.{_PRE})*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)  # semver.org 2.0


class PackError(ValueError):
    """Invalid pack; the message starts with the offending location, e.g. 'fields[2].path'."""


@dataclass(frozen=True)
class Source:
    kind: str  # one of SOURCE_KINDS
    reference: str | None = None
    edition: str | None = None
    clause: str | None = None
    uri: str | None = None


@dataclass(frozen=True)
class FieldPath:
    kind: str
    pset: str | None = None
    qto: str | None = None
    name: str | None = None
    system: str | None = None


@dataclass(frozen=True)
class Term:
    id: str
    labels: Mapping[str, tuple[str, ...]]
    ifc_classes: tuple[str, ...]
    verified: bool
    source: Source


@dataclass(frozen=True)
class Field:
    id: str
    labels: Mapping[str, tuple[str, ...]]
    path: FieldPath
    applies_to: tuple[str, ...]
    value_type: str
    verified: bool
    source: Source
    checks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pack:
    id: str
    version: str
    title: str
    source: Source
    terms: tuple[Term, ...]
    fields: tuple[Field, ...]
    digest: str

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    def term(self, term_id: str) -> Term:
        for t in self.terms:
            if t.id == term_id:
                return t
        raise KeyError(f"term {term_id!r} not in pack {self.ref}")

    def field(self, field_id: str) -> Field:
        for f in self.fields:
            if f.id == field_id:
                return f
        raise KeyError(f"field {field_id!r} not in pack {self.ref}")

    def fields_for(self, term_id: str) -> tuple[Field, ...]:
        return tuple(f for f in self.fields if term_id in f.applies_to)

    def resolve(self, text: str, lang: str) -> Term | Field | None:
        needle = text.strip().casefold()
        for item in (*self.terms, *self.fields):
            if any(label.casefold() == needle for label in item.labels.get(lang, ())):
                return item
        return None


def _fail(where: str, why: str) -> PackError:
    return PackError(f"{where}: {why}")


def _mapping(raw: Any, where: str, required: set[str], optional: set[str] | None = None) -> dict:
    if not isinstance(raw, dict):
        raise _fail(where, "must be a mapping")
    if missing := required - raw.keys():
        raise _fail(where, f"missing {sorted(missing)}")
    if extra := raw.keys() - required - (optional or set()):
        first = sorted(map(str, extra))[0]  # YAML keys may be ints/bools/null; str() keeps sorting total
        raise _fail(f"{where}.{first}" if where else first, "unknown key")
    return raw


def _str(raw: Any, where: str, pattern: re.Pattern | None = None) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise _fail(where, "must be a non-empty string")
    if pattern and not pattern.fullmatch(raw):
        raise _fail(where, f"must match {pattern.pattern}")
    return raw


def _bool(raw: Any, where: str) -> bool:
    if not isinstance(raw, bool):
        raise _fail(where, "must be true or false")
    return raw


def _str_list(raw: Any, where: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw:
        raise _fail(where, "must be a non-empty list")
    return tuple(_str(v, f"{where}[{i}]") for i, v in enumerate(raw))


def _source(raw: Any, where: str) -> Source:
    m = _mapping(raw, where, {"kind"}, {"reference", "edition", "clause", "uri"})
    if m["kind"] not in SOURCE_KINDS:
        raise _fail(f"{where}.kind", f"must be one of {SOURCE_KINDS}")
    extras = {k: _str(m[k], f"{where}.{k}") for k in ("reference", "edition", "clause", "uri") if k in m}
    return Source(kind=m["kind"], **extras)


def _labels(raw: Any, where: str) -> Mapping[str, tuple[str, ...]]:
    if not isinstance(raw, dict) or "en" not in raw:
        raise _fail(where, "must be a mapping with an 'en' list")
    if bad := set(raw) - set(LANGS):
        raise _fail(where, f"unsupported language {sorted(map(str, bad))[0]!r}; allowed {LANGS}")
    try:
        return MappingProxyType(
            {lang: _str_list(raw[lang], f"{where}.{lang}") for lang in LANGS if lang in raw}
        )
    except PackError as e:
        raise _fail(where, str(e)) from e


def _path(raw: Any, where: str) -> FieldPath:
    kind = raw.get("kind") if isinstance(raw, dict) else None
    if not isinstance(kind, str) or kind not in PATH_KEYS:
        raise _fail(where, f"kind must be one of {sorted(PATH_KEYS)}")
    required, optional = PATH_KEYS[kind]
    try:
        m = _mapping(raw, where, required | {"kind"}, optional)
        values = {k: _str(m[k], f"{where}.{k}") for k in required | optional if k in m}
    except PackError as e:
        raise _fail(where, str(e)) from e
    if kind == "attribute" and values["name"] not in ATTRIBUTES:
        raise _fail(where, f"attribute must be one of {ATTRIBUTES}")
    return FieldPath(kind=kind, **values)


def _unique(items: list[Any], label: str) -> None:
    seen: set[str] = set()
    for i, item in enumerate(items):
        if item.id in seen:
            raise _fail(f"{label}[{i}].id", f"duplicate id {item.id!r}")
        seen.add(item.id)


def _term(raw: Any, where: str, default: Source) -> Term:
    m = _mapping(raw, where, {"id", "labels", "ifc_classes", "verified"}, {"source"})
    classes = _str_list(m["ifc_classes"], f"{where}.ifc_classes")
    if bad := [c for c in classes if not c.startswith("Ifc")]:
        raise _fail(f"{where}.ifc_classes", f"{bad[0]!r} is not an IFC class name")
    return Term(
        id=_str(m["id"], f"{where}.id", _ID),
        labels=_labels(m["labels"], f"{where}.labels"),
        ifc_classes=classes,
        verified=_bool(m["verified"], f"{where}.verified"),
        source=_source(m["source"], f"{where}.source") if "source" in m else default,
    )


def _field(raw: Any, where: str, default: Source, term_ids: set[str], rule_ids: set[str]) -> Field:
    required = {"id", "labels", "path", "applies_to", "value_type", "verified"}
    m = _mapping(raw, where, required, {"source", "checks"})
    applies = _str_list(m["applies_to"], f"{where}.applies_to")
    if unknown := [t for t in applies if t not in term_ids]:
        raise _fail(f"{where}.applies_to", f"unknown term {unknown[0]!r}")
    if m["value_type"] not in VALUE_TYPES:
        raise _fail(f"{where}.value_type", f"must be one of {VALUE_TYPES}")
    checks = _str_list(m["checks"], f"{where}.checks") if "checks" in m else ()
    if unknown := [c for c in checks if c not in rule_ids]:
        raise _fail(f"{where}.checks", f"unknown built-in rule {unknown[0]!r}")
    return Field(
        id=_str(m["id"], f"{where}.id", _ID),
        labels=_labels(m["labels"], f"{where}.labels"),
        path=_path(m["path"], f"{where}.path"),
        applies_to=applies,
        value_type=m["value_type"],
        verified=_bool(m["verified"], f"{where}.verified"),
        source=_source(m["source"], f"{where}.source") if "source" in m else default,
        checks=checks,
    )


def _items(raw: Any, where: str) -> list[Any]:
    if not isinstance(raw, list) or not raw:
        raise _fail(where, "must be a non-empty list")
    return raw


def parse_pack(raw: Any) -> Pack:
    """Validate an already-parsed YAML document. Pure: no file access."""
    m = _mapping(raw, "", {"schema", "id", "version", "title", "source", "terms", "fields"})
    if m["schema"] != SCHEMA:
        raise _fail("schema", f"must be {SCHEMA!r}")
    source = _source(m["source"], "source")
    terms = [_term(t, f"terms[{i}]", source) for i, t in enumerate(_items(m["terms"], "terms"))]
    _unique(terms, "terms")
    term_ids, rule_ids = {t.id for t in terms}, {r.meta.id for r in builtin_rules()}
    fields = [
        _field(f, f"fields[{i}]", source, term_ids, rule_ids)
        for i, f in enumerate(_items(m["fields"], "fields"))
    ]
    _unique(fields, "fields")
    content = {
        "schema": SCHEMA,
        "id": _str(m["id"], "id", _PACK_ID),
        "version": _str(m["version"], "version", _SEMVER),
        "title": _str(m["title"], "title"),
        "source": source,
        "terms": tuple(terms),
        "fields": tuple(fields),
    }
    canonical = json.dumps(_plain(content), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    del content["schema"]
    return Pack(**content, digest=hashlib.sha256(canonical.encode()).hexdigest())


def _plain(obj: Any) -> Any:
    """Validated objects as JSON data, so the digest ignores YAML spelling (key order, inherited sources)."""
    if is_dataclass(obj):
        return {f.name: _plain(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, Mapping):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, tuple):
        return [_plain(v) for v in obj]
    return obj


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects repeated mapping keys; PyYAML silently keeps the last one."""


def _no_duplicates(loader: _StrictLoader, node: yaml.MappingNode) -> dict:
    keys = [loader.construct_object(k) for k, _ in node.value]
    dups = [k for i, k in enumerate(keys) if k in keys[:i]]
    if dups:  # list, not walrus on the key: a duplicate key may itself be falsy (false, null, 0)
        dup = dups[0]
        raise yaml.constructor.ConstructorError(None, None, f"duplicate key {dup!r}", node.start_mark)
    return loader.construct_mapping(node)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def _parse_yaml(text: str, where: str) -> Pack:
    try:
        raw = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as e:
        raise PackError(f"{where}: not valid YAML: {e}") from e
    return parse_pack(raw)


def load_pack(path: Path) -> Pack:
    return _parse_yaml(Path(path).read_text(encoding="utf-8"), str(path))


@cache
def builtin_packs() -> tuple[Pack, ...]:
    root = files("axiom.vocab") / "packs"
    return tuple(
        _parse_yaml(p.read_text(encoding="utf-8"), p.name)
        for p in sorted((p for p in root.iterdir() if p.name.endswith(".yaml")), key=lambda p: p.name)
    )


def get_pack(ref: str) -> Pack:
    for pack in builtin_packs():
        if pack.ref == ref:
            return pack
    raise KeyError(f"vocabulary pack {ref!r} not found")
