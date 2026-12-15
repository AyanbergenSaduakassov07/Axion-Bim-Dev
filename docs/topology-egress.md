# Egress topology (`axiom.topology`)

One shared space graph for route-tracing norm rules (independent exits, discharge to outdoors, exit count,
exits that must not cross a given section).

**Nodes**: every IfcSpace GlobalId, plus `OUTSIDE` and `UNKNOWN`.

**Edges** (`Edge`: two nodes, `element_id`, declared `width` from `Pset_DoorCommon.ClearWidth` in model
units, `evidence`). Built in one pass over `IfcRelSpaceBoundary`; passages are IfcDoor, IfcOpeningElement,
IfcVirtualElement.
- Passage bounded by two or more spaces: those spaces are linked ("space boundary").
- One space and an `EXTERNAL` boundary: space to `OUTSIDE` ("external boundary").
- One space and no such evidence: space to `UNKNOWN`. Never to `OUTSIDE`; counts are never used to infer
  "internal" (same convention as `kz_fire.exits._door_exit_role`). A stair-labelled space is not treated as
  proof of an exit.
- IfcStair/IfcStairFlight linked to spaces (by boundary or aggregated into a space) on different storeys
  link those spaces ("stair between storeys").

**Tri-state guarantee** (`Reach`, never a bare bool):
- `YES`: a path using only positive-evidence edges exists.
- `NO`: no path, and no space reachable from the start has an UNKNOWN edge or lacks doors, so the picture is
  complete.
- `UNKNOWN`: otherwise (an UNKNOWN edge touches the reachable set, or the space has no doors modelled).

**API**: `build_graph(model)`, `route_to_outside(graph, id) -> RouteResult(reach, space_ids, door_ids,
hops)`, `independent_exits(graph, id) -> ExitCount(count, lower_bound)` (vertex- and edge-disjoint routes
by unit max-flow; `lower_bound=True` means UNKNOWN doors may hide more exits),
`separate_from(graph, id, other_ids) -> Reach` (`YES` = a route to OUTSIDE exists that never enters
`other_ids`).

**Mapping to a norm rule**: `YES` and a satisfied count -> pass; `NO` (or `count` too low with
`lower_bound=False`) -> fail; `UNKNOWN` (or too-low count with `lower_bound=True`) ->
`CheckStatus.INSUFFICIENT_DATA`, with missing input "IfcRelSpaceBoundary with InternalOrExternalBoundary on
the doors of <space>". Never fail on UNKNOWN.

**Limits**: stairs need a boundary or aggregation to a space (no plan-overlap matching); doors with no
boundaries are invisible; clear width is not unit-converted.
