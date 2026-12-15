from __future__ import annotations

import time
from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.owner
import ifcopenshell.api.pset
import ifcopenshell.guid
import pytest

from axiom.topology import (
    UNKNOWN,
    Reach,
    build_graph,
    independent_exits,
    route_to_outside,
    routes_to_outside,
    separate_from,
)

FIXTURES = Path(__file__).parent / "fixtures"


class Builder:
    """Tiny model with explicit IfcRelSpaceBoundary records; storeys rise 3 m in creation order."""

    def __init__(self, version: str = "IFC4") -> None:
        self.m = ifcopenshell.api.project.create_file(version=version)
        if version == "IFC2X3":  # owner history is mandatory there
            person = ifcopenshell.api.owner.add_person(self.m)
            org = ifcopenshell.api.owner.add_organisation(self.m)
            user = ifcopenshell.api.owner.add_person_and_organisation(self.m, person=person, organisation=org)
            app = ifcopenshell.api.owner.add_application(self.m)
            ifcopenshell.api.owner.settings.get_user = lambda _ifc: user
            ifcopenshell.api.owner.settings.get_application = lambda _ifc: app
        self.project = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcProject", name="p")
        ifcopenshell.api.unit.assign_unit(self.m)
        self.building = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcBuilding")
        ifcopenshell.api.aggregate.assign_object(
            self.m, products=[self.building], relating_object=self.project
        )
        self.storeys: dict[str, ifcopenshell.entity_instance] = {}

    def storey(self, name: str = "L0"):
        if name not in self.storeys:
            st = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcBuildingStorey", name=name)
            st.Elevation = 3.0 * len(self.storeys)
            ifcopenshell.api.aggregate.assign_object(self.m, products=[st], relating_object=self.building)
            self.storeys[name] = st
        return self.storeys[name]

    def space(self, name: str, storey: str = "L0", exterior: bool = False):
        sp = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcSpace", name=name)
        ifcopenshell.api.aggregate.assign_object(self.m, products=[sp], relating_object=self.storey(storey))
        if exterior:
            sp.PredefinedType = "EXTERNAL"
        return sp

    def bound(self, space, element, boundary: str = "INTERNAL") -> None:
        self.m.create_entity(
            "IfcRelSpaceBoundary",
            GlobalId=ifcopenshell.guid.new(),
            RelatingSpace=space,
            RelatedBuildingElement=element,
            PhysicalOrVirtualBoundary="PHYSICAL",
            InternalOrExternalBoundary=boundary,
        )

    def door(self, *spaces, external: bool = False, boundary: str | None = None, **psets):
        d = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcDoor")
        for sp in spaces:
            self.bound(sp, d, boundary or ("EXTERNAL" if external else "INTERNAL"))
        if psets:
            pset = ifcopenshell.api.pset.add_pset(self.m, product=d, name="Pset_DoorCommon")
            props = {
                k: self.m.create_entity("IfcLengthMeasure", v) if k == "ClearWidth" else v
                for k, v in psets.items()
            }
            ifcopenshell.api.pset.edit_pset(self.m, pset=pset, properties=props)
        return d

    def opening(self, space, filling=None, boundary: str = "EXTERNAL"):
        o = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcOpeningElement")
        if filling is not None:
            self.m.create_entity(
                "IfcRelFillsElement",
                GlobalId=ifcopenshell.guid.new(),
                RelatingOpeningElement=o,
                RelatedBuildingElement=filling,
            )
        self.bound(space, o, boundary)
        return o

    def stair(self, *spaces, ifc_class: str = "IfcStair"):
        s = ifcopenshell.api.root.create_entity(self.m, ifc_class=ifc_class)
        ifcopenshell.api.aggregate.assign_object(self.m, products=[s], relating_object=spaces[0])
        for sp in spaces[1:]:
            self.bound(sp, s)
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
    room = b.space("room")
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
    b.storey("L0"), b.storey("L1")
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


