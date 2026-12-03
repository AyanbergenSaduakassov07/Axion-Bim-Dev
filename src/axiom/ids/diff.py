"""What changed between two versions of a requirements file (IDS): specifications added, removed, changed."""

from __future__ import annotations

from ifctester import ids

PARTS = ("applicability", "requirements", "@name", "@ifcVersion", "@description", "@instructions")
type SpecKey = tuple[str, int]


def _specs(doc: ids.Ids) -> dict[SpecKey, dict]:
    occurrences: dict[str, int] = {}
    specs: dict[SpecKey, dict] = {}
    for spec in doc.specifications:
        base = getattr(spec, "identifier", None) or spec.name
        occurrences[base] = occurrences.get(base, 0) + 1
        specs[base, occurrences[base]] = spec.asdict()
    return specs


def _ref(key: SpecKey, spec: dict, base_keys: set[str]) -> dict:
    base, occurrence = key
    label = base
    if occurrence > 1:
        label = f"{base}#{occurrence}"
        # Keep literal identifiers and names distinct from generated labels.
        while label in base_keys:
            label += "#"
    return {"key": label, "name": spec.get("@name") or base}


def diff_ids(old: ids.Ids, new: ids.Ids) -> dict:
    """Match specifications by identifier or name, pairing repeats in document order."""
    a, b = _specs(old), _specs(new)
    base_keys = {base for base, _ in a.keys() | b.keys()}
    changed = [
        {**_ref(k, b[k], base_keys), "parts": [p.lstrip("@") for p in PARTS if a[k].get(p) != b[k].get(p)]}
        for k in b
        if k in a and a[k] != b[k]
    ]
    return {
        "added": [_ref(k, b[k], base_keys) for k in b if k not in a],
        "removed": [_ref(k, a[k], base_keys) for k in a if k not in b],
        "changed": changed,
        "unchanged": sum(1 for k in b if k in a and a[k] == b[k]),
    }
