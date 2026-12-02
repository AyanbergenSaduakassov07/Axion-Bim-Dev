"""P16 vocabulary packs: validation, lookup and reproducible digests (docs/archive/p16/contract.md §1)."""

from __future__ import annotations

import ast
import csv
from pathlib import Path

import pytest
import yaml

from axiom.vocab import Field, PackError, Term, builtin_packs, get_pack, load_pack

VALID = {
    "schema": "axiom-vocab/1",
    "id": "test-pack",
    "version": "1.0.0",
    "title": "Test pack",
    "source": {"kind": "synthetic", "reference": "unit test"},
    "terms": [
        {
            "id": "column",
            "labels": {"en": ["column", "pillar"], "ru": ["колонна"], "kk": ["бағана"]},
            "ifc_classes": ["IfcColumn"],
            "verified": True,
        }
    ],
    "fields": [
        {
            "id": "fire_rating",
            "labels": {"en": ["fire rating"]},
            "path": {"kind": "property", "pset": "Pset_ColumnCommon", "name": "FireRating"},
            "applies_to": ["column"],
            "value_type": "string",
            "verified": False,
        },
        {
            "id": "net_volume",
            "labels": {"en": ["net volume"]},
            "path": {"kind": "quantity", "qto": "Qto_ColumnBaseQuantities", "name": "NetVolume"},
            "applies_to": ["column"],
            "value_type": "number",
            "verified": True,
            "checks": ["QTO-001"],
        },
    ],
}


def _write(tmp_path: Path, data: dict, name: str = "pack.yaml") -> Path:
    p = tmp_path / name
    p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


def _with(path: str, value: object) -> dict:
    """Deep copy of VALID with one dotted path (list indexes as ints) replaced; value None deletes it."""
    data = yaml.safe_load(yaml.safe_dump(VALID, allow_unicode=True))
    *parents, last = [int(k) if k.isdigit() else k for k in path.split(".")]
    node = data
    for k in parents:
        node = node[k]
    if value is None:
        del node[last]
    else:
        node[last] = value
    return data


def test_loads_valid_pack_with_lookups(tmp_path: Path) -> None:
    pack = load_pack(_write(tmp_path, VALID))

    assert pack.ref == "test-pack@1.0.0"
    assert pack.source.kind == "synthetic"
    assert pack.term("column").ifc_classes == ("IfcColumn",)
    assert pack.field("net_volume").checks == ("QTO-001",)
    assert pack.field("fire_rating").source == pack.source  # inherits pack source
    assert pack.field("net_volume").path.qto == "Qto_ColumnBaseQuantities"
    assert pack.field("net_volume").path.pset is None
    assert [f.id for f in pack.fields_for("column")] == ["fire_rating", "net_volume"]


def test_resolve_matches_labels_per_language_case_insensitive(tmp_path: Path) -> None:
    pack = load_pack(_write(tmp_path, VALID))

    assert isinstance(pack.resolve("Pillar", "en"), Term)
    assert pack.resolve("КОЛОННА", "ru").id == "column"
    assert pack.resolve("бағана", "kk").id == "column"
    assert isinstance(pack.resolve("fire rating", "en"), Field)
    assert pack.resolve("колонна", "en") is None  # label belongs to ru only
    assert pack.resolve("beam", "en") is None


def test_unknown_ids_raise_key_error(tmp_path: Path) -> None:
    pack = load_pack(_write(tmp_path, VALID))
    with pytest.raises(KeyError):
        pack.term("beam")
    with pytest.raises(KeyError):
        pack.field("height")


def test_digest_ignores_key_order_and_formatting(tmp_path: Path) -> None:
    a = load_pack(_write(tmp_path, VALID, "a.yaml"))
    reordered = {k: VALID[k] for k in reversed(list(VALID))}
    b_path = tmp_path / "b.yaml"
    b_path.write_text(
        yaml.safe_dump(reordered, allow_unicode=True, default_flow_style=True), encoding="utf-8"
    )

    assert a.digest == load_pack(b_path).digest
    assert len(a.digest) == 64


def test_digest_changes_with_content(tmp_path: Path) -> None:
    a = load_pack(_write(tmp_path, VALID, "a.yaml"))
    b = load_pack(_write(tmp_path, _with("fields.0.verified", True), "b.yaml"))
    assert a.digest != b.digest


