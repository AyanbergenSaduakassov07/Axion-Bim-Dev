"""Display view of rule provenance for findings: kind, reference, edition, clause and one label.

An unknown or unrecorded source stays None; nothing is inferred (P23 S0-b)."""

from __future__ import annotations

import re
from typing import Any

AXIOM_GUIDANCE = "Axiom guidance"
DRAFT = "draft, not verified by a specialist"
_KIND_HEAD = {"ifc_spec": "IFC specification", "project_rule": AXIOM_GUIDANCE, "heuristic": AXIOM_GUIDANCE}


_PACK_REF = re.compile(r"(\S+)@(\S+) \[\w+\] (.*)", re.DOTALL)  # "<pack>@<version> [<status>] <spec>"


def _pack_label(ref: str | None, clause: str | None, packs: list[dict[str, Any]]) -> str | None:
    """Label of a rule from a pack the audit recorded: title, version, specification, clause."""
    m = _PACK_REF.fullmatch(ref or "")
    pack = m and next((p for p in packs if (p["id"], p["version"]) == m.group(1, 2)), None)
    if not pack:
        return None
    parts = [f"{pack.get('title') or pack['id']} {pack['version']}", f"specification {m.group(3)}"]
    return " · ".join(parts + ([f"clause {clause}"] if clause else []))


def source_view(
    source: dict[str, Any] | None, ids_name: str | None = None, packs: list[dict[str, Any]] = ()
) -> dict[str, Any] | None:
    """`packs`: the packs recorded in the audit, each with id, version and display title."""
    if not source or source.get("kind") in (None, "unknown"):
        return None
    kind, ref = source["kind"], source.get("reference")
    if kind == "ids" and (label := _pack_label(ref, source.get("clause"), packs)):
        return {
            "kind": kind,
            "reference": ref,
            "edition": source.get("edition"),
            "clause": source.get("clause"),
            "label": label,
        }
    if kind == "ids":
        parts = [f"IDS {ids_name}" if ids_name else "IDS file", f"specification {ref}" if ref else None]
    else:
        parts = [_KIND_HEAD.get(kind, kind), ref]
    parts += [
        source.get("edition") and f"edition {source['edition']}",
        source.get("clause") and f"clause {source['clause']}",
        source.get("review") == "draft" and DRAFT,
    ]
    return {
        "kind": kind,
        "reference": ref,
        "edition": source.get("edition"),
        "clause": source.get("clause"),
        "review": source.get("review"),
        "label": " · ".join(p for p in parts if p),
    }


def by_rule(
    rules: list[dict[str, Any]], ids_name: str | None = None, packs: list[dict[str, Any]] = ()
) -> dict[str, dict[str, Any]]:
    """rule id -> source view, for the rules frozen in an audit summary (unknown sources omitted)."""
    views = ((r["id"], source_view(r.get("source"), ids_name, packs)) for r in rules)
    return {rid: v for rid, v in views if v is not None}
