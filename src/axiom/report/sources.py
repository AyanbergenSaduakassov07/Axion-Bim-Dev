"""Display view of rule provenance for findings: kind, reference, edition, clause and one label.

An unknown or unrecorded source stays None; nothing is inferred (P23 S0-b)."""

from __future__ import annotations

import re
from collections import Counter
from functools import cache
from typing import Any

import yaml

from axiom.standards import standards_root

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


VERDICTS = ("pass", "fail", "warning")
RAN = (*VERDICTS, "insufficient_data")  # the rule was run, with or without a verdict
DRAFT_KZ = "draft, not verified by a KZ specialist"


@cache
def _register() -> dict[str, Any]:
    return yaml.safe_load((standards_root() / "kz" / "norm-register.yaml").read_text(encoding="utf-8"))


KZ_DESIGNATION = re.compile(r"(^|\s)РК(\s|$)")  # same test as advisoryKz in apps/web


def advisory_kz(coverage: list[dict]) -> int:
    """Open findings of KZ norms (СН РК / СП РК): reported, but the norm register is unverified."""
    return sum(n["failed"] for n in coverage if KZ_DESIGNATION.search(n["designation"]))


def norm_coverage(
    counts: dict[str, dict[str, int]], rules: list[dict[str, Any]], register: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Per register document: checks run in this audit and clauses by what is not checked.

    Clause buckets are exclusive: implemented (its rule gave a verdict in this audit), not_run (a rule
    is registered but produced no verdict), reference (no limit, never evaluated), needs_input (model
    lacks the data), else not covered. `failed` includes warnings. No KZ rule ran at all: [].
    """
    register = register or _register()

    def results(rule_id: str, statuses: tuple[str, ...]) -> int:
        c = counts.get(rule_id) or {}
        return sum(c.get(k, 0) for k in statuses)

    ran: dict[str, Counter[str]] = {}
    for rule in rules:
        reference = (rule.get("source") or {}).get("reference")
        ran.setdefault(reference, Counter()).update(counts.get(rule["id"], {}))
    registered = {
        row["implemented"] for d in register["documents"] for row in d["clauses"] if row.get("implemented")
    }
    if not any(results(rid, RAN) for rid in registered) and not any(
        ran.get(d["designation"]) and sum(ran[d["designation"]][k] for k in RAN)
        for d in register["documents"]
    ):
        return []
    out = []
    for doc in register["documents"]:
        c = ran.get(doc["designation"], Counter())
        bucket = Counter(
            ("implemented" if results(row["implemented"], VERDICTS) else "not_run")
            if row.get("implemented")
            else "references"
            if row.get("coverage") == "reference"
            else "needs_input"
            if row.get("checkable") == "needs_input"
            else "not_covered"
            for row in doc["clauses"]
        )
        out.append(
            {
                "designation": doc["designation"],
                "title": doc.get("title"),
                "status": doc.get("status"),
                "coverage": doc.get("coverage"),
                "passed": c["pass"],
                "failed": c["fail"] + c["warning"],
                "insufficient": c["insufficient_data"],
                "clauses": len(doc["clauses"]),
                "implemented": bucket["implemented"],
                "not_run": bucket["not_run"],
                "references": bucket["references"],
                "needs_input": bucket["needs_input"],
                "not_covered": bucket["not_covered"],
                "draft": register.get("review_status") == "draft" or doc.get("status") == "unverified",
            }
        )
    return out