@pytest.mark.parametrize(
    ("path", "value", "where"),
    [
        ("schema", "axiom-vocab/2", "schema"),
        ("id", "Bad Id", "id"),
        ("version", "1.0", "version"),
        ("source.kind", "official", "source.kind"),
        ("extra_key", 1, "extra_key"),
        ("terms.0.id", "Column!", "terms[0].id"),
        ("terms.0.labels", {"ru": ["колонна"]}, "terms[0].labels"),
        ("terms.0.labels.de", ["Stütze"], "terms[0].labels"),
        ("terms.0.labels.en", [], "terms[0].labels"),
        ("terms.0.ifc_classes", ["Column"], "terms[0].ifc_classes"),
        ("terms.0.ifc_classes", [], "terms[0].ifc_classes"),
        ("terms.0.verified", None, "terms[0]: missing"),
        ("terms.0.verified", "yes", "terms[0].verified"),
        ("fields.0.path.kind", "geometry", "fields[0].path"),
        ("fields.0.path.qto", "Qto_X", "fields[0].path"),
        ("fields.0.path.pset", None, "fields[0].path"),
        ("fields.0.applies_to", ["beam"], "fields[0].applies_to"),
        ("fields.0.applies_to", [], "fields[0].applies_to"),
        ("fields.0.value_type", "date", "fields[0].value_type"),
        ("fields.1.checks", ["NOPE-999"], "fields[1].checks"),
        ("fields.1.id", "fire_rating", "fields[1].id"),
    ],
)
def test_invalid_pack_rejected_with_location(tmp_path: Path, path: str, value: object, where: str) -> None:
    with pytest.raises(PackError, match=__import__("re").escape(where)):
        load_pack(_write(tmp_path, _with(path, value)))


def test_attribute_path_restricted_to_known_attributes(tmp_path: Path) -> None:
    field = {"kind": "attribute", "name": "step_id"}
    with pytest.raises(PackError, match=r"fields\[0\]\.path"):
        load_pack(_write(tmp_path, _with("fields.0.path", field)))


def test_duplicate_term_id_rejected(tmp_path: Path) -> None:
    data = _with("terms", [VALID["terms"][0], VALID["terms"][0]])
    with pytest.raises(PackError, match=r"terms\[1\]\.id"):
        load_pack(_write(tmp_path, data))


def test_non_mapping_and_unparseable_files_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(PackError):
        load_pack(bad)
    bad.write_text("key: [unclosed\n", encoding="utf-8")
    with pytest.raises(PackError):
        load_pack(bad)


def test_builtin_packs_are_synthetic_or_cite_a_standard() -> None:
    packs = builtin_packs()
    assert packs, "at least one built-in pack ships"
    for pack in packs:
        assert pack.source.kind in {"synthetic", "standard"}
        if pack.source.kind == "standard":  # P23: a standard pack names its document and where to read it
            assert pack.source.reference and pack.source.uri
        assert get_pack(pack.ref) == pack
    pack = get_pack("synthetic-structural@1.0.0")
    assert any(not f.verified for f in pack.fields), "an unverified mapping exercises refusal"
    for term in pack.terms:
        assert {"en", "ru", "kk"} <= set(term.labels)


def test_bsi_pack_paths_exist_in_the_pinned_bsi_definitions() -> None:
    """Every verified pset/qto path of the bSI pack names a set and property buildingSMART defines."""
    root = Path(__file__).parents[1] / "src/axiom/rules/data/bsi/IFC4"

    def defined(name: str) -> dict[str, set[str]]:
        with (root / name).open(encoding="utf-8") as f:
            rows = csv.DictReader(f)
            return {
                r["Name"]: {p["property_name"] for p in ast.literal_eval(r["property_definitions"])}
                for r in rows
            }

    psets, qtos = defined("pset_definitions.csv"), defined("qto_definitions.csv")
    pack = get_pack("bsi-ifc-common@1.0.0")
    checked = 0
    for f in pack.fields:
        if f.path.kind == "property":
            assert f.path.name in psets[f.path.pset], f.id
        elif f.path.kind == "quantity":
            assert f.path.name in qtos[f.path.qto], f.id
        else:
            continue
        assert f.verified
        checked += 1
    assert checked == 26


def test_get_pack_unknown_ref() -> None:
    with pytest.raises(KeyError):
        get_pack("nope@1.0.0")


def _read(el, path) -> object:
    """Test-only reader; the real one is the P16 query executor (contract §2)."""
    if path.kind == "attribute":
        return getattr(el, path.name)
    if path.kind == "property":
        return next((p.value for p in el.properties if (p.pset, p.name) == (path.pset, path.name)), None)
    if path.kind == "quantity":
        return next((q.si_value for q in el.quantities if (q.qto, q.name) == (path.qto, path.name)), None)
    if path.kind == "material":
        return [m.name for m in el.materials] or None
    return [c.identification for c in el.classifications if path.system in (None, c.system)] or None


