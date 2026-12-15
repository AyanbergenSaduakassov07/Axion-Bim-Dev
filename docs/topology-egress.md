# Egress topology (`axiom.topology`)

One shared space graph for route-tracing norm rules (independent exits, discharge to outdoors, exit count,
exits that must not cross a given section).

**Nodes**: every IfcSpace GlobalId, plus `OUTSIDE` and `UNKNOWN`. Exterior spaces (IFC4 `PredefinedType`
EXTERNAL, IFC2X3 `InteriorOrExteriorSpace` EXTERNAL, IfcExternalSpatialElement) are never nodes: reaching one
means `OUTSIDE` when it is on the lowest storey of its building, `UNKNOWN` otherwise.

**Edges** (`Edge`: two nodes, `element_id`, `width`, `evidence`). `width` is `Pset_DoorCommon.ClearWidth`
(or the Qto) in metres through the shared `kz_mgn._width` helper. Built from `IfcRelSpaceBoundary` in one pass.
- IfcDoor and IfcVirtualElement boundaries are passages. An IfcOpeningElement is a passage only through its
  filling: filled by an IfcDoor, that door is used; filled by a window or anything else, it is not a passage;
  unfilled, it links its space to `UNKNOWN` only.
- A passage bounding two or more spaces links them ("space boundary").
- One space and `InternalOrExternalBoundary == "EXTERNAL"` (not EXTERNAL_EARTH, EXTERNAL_FIRE, NOTDEFINED,
  INTERNAL): `OUTSIDE` only when the space is on the lowest storey of its building (all storeys when there is
  one; by `Elevation` otherwise) or the door has `Pset_DoorCommon.FireExit` True. An EXTERNAL face above
  ground may be a balcony, so it links to `UNKNOWN`.
- One space and no such evidence: `UNKNOWN`. Never `OUTSIDE`.
- Stairs and ramps (IfcStair, IfcStairFlight, IfcRamp, IfcRampFlight; flights merged into the parent through
  IfcRelAggregates) link spaces on different storeys when their spaces are known from a space boundary or
  aggregation into a space. Containment in a storey cannot name spaces, so a stair or ramp resolved only that
  way is "unresolved".
- Unresolved vertical links: every space on a non-lowest storey (or with no resolvable storey) gets an
  `UNKNOWN` edge when its building has an unresolved stair or ramp, or when no resolved stair/ramp touches its
  storey. Nothing is silently dropped.

**Completeness**: `SpaceGraph.incomplete` is True when an IfcDoor, or a door-filled or unfilled opening, exists
with no space boundary at all. Then `NO` becomes `UNKNOWN` and `ExitCount.lower_bound` is True.

**Tri-state guarantee** (`Reach`, never a bare bool):
- `YES`: a path using only positive-evidence edges exists.
- `NO`: no path, the graph is complete, and no space reachable from the start has an UNKNOWN edge or lacks
  doors.
- `UNKNOWN`: otherwise.

**API**: `build_graph(model)`; `route_to_outside(graph, id) -> RouteResult(reach, space_ids, door_ids, hops)`;
`routes_to_outside(graph) -> dict[id, RouteResult]` (one BFS from OUTSIDE for all spaces);
`independent_exits(graph, id) -> ExitCount(count, lower_bound)` (unit max-flow with node splitting; every space
and every passage element, including a door bounding three or more spaces and a stair, passes one route);
`separate_from(graph, id, other_ids) -> Reach` (`YES` = a route to OUTSIDE exists that never enters
`other_ids`; a start space inside `other_ids` returns `NO` by design). Adjacency and the flow template are
cached on the graph object, nothing is global.

**Mapping to a norm rule**: `YES` and a satisfied count -> pass; `NO` (or too low a count with
`lower_bound=False`) -> fail; `UNKNOWN` (or too low a count with `lower_bound=True`) ->
`CheckStatus.INSUFFICIENT_DATA`, missing input "IfcRelSpaceBoundary with InternalOrExternalBoundary on the
doors of <space>". Never fail on UNKNOWN.

**Limits**: no plan-overlap matching for stairs; a basement that is the lowest storey counts as ground; a
stair serving three storeys is one route in the flow count.
