"""Egress topology over IfcSpace, built from space boundaries (positive evidence only).

Nodes are IfcSpace GlobalIds plus OUTSIDE and UNKNOWN. A passage never becomes an edge to OUTSIDE without
an EXTERNAL space boundary on the lowest storey (or a FireExit door); a one-sided passage without that
evidence goes to UNKNOWN, so "no path" is only reported (Reach.NO) when everything around the reachable
spaces is known and the model has no door that is missing from the space boundaries.

shortcut: stair/ramp links come from boundaries or aggregation into a space only; containment in a storey
alone cannot name spaces, so such elements make upper storeys UNKNOWN. Add plan-overlap matching if needed.
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.rules.kz_mgn import DOOR_PSET, DOOR_QTO, _width

log = logging.getLogger(__name__)

OUTSIDE = "OUTSIDE"
UNKNOWN = "UNKNOWN"
_SENTINELS = frozenset({OUTSIDE, UNKNOWN})
_VERTICAL = ("IfcStair", "IfcStairFlight", "IfcRamp", "IfcRampFlight")
_SPACES = ("IfcSpace", "IfcExternalSpatialElement")
type Adjacency = dict[str, list[tuple[str, "Edge"]]]
type Parents = dict[str, tuple[str, "Edge"] | None]


class Reach(Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Edge:
    a: str
    b: str
    element_id: str  # door/opening/stair GlobalId
    width: float | None  # Pset_DoorCommon.ClearWidth (or Qto) in metres, when declared
    evidence: str


@dataclass(frozen=True)
class SpaceGraph:
    spaces: frozenset[str]
    edges: tuple[Edge, ...]
    incomplete: bool = False  # a door/opening in the model has no space boundary, so NO is not provable
    _cache: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def adjacency(self) -> Adjacency:
        if "adj" not in self._cache:
            adj: Adjacency = defaultdict(list)
            for e in self.edges:
                adj[e.a].append((e.b, e))
                adj[e.b].append((e.a, e))
            self._cache["adj"] = adj
        return self._cache["adj"]


@dataclass(frozen=True)
class RouteResult:
    reach: Reach
    space_ids: tuple[str, ...] = ()
    door_ids: tuple[str, ...] = ()
    hops: int | None = None


@dataclass(frozen=True)
class ExitCount:
    count: int
    lower_bound: bool  # True when UNKNOWN edges or unmodelled doors mean more exits may exist


# ---- model reading -------------------------------------------------------------------------------


def _up(element: entity_instance) -> list[entity_instance]:
    """Aggregate and containment parents (IFC2X3 and IFC4)."""
    parents = [r.RelatingObject for r in getattr(element, "Decomposes", None) or ()]
    parents += [r.RelatingStructure for r in getattr(element, "ContainedInStructure", None) or ()]
    return parents


def _find_up(element: entity_instance, ifc_class: str) -> entity_instance | None:
    for _ in range(6):  # space -> storey -> building is two steps; bound guards against cycles
        parents = _up(element)
        if not parents:
            return None
        if parents[0].is_a(ifc_class):
            return parents[0]
        element = parents[0]
    return None


class _Levels:
    """Storey of each space/element and the set of ground (lowest) storeys per building."""

    def __init__(self, model: ifcopenshell.file) -> None:
        by_building: dict[int | None, list[entity_instance]] = defaultdict(list)
        for storey in model.by_type("IfcBuildingStorey"):
            building = _find_up(storey, "IfcBuilding")
            by_building[building.id() if building else None].append(storey)
        self.ground: set[int] = set()
        for storeys in by_building.values():
            elevations = [s.Elevation for s in storeys]
            if len(storeys) == 1:
                self.ground.add(storeys[0].id())
            elif None not in elevations:
                self.ground.update(s.id() for s in storeys if s.Elevation == min(elevations))

    def storey(self, element: entity_instance) -> int | None:
        found = _find_up(element, "IfcBuildingStorey")
        return found.id() if found else None

    def building(self, element: entity_instance) -> int | None:
        found = _find_up(element, "IfcBuilding")
        return found.id() if found else None


def _is_exterior(space: entity_instance) -> bool:
    return (
        space.is_a("IfcExternalSpatialElement")
        or getattr(space, "PredefinedType", None) == "EXTERNAL"
        or getattr(space, "InteriorOrExteriorSpace", None) == "EXTERNAL"
    )


def _passages(element: entity_instance) -> list[entity_instance]:
    """Doors an element stands for; [element] for an unfilled opening; [] when not a passage."""
    if element.is_a("IfcDoor") or element.is_a("IfcVirtualElement"):
        return [element]
    if not element.is_a("IfcOpeningElement"):
        return []
    fillings = [r.RelatedBuildingElement for r in element.HasFillings or ()]
    if not fillings:
        return [element]
    return [f for f in fillings if f.is_a("IfcDoor")]


def _spaces(model: ifcopenshell.file) -> list[entity_instance]:
    found: list[entity_instance] = []
    for cls in _SPACES:
        try:
            found.extend(model.by_type(cls))
        except RuntimeError:  # class absent from the schema (IfcExternalSpatialElement in IFC2X3)
            log.debug("schema has no %s", cls)
    return found


class _Builder:
    def __init__(self, model: ifcopenshell.file) -> None:
        self.model = model
        self.levels = _Levels(model)
        self.edges: list[Edge] = []
        self.alias: dict[str, str] = {}  # space GlobalId -> node (exterior spaces collapse to a sentinel)
        self.space_storey: dict[str, int | None] = {}
        self.space_building: dict[str, int | None] = {}
        for space in _spaces(model):
            gid, storey = space.GlobalId, self.levels.storey(space)
            self.space_storey[gid] = storey
            self.space_building[gid] = self.levels.building(space)
            if _is_exterior(space):
                self.alias[gid] = OUTSIDE if storey in self.levels.ground else UNKNOWN
            else:
                self.alias[gid] = gid

    def run(self) -> SpaceGraph:
        seen = self._passage_edges()
        incomplete = any(
            not ({p.id(), *(q.id() for q in passages)} & seen)
            for cls in ("IfcDoor", "IfcOpeningElement")
            for p in self.model.by_type(cls)
            if (passages := _passages(p))  # window-filled openings are not passages
        )
        self._vertical_edges()
        real = frozenset(g for g, n in self.alias.items() if n == g)
        return SpaceGraph(real, tuple(self.edges), incomplete)

    def _passage_edges(self) -> set[int]:
        links: dict[int, tuple[entity_instance, set[str], bool]] = {}
        seen: set[int] = set()
        for rel in self.model.by_type("IfcRelSpaceBoundary"):
            element, space = rel.RelatedBuildingElement, rel.RelatingSpace
            if element is None or space is None or space.GlobalId not in self.alias:
                continue
            for passage in _passages(element):
                seen.update((element.id(), passage.id()))
                _, nodes, ext = links.get(passage.id(), (passage, set(), False))
                nodes.add(space.GlobalId)
                ext = ext or rel.InternalOrExternalBoundary == "EXTERNAL"
                links[passage.id()] = (passage, nodes, ext)
        for passage, spaces, external in links.values():
            self._link(passage, spaces, external)
        return seen

    def _link(self, passage: entity_instance, spaces: set[str], external: bool) -> None:
        gid = passage.GlobalId
        width = None
        if passage.is_a("IfcDoor"):
            width = _width(passage, "ClearWidth", DOOR_PSET, DOOR_QTO)[0]
        nodes = {self.alias[s] for s in spaces}
        real = sorted(nodes - _SENTINELS)
        if OUTSIDE in nodes:
            targets, evidence = [OUTSIDE], "exterior space on ground storey"
        elif UNKNOWN in nodes:
            targets, evidence = [UNKNOWN], "exterior space above ground"
        elif len(real) >= 2:
            self.edges.extend(
                Edge(a, b, gid, width, "space boundary") for i, a in enumerate(real) for b in real[i + 1 :]
            )
            return
        else:
            targets, evidence = self._one_sided(passage, real[0], external)
        self.edges.extend(Edge(r, t, gid, width, evidence) for r in real for t in targets)

    def _one_sided(self, passage: entity_instance, space: str, external: bool) -> tuple[list[str], str]:
        if not external:
            return [UNKNOWN], "no evidence"
        if passage.is_a("IfcOpeningElement"):
            return [UNKNOWN], "unfilled opening"  # shape unknown: could be a recess, never an exit
        # An EXTERNAL face above ground may be a balcony door: OUTSIDE needs ground level or FireExit.
        if self.space_storey[space] in self.levels.ground:
            return [OUTSIDE], "external boundary"
        if passage.is_a("IfcDoor") and get_pset(passage, DOOR_PSET, "FireExit") is True:
            return [OUTSIDE], "external boundary, FireExit"
        return [UNKNOWN], "external boundary above ground"

    def _vertical_edges(self) -> None:
        groups: dict[int, tuple[entity_instance, set[str]]] = {}

        def root(el: entity_instance) -> entity_instance:
            while (p := next((q for q in _up(el) if q.is_a() in _VERTICAL), None)) is not None:
                el = p
            return el

        def add(el: entity_instance, space_gid: str) -> None:
            top = root(el)
            groups.setdefault(top.id(), (top, set()))[1].add(space_gid)

        for rel in self.model.by_type("IfcRelSpaceBoundary"):
            el, sp = rel.RelatedBuildingElement, rel.RelatingSpace
            if el is not None and sp is not None and el.is_a() in _VERTICAL and sp.GlobalId in self.alias:
                add(el, sp.GlobalId)
        for cls in _VERTICAL:
            for el in self.model.by_type(cls):
                groups.setdefault(root(el).id(), (root(el), set()))
                for parent in _up(el):
                    if parent.is_a("IfcSpace"):
                        add(el, parent.GlobalId)
        linked_storeys: set[int] = set()
        unresolved_buildings: set[int | None] = set()
        for top, spaces in groups.values():
            storeys = {self.space_storey[s] for s in spaces if self.alias[s] == s}
            if len(storeys - {None}) >= 2:  # noqa: PLR2004
                linked_storeys |= storeys - {None}
                self._stair_edges(top, sorted(spaces))
            else:
                unresolved_buildings.add(self.levels.building(top))
                unresolved_buildings.update(self.space_building[s] for s in spaces)
        self._upper_unknown(linked_storeys, unresolved_buildings)

    def _stair_edges(self, top: entity_instance, spaces: list[str]) -> None:
        real = [s for s in spaces if self.alias[s] == s]
        self.edges.extend(
            Edge(a, b, top.GlobalId, None, "stair/ramp between storeys")
            for i, a in enumerate(real)
            for b in real[i + 1 :]
            if self.space_storey[a] != self.space_storey[b]
        )

    def _upper_unknown(self, linked: set[int], unresolved: set[int | None]) -> None:
        """Spaces whose way down cannot be traced get an UNKNOWN edge, never a silent dead end."""
        for gid, node in self.alias.items():
            if node != gid:
                continue
            storey = self.space_storey[gid]
            upper = storey is None or storey not in self.levels.ground
            no_link = storey is None or storey not in linked
            blocked = None in unresolved or self.space_building[gid] in unresolved
            if upper and (no_link or blocked):
                self.edges.append(Edge(gid, UNKNOWN, gid, None, "storey link unresolved"))


def build_graph(model: ifcopenshell.file) -> SpaceGraph:
    return _Builder(model).run()


# ---- queries -------------------------------------------------------------------------------------


def _search(graph: SpaceGraph, start: str, blocked: Collection[str] = ()) -> tuple[Parents, bool]:
    """BFS over positive edges; returns (parent map, whether an UNKNOWN edge touches the reached set)."""
    adj = graph.adjacency()
    parent: Parents = {start: None}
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


def _verdict(graph: SpaceGraph, parent: Parents, unknown: bool) -> Reach:
    if OUTSIDE in parent:
        return Reach.YES
    return Reach.UNKNOWN if unknown or graph.incomplete else Reach.NO


def route_to_outside(graph: SpaceGraph, space_id: str) -> RouteResult:
    parent, unknown = _search(graph, space_id)
    reach = _verdict(graph, parent, unknown)
    if reach is not Reach.YES:
        return RouteResult(reach)
    nodes, doors, node = [], [], OUTSIDE
    while (step := parent[node]) is not None:
        nodes.append(step[0])
        doors.append(step[1].element_id)
        node = step[0]
    return RouteResult(reach, tuple(reversed(nodes)), tuple(reversed(doors)), len(doors))


def _components(graph: SpaceGraph, remaining: Iterable[str]) -> dict[str, bool]:
    """space -> whether its closed component touches UNKNOWN (or has no doors at all)."""
    adj, flag, todo = graph.adjacency(), {}, set(remaining)
    while todo:
        start = todo.pop()
        members, queue, unknown = [start], deque([start]), not adj.get(start)
        while queue:
            for other, _ in adj.get(queue.popleft(), ()):
                if other == UNKNOWN:
                    unknown = True
                elif other in todo:
                    todo.discard(other)
                    members.append(other)
                    queue.append(other)
        flag.update(dict.fromkeys(members, unknown))
    return flag


def routes_to_outside(graph: SpaceGraph) -> dict[str, RouteResult]:
    """route_to_outside for every space in one BFS from OUTSIDE (plus one pass over closed components)."""
    adj = graph.adjacency()
    toward: Parents = {OUTSIDE: None}  # parent = the neighbour closer to OUTSIDE
    queue = deque([OUTSIDE])
    while queue:
        node = queue.popleft()
        for other, edge in adj.get(node, ()):
            if other != UNKNOWN and other not in toward:
                toward[other] = (node, edge)
                queue.append(other)
    out: dict[str, RouteResult] = {}
    for sid in graph.spaces & toward.keys():
        nodes, doors, node = [sid], [], sid
        while (step := toward[node])[0] != OUTSIDE:
            nodes.append(step[0])
            doors.append(step[1].element_id)
            node = step[0]
        doors.append(step[1].element_id)
        out[sid] = RouteResult(Reach.YES, tuple(nodes), tuple(doors), len(doors))
    flags = _components(graph, graph.spaces - toward.keys())
    for sid, unknown in flags.items():
        out[sid] = RouteResult(Reach.UNKNOWN if unknown or graph.incomplete else Reach.NO)
    return out


def separate_from(graph: SpaceGraph, space_id: str, other_ids: Collection[str]) -> Reach:
    """YES: a route to OUTSIDE exists that never enters other_ids. NO/UNKNOWN as for route_to_outside.

    A start space that is itself in other_ids returns NO by design: it cannot avoid itself.
    """
    if space_id in other_ids:
        return Reach.NO
    parent, unknown = _search(graph, space_id, other_ids)
    return _verdict(graph, parent, unknown)


type Cap = dict[tuple[str, bool], dict[tuple[str, bool], int]]


def _flow_template(graph: SpaceGraph) -> Cap:
    """Node splitting, (id, False)=in and (id, True)=out. Spaces and passage elements each pass one route."""
    cached = graph._cache.get("flow")
    if cached is not None:
        return cached
    cap: Cap = defaultdict(lambda: defaultdict(int))
    for node in graph.spaces:
        cap[(node, False)][(node, True)] = 1
    for e in graph.edges:
        if UNKNOWN in (e.a, e.b):
            continue
        el = f"e:{e.element_id}"
        cap[(el, False)][(el, True)] = 1
        for u, v in ((e.a, e.b), (e.b, e.a)):
            cap[(u, True)][(el, False)] = 1
            cap[(el, True)][(v, False)] = 1
    graph._cache["flow"] = cap
    return cap


def _augment(cap: Cap, source: tuple[str, bool], sink: tuple[str, bool]) -> bool:
    parent = {source: source}
    queue = deque([source])
    while queue and sink not in parent:
        u = queue.popleft()
        for v, c in cap.get(u, {}).items():
            if c > 0 and v not in parent:
                parent[v] = u
                queue.append(v)
    if sink not in parent:
        return False
    v = sink
    while v != source:
        u = parent[v]
        cap[u][v] -= 1
        cap.setdefault(v, {})[u] = cap.get(v, {}).get(u, 0) + 1
        v = u
    return True


def independent_exits(graph: SpaceGraph, space_id: str) -> ExitCount:
    """Routes to OUTSIDE sharing no passage element and no intermediate space (unit-capacity max-flow)."""
    _, unknown = _search(graph, space_id)
    cap = {u: dict(vs) for u, vs in _flow_template(graph).items()}  # template stays untouched
    source, sink = (space_id, True), (OUTSIDE, False)
    count = 0
    if space_id in graph.spaces:
        while _augment(cap, source, sink):
            count += 1
    return ExitCount(count, unknown or graph.incomplete)
