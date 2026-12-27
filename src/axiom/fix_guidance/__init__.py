"""How to fix a finding in Revit and Archicad: a pure lookup over guidance.yaml.

Menu paths in the data come from docs/revit.md, docs/archicad.md and Autodesk/Graphisoft documentation;
anything else is worded as an IFC property to set and marked "menu path unverified".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import cache
from importlib.resources import files

import yaml

LANGS = ("en", "ru", "kk")
TOOLS = ("revit", "archicad")
_PROPERTY = re.compile(r"\b(?:Pset|Qto|Axiom)_\w+\.\w+")


@dataclass(frozen=True)
class Guidance:
    rule_id: str
    summary: str
    revit: tuple[str, ...]
    archicad: tuple[str, ...]
    notes: tuple[str, ...]  # what is not verified


@cache
def _data() -> dict:
    return yaml.safe_load(files(__package__).joinpath("guidance.yaml").read_text(encoding="utf-8"))


def _kind(prop: str) -> str:
    return "qto" if prop.startswith("Qto_") else "axiom" if prop.startswith("Axiom_") else "pset"


def lookup(
    rule_id: str, *, lang: str = "en", prop: str | None = None, ifc_class: str | None = None
) -> Guidance | None:
    """Guidance for `rule_id`, or None for an unknown rule.

    `prop` may be any text naming IFC properties (a finding's `expected` or its joined
    `evidence["missing_inputs"]`); each `Pset_x.y` / `Qto_x.y` / `Axiom_x.y` in it adds a step.
    """
    data = _data()
    entry = next((e for e in data["rules"] if fnmatchcase(rule_id, e["match"])), None)
    if entry is None:
        return None
    lang = lang if lang in LANGS else "en"
    cls = ifc_class or data["element"][lang]
    steps = {}
    for tool in TOOLS:
        out = []
        for name in dict.fromkeys(_PROPERTY.findall(prop or "")):
            pset, key = name.split(".")
            template = data["properties"][_kind(name)][tool][lang]
            out.append(template.format(prop=name, pset=pset, name=key, cls=cls))
        out += [data["steps"][key][lang] for key in entry.get(tool, ())]
        if entry.get("reexport", True):
            out.append(data["steps"][f"reexport_{tool}"][lang])
        steps[tool] = tuple(out)
    notes = tuple(n[lang] for n in data["notes"])
    return Guidance(rule_id, entry["summary"][lang], steps["revit"], steps["archicad"], notes)