def test_verified_builtin_fields_read_values_from_fixture(ifc_path) -> None:
    from axiom.extract import extract  # noqa: PLC0415

    elements = extract(ifc_path("clean")).elements
    pack = get_pack("synthetic-structural@1.0.0")
    for field in (f for f in pack.fields if f.verified):
        # pset/qto names are class-specific, so each term needs its own evidence; attribute, material and
        # classification paths read the same element data for every class, so one term with data suffices.
        per_term = field.path.kind in ("property", "quantity")
        groups = [(t,) for t in field.applies_to] if per_term else [field.applies_to]
        for term_ids in groups:
            classes = {c for t in term_ids for c in pack.term(t).ifc_classes}
            values = [_read(el, field.path) for el in elements if el.ifc_class in classes]
            assert values, f"no {term_ids} elements in fixture"
            assert any(v is not None for v in values), f"{field.id} reads nothing on {term_ids}"
            if (
                per_term
            ):  # a class-specific pset/qto must be on every element of that class, with the declared type
                assert all(isinstance(v, _PY_TYPES[field.value_type]) for v in values), (field.id, values)


_PY_TYPES = {"string": str, "number": (int, float), "boolean": bool}


# --- Codex review findings (P16-A report, 2026-11-19) ---


def test_duplicate_yaml_key_rejected(tmp_path: Path) -> None:
    text = _write(tmp_path, VALID).read_text(encoding="utf-8")
    bad = tmp_path / "dup.yaml"
    bad.write_text(
        text.replace("  verified: false\n", "  verified: false\n  verified: true\n", 1), encoding="utf-8"
    )
    with pytest.raises(PackError, match="duplicate key"):
        load_pack(bad)


def test_non_string_path_kind_is_located_pack_error(tmp_path: Path) -> None:
    with pytest.raises(PackError, match=r"fields\[0\]\.path"):
        load_pack(_write(tmp_path, _with("fields.0.path.kind", ["property"])))


def test_labels_are_immutable(tmp_path: Path) -> None:
    pack = load_pack(_write(tmp_path, VALID))
    with pytest.raises(TypeError):
        pack.term("column").labels["en"] = ("beam",)  # type: ignore[index]


def test_digest_covers_validated_content_not_spelling(tmp_path: Path) -> None:
    a = load_pack(_write(tmp_path, VALID, "a.yaml"))
    explicit = _with("terms.0.source", VALID["source"])  # same as the inherited pack source
    assert load_pack(_write(tmp_path, explicit, "b.yaml")).digest == a.digest


@pytest.mark.parametrize("version", ["1.2.3", "0.1.0", "1.2.3-rc.1", "1.0.0+build.5"])
def test_semver_accepted(tmp_path: Path, version: str) -> None:
    assert load_pack(_write(tmp_path, _with("version", version))).version == version


@pytest.mark.parametrize("version", ["01.2.3", "1.2", "1.2.3-", "v1.2.3"])
def test_semver_rejected(tmp_path: Path, version: str) -> None:
    with pytest.raises(PackError, match="version"):
        load_pack(_write(tmp_path, _with("version", version)))


@pytest.mark.parametrize(
    "text",
    [
        "1: x\nfoo: y\n",  # two unknown root keys of mixed type (sorting them used to raise TypeError)
        "schema: axiom-vocab/1\nid: a\nversion: 1.0.0\ntitle: t\nsource: {kind: synthetic}\n"
        "terms: [{id: c, labels: {en: [c], null: [x], de: [y]}, ifc_classes: [IfcColumn], verified: true}]\n"
        "fields: []\n",
    ],
)
def test_mixed_type_keys_raise_pack_error(tmp_path: Path, text: str) -> None:
    p = tmp_path / "mixed.yaml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(PackError):
        load_pack(p)


@pytest.mark.parametrize("key", ["false", "null"])
def test_duplicate_falsy_yaml_key_reported_as_duplicate(tmp_path: Path, key: str) -> None:
    p = tmp_path / "dup.yaml"
    p.write_text(f"{key}: 1\n{key}: 2\n", encoding="utf-8")
    with pytest.raises(PackError, match="duplicate key"):
        load_pack(p)


def test_semver_rejects_non_ascii_digits(tmp_path: Path) -> None:
    with pytest.raises(PackError, match="version"):
        load_pack(_write(tmp_path, _with("version", "1٢.0.0")))
