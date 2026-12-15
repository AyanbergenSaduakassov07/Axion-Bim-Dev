"""Egress topology over IfcSpace, built from space boundaries (positive evidence only).

Nodes are IfcSpace GlobalIds plus OUTSIDE and UNKNOWN. A door never becomes an edge to OUTSIDE without
an EXTERNAL space boundary; a one-sided door without evidence goes to UNKNOWN, so "no path" is only
reported (Reach.NO) when every door around the reachable spaces is known.

shortcut: stairs link spaces through boundaries or space decomposition only, never plan overlap;
add geometry matching if a pilot model stores stairs without either.
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from collections.abc import Collection
from dataclasses import dataclass
from enum import Enum

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_decomposition, get_parent, get_pset

log = logging.getLogger(__name__)

OUTSIDE = "OUTSIDE"
UNKNOWN = "UNKNOWN"
_SENTINELS = frozenset({OUTSIDE, UNKNOWN})
_PASSAGES = ("IfcDoor", "IfcOpeningElement", "IfcVirtualElement")
_STAIRS = frozenset({"IfcStair", "IfcStairFlight"})
_INF = 10**9


class Reach(Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Edge:
    a: str
    b: str
    element_id: str  # door/opening/stair GlobalId
    width: float | None  # Pset_DoorCommon.ClearWidth as declared, model units
    evidence: str


@dataclass(frozen=True)
class SpaceGraph:
    spaces: frozenset[str]
    edges: tuple[Edge, ...]

    def adjacency(self) -> dict[str, list[tuple[str, Edge]]]:
        adj: dict[str, list[tuple[str, Edge]]] = defaultdict(list)
        for e in self.edges:
            adj[e.a].append((e.b, e))
            adj[e.b].append((e.a, e))
        return adj


@dataclass(frozen=True)
class RouteResult:
    reach: Reach
    space_ids: tuple[str, ...] = ()
    door_ids: tuple[str, ...] = ()
    hops: int | None = None


@dataclass(frozen=True)
class ExitCount:
    count: int
    lower_bound: bool  # True when UNKNOWN edges mean more exits may exist


def _clear_width(door: entity_instance) -> float | None:
    if not door.is_a("IfcDoor"):
        return None
    value = get_pset(door, "Pset_DoorCommon", "ClearWidth")
    return float(value) if isinstance(value, int | float) else None


def _door_links(model: ifcopenshell.file) -> dict[int, tuple[entity_instance, set[str], bool]]:
    """One pass over the boundaries: element id -> (element, space ids, has EXTERNAL boundary)."""
    links: dict[int, tuple[entity_instance, set[str], bool]] = {}
    for rel in model.by_type("IfcRelSpaceBoundary"):
        element, space = rel.RelatedBuildingElement, rel.RelatingSpace
        if element is None or space is None or not space.is_a("IfcSpace"):
            continue
        if not any(element.is_a(t) for t in _PASSAGES):
            continue
        _, ids, external = links.get(element.id(), (element, set(), False))
        ids.add(space.GlobalId)
        links[element.id()] = (element, ids, external or rel.InternalOrExternalBoundary == "EXTERNAL")
    return links


def _door_edges(model: ifcopenshell.file) -> list[Edge]:
    edges: list[Edge] = []
    for element, ids, external in _door_links(model).values():
        width, gid = _clear_width(element), element.GlobalId
        ordered = sorted(ids)
        if len(ordered) == 1:
            target, evidence = (OUTSIDE, "external boundary") if external else (UNKNOWN, "no evidence")
            edges.append(Edge(ordered[0], target, gid, width, evidence))
            continue
        edges.extend(
            Edge(a, b, gid, width, "space boundary") for i, a in enumerate(ordered) for b in ordered[i + 1 :]
        )
    return edges


def _stair_spaces(model: ifcopenshell.file) -> dict[str, tuple[entity_instance, set[str]]]:
    """Stair GlobalId -> (stair, space ids) from boundaries and from space decomposition."""
    stairs: dict[str, tuple[entity_instance, set[str]]] = {}
    for rel in model.by_type("IfcRelSpaceBoundary"):
        element, space = rel.RelatedBuildingElement, rel.RelatingSpace
        if element is not None and space is not None and element.is_a() in _STAIRS:
            stairs.setdefault(element.GlobalId, (element, set()))[1].add(space.GlobalId)
    for space in model.by_type("IfcSpace"):
        for element in get_decomposition(space):
            if element.is_a() in _STAIRS:
                stairs.setdefault(element.GlobalId, (element, set()))[1].add(space.GlobalId)
    return stairs


def _storey_of(model: ifcopenshell.file, space_ids: set[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for gid in space_ids:
        container = get_parent(model.by_guid(gid))
        out[gid] = container.GlobalId if container is not None else None
    return out


def _stair_edges(model: ifcopenshell.file) -> list[Edge]:
    edges: list[Edge] = []
    for gid, (_, ids) in _stair_spaces(model).items():
        storeys = _storey_of(model, ids)
        ordered = sorted(i for i in ids if storeys[i] is not None)
        edges.extend(
            Edge(a, b, gid, None, "stair between storeys")
            for i, a in enumerate(ordered)
            for b in ordered[i + 1 :]
            if storeys[a] != storeys[b]
        )
    return edges


def build_graph(model: ifcopenshell.file) -> SpaceGraph:
    spaces = frozenset(s.GlobalId for s in model.by_type("IfcSpace"))
    edges = tuple(e for e in (*_door_edges(model), *_stair_edges(model)) if {e.a, e.b} - _SENTINELS)
    return SpaceGraph(spaces, edges)


def _search(
    adj: dict[str, list[tuple[str, Edge]]], start: str, blocked: Collection[str] = ()
) -> tuple[dict[str, tuple[str, Edge] | None], bool]:
    """BFS over positive edges; returns (parent map, whether an UNKNOWN edge touches the reached set)."""
    parent: dict[str, tuple[str, Edge] | None] = {start: None}
    queue, unknown = deque([start]), not adj.get(start)
    while queue:
        node = queue.popleft()
        if node == OUTSIDE:
            continue  # leaving the building ends a route
        for other, edge in adj.get(node, ()):
            if other == UNKNOWN:
                unknown = True
            elif other not in parent and other not in blocked:
                parent[other] = (node, edge)
                queue.append(other)
    return parent, unknown


def _verdict(parent: dict, unknown: bool) -> Reach:
    if OUTSIDE in parent:
        return Reach.YES
    return Reach.UNKNOWN if unknown else Reach.NO


def route_to_outside(graph: SpaceGraph, space_id: str) -> RouteResult:
    parent, unknown = _search(graph.adjacency(), space_id)
    reach = _verdict(parent, unknown)
    if reach is not Reach.YES:
        return RouteResult(reach)
    nodes, doors, node = [], [], OUTSIDE
    while (step := parent[node]) is not None:
        nodes.append(step[0])
        doors.append(step[1].element_id)
        node = step[0]
    return RouteResult(reach, tuple(reversed(nodes)), tuple(reversed(doors)), len(doors))


def separate_from(graph: SpaceGraph, space_id: str, other_ids: Collection[str]) -> Reach:
    """YES: a route to OUTSIDE exists that never enters other_ids. NO/UNKNOWN as for route_to_outside."""
    if space_id in other_ids:
        return Reach.NO
    parent, unknown = _search(graph.adjacency(), space_id, other_ids)
    return _verdict(parent, unknown)


def _flow_network(graph: SpaceGraph) -> dict[tuple[str, bool], dict[tuple[str, bool], int]]:
    """Node splitting: (id, False)=in, (id, True)=out; a space passes one route, edges pass one each."""
    cap: dict[tuple[str, bool], dict[tuple[str, bool], int]] = defaultdict(lambda: defaultdict(int))
    for node in graph.spaces:
        cap[(node, False)][(node, True)] = 1
    for e in graph.edges:
        if UNKNOWN in (e.a, e.b):
            continue
        for u, v in ((e.a, e.b), (e.b, e.a)):
            cap[(u, True)][(v, False)] += 1
            cap[(v, False)][(u, True)] += 0  # residual arc
    cap[(OUTSIDE, False)][(OUTSIDE, True)] = _INF
    return cap


def _augment(cap: dict, source: tuple[str, bool], sink: tuple[str, bool]) -> bool:
    parent = {source: source}
    queue = deque([source])
    while queue and sink not in parent:
        u = queue.popleft()
        for v, c in list(cap[u].items()):
            if c > 0 and v not in parent:
                parent[v] = u
                queue.append(v)
    if sink not in parent:
        return False
    v = sink
    while v != source:
        u = parent[v]
        cap[u][v] -= 1
        cap[v][u] += 1
        v = u
    return True


def independent_exits(graph: SpaceGraph, space_id: str) -> ExitCount:
    """Routes to OUTSIDE sharing no door and no intermediate space (unit-capacity max-flow)."""
    adj = graph.adjacency()
    _, unknown = _search(adj, space_id)
    cap = _flow_network(graph)
    source, sink = (space_id, True), (OUTSIDE, False)
    count = 0
    if space_id in graph.spaces:
        while _augment(cap, source, sink):
            count += 1
    return ExitCount(count, unknown)
