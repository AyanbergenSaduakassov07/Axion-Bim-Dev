"""Display view of rule provenance for findings: kind, reference, edition, clause and one label.

An unknown or unrecorded source stays None; nothing is inferred (P23 S0-b)."""

from __future__ import annotations

from typing import Any

AXIOM_GUIDANCE = "Axiom guidance"
_KIND_HEAD = {"ifc_spec": "IFC specification", "project_rule": AXIOM_GUIDANCE, "heuristic": AXIOM_GUIDANCE}


def source_view(source: dict[str, Any] | None, ids_name: str | None = None) -> dict[str, Any] | None:
    if not source or source.get("kind") in (None, "unknown"):
        return None
    kind, ref = source["kind"], source.get("reference")
    if kind == "ids":
        parts = [f"IDS {ids_name}" if ids_name else "IDS file", f"specification {ref}" if ref else None]
    else:
        parts = [_KIND_HEAD.get(kind, kind), ref]
    parts += [
        source.get("edition") and f"edition {source['edition']}",
        source.get("clause") and f"clause {source['clause']}",
    ]
    return {
        "kind": kind,
        "reference": ref,
        "edition": source.get("edition"),
        "clause": source.get("clause"),
        "label": " · ".join(p for p in parts if p),
    }


def by_rule(rules: list[dict[str, Any]], ids_name: str | None = None) -> dict[str, dict[str, Any]]:
    """rule id -> source view, for the rules frozen in an audit summary (unknown sources omitted)."""
    views = ((r["id"], source_view(r.get("source"), ids_name)) for r in rules)
    return {rid: v for rid, v in views if v is not None}
