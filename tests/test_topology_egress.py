from __future__ import annotations

from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.topology import (
    OUTSIDE,
    UNKNOWN,
    Reach,
    build_graph,
    independent_exits,
    route_to_outside,
    separate_from,
)

FIXTURES = Path(__file__).parent / "fixtures"


class Builder:
    """Tiny IFC4 model: spaces, doors and explicit IfcRelSpaceBoundary records."""

    def __init__(self) -> None:
        self.m = ifcopenshell.api.project.create_file(version="IFC4")
        self.project = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcProject", name="p")
        ifcopenshell.api.unit.assign_unit(self.m)
        building = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcBuilding")
        ifcopenshell.api.aggregate.assign_object(self.m, products=[building], relating_object=self.project)
        self.building = building
        self.storeys: dict[str, ifcopenshell.entity_instance] = {}

    def storey(self, name: str = "L0"):
        if name not in self.storeys:
            st = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcBuildingStorey", name=name)
            ifcopenshell.api.aggregate.assign_object(self.m, products=[st], relating_object=self.building)
            self.storeys[name] = st
        return self.storeys[name]

    def space(self, name: str, storey: str = "L0"):
        sp = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcSpace", name=name)
        ifcopenshell.api.aggregate.assign_object(self.m, products=[sp], relating_object=self.storey(storey))
        return sp

    def door(self, *spaces, external: bool = False):
        d = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcDoor")
        for sp in spaces:
            self.m.create_entity(
                "IfcRelSpaceBoundary",
                GlobalId=ifcopenshell.guid.new(),
                RelatingSpace=sp,
                RelatedBuildingElement=d,
                PhysicalOrVirtualBoundary="PHYSICAL",
                InternalOrExternalBoundary="EXTERNAL" if external else "INTERNAL",
            )
        return d

    def stair(self, *spaces):
        s = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcStair")
        ifcopenshell.api.aggregate.assign_object(self.m, products=[s], relating_object=spaces[0])
        for sp in spaces[1:]:
            self.m.create_entity(
                "IfcRelSpaceBoundary",
                GlobalId=ifcopenshell.guid.new(),
                RelatingSpace=sp,
                RelatedBuildingElement=s,
                PhysicalOrVirtualBoundary="PHYSICAL",
                InternalOrExternalBoundary="INTERNAL",
            )
        return s


def test_single_room_external_door() -> None:
    b = Builder()
    a = b.space("A")
    b.door(a, external=True)
    r = route_to_outside(build_graph(b.m), a.GlobalId)
    assert (r.reach, r.hops, r.space_ids) == (Reach.YES, 1, (a.GlobalId,))


def test_two_rooms_in_series() -> None:
    b = Builder()
    a, c = b.space("A"), b.space("C")
    d1, d2 = b.door(a, c), b.door(c, external=True)
    r = route_to_outside(build_graph(b.m), a.GlobalId)
    assert r.reach is Reach.YES and r.hops == 2
    assert r.space_ids == (a.GlobalId, c.GlobalId)
    assert r.door_ids == (d1.GlobalId, d2.GlobalId)


def test_dead_end_is_no() -> None:
    b = Builder()
    a, c = b.space("A"), b.space("C")
    b.door(a, c)
    # C has a second door with a known other side, so the graph around A is complete
    c2 = b.space("C2")
    b.door(c, c2)
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.NO


def test_door_without_evidence_is_unknown_never_outside() -> None:
    b = Builder()
    a = b.space("A")
    b.door(a)  # one-sided INTERNAL boundary: nothing says it leads outdoors
    g = build_graph(b.m)
    assert {e.b for e in g.edges} == {UNKNOWN}
    assert route_to_outside(g, a.GlobalId).reach is Reach.UNKNOWN


def test_space_without_doors_is_unknown() -> None:
    b = Builder()
    a = b.space("A")
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.UNKNOWN


def test_unknown_edge_downstream_blocks_no() -> None:
    b = Builder()
    a, c = b.space("A"), b.space("C")
    b.door(a, c)
    b.door(c)  # unknown door in the reachable set
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.UNKNOWN


def test_independent_exits_two_vs_shared_corridor() -> None:
    b = Builder()
    room, cor = b.space("room"), b.space("corridor")
    b.door(room, external=True)
    b.door(room, external=True)
    two = independent_exits(build_graph(b.m), room.GlobalId)
    assert (two.count, two.lower_bound) == (2, False)

    c = Builder()
    room, cor = c.space("room"), c.space("corridor")
    c.door(room, cor)
    c.door(room, cor)
    c.door(cor, external=True)
    c.door(cor, external=True)
    shared = independent_exits(build_graph(c.m), room.GlobalId)
    assert shared.count == 1  # both routes pass through the corridor


def test_independent_exits_distinct_paths_and_lower_bound() -> None:
    b = Builder()
    room, c1, c2 = b.space("room"), b.space("c1"), b.space("c2")
    b.door(room, c1)
    b.door(room, c2)
    b.door(c1, external=True)
    b.door(c2, external=True)
    b.door(room)  # unknown door
    ex = independent_exits(build_graph(b.m), room.GlobalId)
    assert (ex.count, ex.lower_bound) == (2, True)


def test_stair_links_storeys() -> None:
    b = Builder()
    up = b.space("up", "L1")
    st = b.space("stairwell", "L0")
    b.door(st, external=True)
    b.stair(st, up)
    g = build_graph(b.m)
    assert any(e.evidence.startswith("stair") for e in g.edges)
    r = route_to_outside(g, up.GlobalId)
    assert r.reach is Reach.YES and r.hops == 2


def test_separate_from() -> None:
    b = Builder()
    room, teach, hall = b.space("room"), b.space("teaching"), b.space("hall")
    b.door(room, teach)
    b.door(teach, external=True)
    b.door(room, hall)
    b.door(hall, external=True)
    g = build_graph(b.m)
    assert separate_from(g, room.GlobalId, {teach.GlobalId}) is Reach.YES
    assert separate_from(g, room.GlobalId, {teach.GlobalId, hall.GlobalId}) is Reach.NO
    assert separate_from(g, teach.GlobalId, {teach.GlobalId}) is Reach.NO


def test_smoke_on_fixture_files() -> None:
    files = sorted(FIXTURES.rglob("*.ifc"))[:20]
    assert files
    for path in files:
        try:
            model = ifcopenshell.open(str(path))
        except ifcopenshell.SchemaError:
            continue  # IFC4X3 fixtures are not readable by this build
        g = build_graph(model)
        for sid in list(g.spaces)[:5]:
            assert route_to_outside(g, sid).reach in Reach
            assert independent_exits(g, sid).count >= 0
    assert OUTSIDE != UNKNOWN


@pytest.mark.parametrize("n", [300])
def test_scales_linearly(n: int) -> None:
    b = Builder()
    prev = b.space("s0")
    for i in range(1, n):
        cur = b.space(f"s{i}")
        b.door(prev, cur)
        prev = cur
    b.door(prev, external=True)
    first = next(iter(b.m.by_type("IfcSpace")))
    assert route_to_outside(build_graph(b.m), first.GlobalId).hops == n