def test_smoke_roundtrip_files(tmp_path: Path) -> None:
    for version in ("IFC4", "IFC2X3"):
        b = Builder(version)
        a, c = b.space("A"), b.space("C")
        b.door(a, c)
        b.door(c, external=True)
        path = tmp_path / f"{version}.ifc"
        b.m.write(str(path))
        g = build_graph(ifcopenshell.open(str(path)))
        assert len(g.spaces) == 2
        results = routes_to_outside(g)
        assert {r.reach for r in results.values()} == {Reach.YES}
        assert independent_exits(g, a.GlobalId).count == 1


def test_fixtures_open_safely() -> None:
    for path in sorted(FIXTURES.rglob("*.ifc"))[:20]:
        try:
            g = build_graph(ifcopenshell.open(str(path)))
        except ifcopenshell.SchemaError:
            continue  # IFC4X3 fixtures are not readable by this build
        assert all(r.reach in Reach for r in routes_to_outside(g).values())


def test_ifc2x3_model() -> None:
    b = Builder("IFC2X3")
    a = b.space("A")
    b.door(a, external=True)
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.YES


@pytest.mark.parametrize("value", ["EXTERNAL_EARTH", "EXTERNAL_FIRE", "NOTDEFINED", "INTERNAL"])
def test_only_external_boundary_is_outside(value: str) -> None:
    b = Builder()
    a = b.space("A")
    b.door(a, boundary=value)
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.UNKNOWN


def test_opening_filled_by_window_is_not_a_passage() -> None:
    b = Builder()
    a = b.space("A")
    win = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcWindow")
    b.opening(a, win)
    g = build_graph(b.m)
    assert not g.edges and not g.incomplete
    assert route_to_outside(g, a.GlobalId).reach is Reach.UNKNOWN


def test_opening_filled_by_door_uses_the_door() -> None:
    b = Builder()
    a = b.space("A")
    d = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcDoor")
    b.opening(a, d)
    r = route_to_outside(build_graph(b.m), a.GlobalId)
    assert r.reach is Reach.YES and r.door_ids == (d.GlobalId,)


def test_unfilled_opening_is_unknown_only() -> None:
    b = Builder()
    a = b.space("A")
    b.opening(a)
    g = build_graph(b.m)
    assert {e.b for e in g.edges} == {UNKNOWN}


def test_door_without_boundary_blocks_no() -> None:
    b = Builder()
    a, c, c2 = b.space("A"), b.space("C"), b.space("C2")
    b.door(a, c)
    b.door(c, c2)
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.NO
    ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcDoor")  # modelled, but no space boundary
    g = build_graph(b.m)
    assert g.incomplete
    assert route_to_outside(g, a.GlobalId).reach is Reach.UNKNOWN
    assert independent_exits(g, a.GlobalId).lower_bound is True
    assert routes_to_outside(g)[a.GlobalId].reach is Reach.UNKNOWN


def test_stair_contained_in_storey_leaves_upper_unknown() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L1")
    ground, up, up2 = b.space("g", "L0"), b.space("up", "L1"), b.space("up2", "L1")
    b.door(ground, external=True)
    b.door(up, up2)
    s = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcStair")
    ifcopenshell.api.spatial.assign_container(b.m, products=[s], relating_structure=b.storey("L0"))
    g = build_graph(b.m)
    assert route_to_outside(g, up.GlobalId).reach is Reach.UNKNOWN
    assert route_to_outside(g, ground.GlobalId).reach is Reach.YES


def test_upper_storey_without_any_stair_is_unknown() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L1")
    up, up2 = b.space("up", "L1"), b.space("up2", "L1")
    b.door(up, up2)
    assert route_to_outside(build_graph(b.m), up.GlobalId).reach is Reach.UNKNOWN


