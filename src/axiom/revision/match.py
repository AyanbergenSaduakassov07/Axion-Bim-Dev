"""Suggest candidate identities using only snapshot evidence."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product

from axiom.extract.snapshot import Element, Snapshot
from axiom.revision.diff import DiffResult

GRID_M = 0.05
ORIGIN_M = 0.01
ORIGIN_NEAR_M = 0.05
TAG_WEIGHT = 0.45
ORIGIN_WEIGHT = 0.35
ORIGIN_NEAR_WEIGHT = 0.20
NAME_WEIGHT = 0.10
OBJECT_TYPE_WEIGHT = 0.05
CONTAINER_WEIGHT = 0.05
MATERIAL_WEIGHT = 0.05
PROPERTIES_WEIGHT = 0.10
MIN_CONFIDENCE = 0.50
AMBIGUITY_MARGIN = 0.05
_NEIGHBOURS = tuple(product((-1, 0, 1), repeat=3))


@dataclass(frozen=True)
class Candidate:
    base_global_id: str
    head_global_id: str
    ifc_class: str
    confidence: float
    reasons: tuple[str, ...]


def suggest(old: Snapshot, new: Snapshot, d: DiffResult) -> tuple[Candidate, ...]:
    return suggest_with_ambiguity(old, new, d)[0]


def suggest_with_ambiguity(
    old: Snapshot, new: Snapshot, d: DiffResult, exclude: frozenset[tuple[str, str]] = frozenset()
) -> tuple[tuple[Candidate, ...], int]:
    """Return one-to-one suggestions and the number of elements left unmatched as ambiguous."""
    removed = {c.global_id for c in d.changes if c.kind == "removed"} - d.uncertain_global_ids
    added = {c.global_id for c in d.changes if c.kind == "added"} - d.uncertain_global_ids
    index: dict[tuple, list[Element]] = defaultdict(list)
    for head in new.elements:
        if head.global_id in added:
            for key in _keys(head, neighbours=False):
                index[key].append(head)

    candidates = []
    for base in old.elements:
        if base.global_id not in removed:
            continue
        heads = {head.global_id: head for key in _keys(base, neighbours=True) for head in index.get(key, ())}
        for head in heads.values():
            if (base.global_id, head.global_id) in exclude:
                continue
            confidence, reasons = _score(base, head)
            if confidence >= MIN_CONFIDENCE:
                candidates.append(
                    Candidate(base.global_id, head.global_id, base.ifc_class, confidence, reasons)
                )

    candidates.sort(key=lambda c: (-c.confidence, c.base_global_id, c.head_global_id))
    ambiguous_base, ambiguous_head = _ambiguous(candidates)
    # an ambiguous element takes no partner at all, not even a weaker third one
    used_base, used_head = set(ambiguous_base), set(ambiguous_head)
    selected = []
    for c in candidates:
        if c.base_global_id in used_base or c.head_global_id in used_head:
            continue
        selected.append(c)
        used_base.add(c.base_global_id)
        used_head.add(c.head_global_id)
    return tuple(selected), len(ambiguous_base) + len(ambiguous_head)


def _keys(e: Element, *, neighbours: bool) -> Iterator[tuple]:
    if e.tag:
        yield (e.ifc_class, "tag", e.tag)
    if e.name:
        yield (e.ifc_class, "name", e.name, e.object_type, e.storey_global_id)
    if e.origin_m is not None and all(math.isfinite(v / GRID_M) for v in e.origin_m):
        x, y, z = (math.floor(v / GRID_M) for v in e.origin_m)
        for dx, dy, dz in _NEIGHBOURS if neighbours else ((0, 0, 0),):
            yield (e.ifc_class, "origin", x + dx, y + dy, z + dz)


def _score(a: Element, b: Element) -> tuple[float, tuple[str, ...]]:
    weights = {}
    if a.tag and a.tag == b.tag:
        weights["tag"] = TAG_WEIGHT
    if a.origin_m is not None and b.origin_m is not None:
        distance = math.dist(a.origin_m, b.origin_m)
        if distance <= ORIGIN_M:
            weights["origin"] = ORIGIN_WEIGHT
        elif distance <= ORIGIN_NEAR_M:
            weights["origin_near"] = ORIGIN_NEAR_WEIGHT
    if a.name == b.name:
        weights["name"] = NAME_WEIGHT
    if a.object_type == b.object_type:
        weights["object_type"] = OBJECT_TYPE_WEIGHT
    if (a.storey_global_id or a.container_global_id) == (b.storey_global_id or b.container_global_id):
        weights["container"] = CONTAINER_WEIGHT
    if {m.name for m in a.materials} == {m.name for m in b.materials}:
        weights["material"] = MATERIAL_WEIGHT
    pa = {(p.pset, p.name, p.value) for p in a.properties}
    pb = {(p.pset, p.name, p.value) for p in b.properties}
    if common := pa & pb:
        overlap = len(common) / len(pa | pb)
        weights[f"properties:{overlap:.0%}".removesuffix("%")] = overlap * PROPERTIES_WEIGHT
    return min(1.0, math.fsum(weights.values())), tuple(weights)


def _ambiguous(candidates: list[Candidate]) -> tuple[set[str], set[str]]:
    """Base and head ids whose best two candidates (sorted by confidence) are within the margin."""
    sides: list[set[str]] = []
    for key in ("base_global_id", "head_global_id"):
        best: dict[str, float] = {}
        seen_second: set[str] = set()
        ambiguous: set[str] = set()
        for c in candidates:
            gid = getattr(c, key)
            if gid not in best:
                best[gid] = c.confidence
            elif gid not in seen_second:
                seen_second.add(gid)
                if round(best[gid] - c.confidence, 12) < AMBIGUITY_MARGIN:
                    ambiguous.add(gid)
        sides.append(ambiguous)
    return sides[0], sides[1]
