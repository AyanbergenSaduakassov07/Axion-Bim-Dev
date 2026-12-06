"""Requirement-set identity (credibility plan G-06): which rules, IDS and packs a score was computed against.

Two scores are comparable only when their requirement sets are equal; the id is derived from the audit's
reproducibility record, so audits stored before this module have one too.
"""

from __future__ import annotations

import hashlib
import json

ID_LENGTH = 12  # hex chars: short enough to read next to a score, long enough not to collide in one project


def requirement_set(repro: dict | None) -> dict | None:
    """{id, config, ruleset, ids_hash, packs: ["id@version"]} from an audit reproducibility record."""
    if not repro:
        return None
    packs = sorted(repro.get("packs") or [], key=lambda p: p.get("id", ""))
    identity = {
        "config": repro.get("scoring_config"),
        "ruleset": repro.get("ruleset_version"),
        "ids_hash": repro.get("ids_hash"),
        "packs": [[p.get("id"), p.get("version"), p.get("sha256")] for p in packs],
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:ID_LENGTH]
    return {
        "id": digest,
        "config": identity["config"],
        "ruleset": identity["ruleset"],
        "ids_hash": identity["ids_hash"],
        "packs": [f"{p.get('id')}@{p.get('version')}" for p in packs],
    }