def test_stair_flights_merge_with_parent_stair() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L1")
    ground, up = b.space("g", "L0"), b.space("up", "L1")
    b.door(ground, external=True)
    stair = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcStair")
    f1 = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcStairFlight")
    f2 = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcStairFlight")
    ifcopenshell.api.aggregate.assign_object(b.m, products=[f1, f2], relating_object=stair)
    b.bound(ground, f1)
    b.bound(up, f2)
    r = route_to_outside(build_graph(b.m), up.GlobalId)
    assert r.reach is Reach.YES and r.hops == 2


def test_ramp_between_storeys() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L1")
    ground, up = b.space("g", "L0"), b.space("up", "L1")
    b.door(ground, external=True)
    ramp = ifcopenshell.api.root.create_entity(b.m, ifc_class="IfcRamp")
    b.bound(ground, ramp)
    b.bound(up, ramp)
    assert route_to_outside(build_graph(b.m), up.GlobalId).reach is Reach.YES


def test_three_space_door_counted_once() -> None:
    b = Builder()
    a, c1, c2 = b.space("A"), b.space("B"), b.space("C")
    b.door(a, c1, c2)
    b.door(c1, external=True)
    b.door(c2, external=True)
    assert independent_exits(build_graph(b.m), a.GlobalId).count == 1


def test_upper_storey_external_door_needs_fire_exit() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L5")
    ground, up = b.space("g", "L0"), b.space("up", "L5")
    b.door(ground, external=True)
    balcony = b.door(up, external=True)
    g = build_graph(b.m)
    assert {e.b for e in g.edges if e.element_id == balcony.GlobalId} == {UNKNOWN}
    assert route_to_outside(g, up.GlobalId).reach is Reach.UNKNOWN

    c = Builder()
    c.storey("L0"), c.storey("L5")
    c.space("g", "L0")
    up = c.space("up", "L5")
    c.door(up, external=True, FireExit=True)
    r = route_to_outside(build_graph(c.m), up.GlobalId)
    assert r.reach is Reach.YES


def test_exterior_space_ground_is_outside_upper_is_unknown() -> None:
    b = Builder()
    b.storey("L0"), b.storey("L1")
    a = b.space("A", "L0")
    b.door(a, b.space("yard", "L0", exterior=True))
    assert route_to_outside(build_graph(b.m), a.GlobalId).reach is Reach.YES

    c = Builder()
    c.storey("L0"), c.storey("L1")
    c.space("g", "L0")
    up = c.space("up", "L1")
    c.door(up, c.space("terrace", "L1", exterior=True))
    g = build_graph(c.m)
    assert route_to_outside(g, up.GlobalId).reach is Reach.UNKNOWN
    assert len(g.spaces) == 2  # the terrace is not a dead-end node


def test_width_comes_from_clear_width_in_metres() -> None:
    b = Builder()
    a = b.space("A")
    b.door(a, external=True, ClearWidth=950.0)  # project unit is mm
    assert build_graph(b.m).edges[0].width == pytest.approx(0.95)


def test_routes_to_outside_matches_single_queries() -> None:
    b = Builder()
    a, c, d, dead = b.space("A"), b.space("C"), b.space("D"), b.space("X")
    b.door(a, c)
    b.door(c, external=True)
    b.door(d)
    b.door(dead, b.space("Y"))
    b.door(dead, b.space("Z"))
    g = build_graph(b.m)
    bulk = routes_to_outside(g)
    for sid in g.spaces:
        single = route_to_outside(g, sid)
        assert (bulk[sid].reach, bulk[sid].hops) == (single.reach, single.hops)


def test_chain_of_2000_spaces_is_fast() -> None:
    b = Builder()
    spaces = [b.space(f"s{i}") for i in range(2000)]
    for x, y in zip(spaces, spaces[1:], strict=False):
        b.door(x, y)
    b.door(spaces[-1], external=True)
    start = time.perf_counter()
    g = build_graph(b.m)
    bulk = routes_to_outside(g)
    elapsed = time.perf_counter() - start
    assert bulk[spaces[0].GlobalId].hops == 2000
    assert all(r.reach is Reach.YES for r in bulk.values())
    assert elapsed < 1.5
