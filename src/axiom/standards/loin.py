"""Level of information need per ISO 7817-1:2024 (G-14): a pack's LOIN view.

loin.yaml holds purpose, actors, geometry and documentation; milestones come from the pack's stages, and
objects with their alphanumeric information come from the pack's IDS specifications.
"""

from __future__ import annotations

import yaml

from axiom.ids.adapter import DESCRIPTOR, load_ids
from axiom.standards.resolver import Pack

GEOMETRY = ("detail", "dimensionality", "location", "appearance", "parametric_behaviour")
SECTIONS = ("purpose", "actors", "geometry", "documentation")
STATUSES = ("verified", "customer_choice", "pending_source")


def _value(value: object) -> str:
    # an ifctester Restriction carries its options as a dict; an enumeration reads best as alternatives
    options = getattr(value, "options", None)
    if isinstance(options, dict) and "enumeration" in options:
        return "|".join(map(str, options["enumeration"]))
    return str(value)


def _describe(facet: object) -> str:
    kind = type(facet).__name__.casefold()
    parts = [_value(v) for a in DESCRIPTOR.get(kind, ()) if (v := getattr(facet, a, None)) is not None]
    return f"{kind}:{'.'.join(parts) or 'any'}"


def _objects(pack: Pack) -> list[dict]:
    return [
        {
            "specification": spec.identifier,
            "name": spec.name,
            "object": [_describe(f) for f in spec.applicability],
            "alphanumeric": [_describe(r) for r in spec.requirements],
        }
        for path in pack.ids_files
        for spec in load_ids(path).specifications
    ]


def _validate(pack: Pack, data: dict, sources: dict) -> None:
    for section in SECTIONS:
        block = data.get(section)
        if not isinstance(block, dict):
            raise ValueError(f"{pack.id} loin: {section} missing")
        if block.get("status") not in STATUSES:
            raise ValueError(f"{pack.id} loin: {section}.status must be one of {', '.join(STATUSES)}")
        keys = block.get("source") or []
        for key in [keys] if isinstance(keys, str) else keys:
            if key not in sources:
                raise ValueError(f"{pack.id} loin: {section}.source {key!r} not in sources.yaml")
    missing = [g for g in GEOMETRY if g not in data["geometry"]]
    if missing:
        raise ValueError(f"{pack.id} loin: geometry lacks {', '.join(missing)}")


def pack_loin(pack: Pack) -> dict | None:
    """The pack's LOIN, or None when the pack declares none. Raises ValueError on a malformed loin.yaml."""
    if pack.loin is None:
        return None
    data = yaml.safe_load(pack.loin.read_text(encoding="utf-8")) or {}
    sources = yaml.safe_load((pack.dir / "sources.yaml").read_text(encoding="utf-8")).get("sources", {})
    _validate(pack, data, sources)
    return {
        "pack": pack.ref,
        "standard": "ISO 7817-1:2024",
        "milestones": list(pack.stages),
        **{section: data[section] for section in SECTIONS},
        "objects": _objects(pack),
    }
