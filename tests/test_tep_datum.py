import pytest
from ifcopenshell import entity_instance

from axiom.passport import read_passport
from axiom.rules.passport import run_passport_review
from axiom.tep import measure_tep
from tests.test_tep_kz import Model, _place, api


def test_height_and_volume_use_building_zero_across_site_placement() -> None:
    m = Model("public")
    site = m.model.by_type("IfcSite")[0]
    _place(m.model, site, z=131.2)
    _place(m.model, m.building, z=132.2)
    basement = m.storey("Basement", 129.2)
    basement.Elevation = -3.0
    m.slab(basement, top=129.2)
    ground = m.storey("Ground", 132.2)
    m.slab(ground, top=132.2)
    m.wall(ground, 0.0, 0.0, 10.0)
    # The fixture wall starts at world Z=0. Move it to the building's ground floor.
    wall = m.model.by_type("IfcWall")[0]
    _place(m.model, wall, z=132.2)
    ground.Elevation = None  # Placement fallback must also be relative to the same zero.

    items = m.items(None)
    assert items["storeys"].measured == 1
    assert items["height"].measured == pytest.approx(3.0)
    assert items["volume"].measured == pytest.approx(600.0)
    assert items["volume_above"].measured == pytest.approx(300.0)
    assert items["volume_below"].measured == pytest.approx(300.0)
    assert "IfcBuilding" in items["height"].method
    elevation = next(i for i in measure_tep(m.model) if i.key == "elevation" and i.step_id == basement.id())
    assert elevation.measured == pytest.approx(-3.0)
    assert elevation.status == "agree"


def _square_space(
    m: Model, storey: entity_instance, name: str, side: float, *, x: float = 0.0
) -> entity_instance:
    space = api(m.model, "root.create_entity", ifc_class="IfcSpace", name="01")
    space.LongName = name
    api(m.model, "aggregate.assign_object", relating_object=storey, products=[space])
    rep = api(
        m.model,
        "geometry.add_slab_representation",
        context=m.body,
        depth=3.0,
        polyline=[(0.0, 0.0), (side, 0.0), (side, side), (0.0, side), (0.0, 0.0)],
    )
    api(m.model, "geometry.assign_representation", product=space, representation=rep)
    _place(m.model, space, x=x, z=storey.Elevation)
    return space


@pytest.mark.parametrize("has_void_label", [True, False])
def test_net_area_excludes_overhead_voids_and_flags_unexplained_excess(has_void_label: bool) -> None:
    m = Model(None)
    ground = m.storey("Ground", 0.0)
    upper = m.storey("Upper", 3.0)
    m.slab(ground, side=5.0)
    m.slab(upper, side=2.0, x=3.0, top=3.0)
    _square_space(m, ground, "Entrance", 5.0)
    _square_space(m, upper, "empty", 2.0, x=3.0)  # A vacant room with a floor still counts.
    void = _square_space(m, upper, "empty" if has_void_label else "Room", 3.0)

    items = measure_tep(m.model)
    building = {i.key: i for i in items if i.ifc_class == "IfcBuilding"}
    assert building["gross_area"].measured == pytest.approx(29.0)
    assert building["net_area"].measured == pytest.approx(29.0 if has_void_label else 38.0)
    assert next(i for i in items if i.step_id == void.id()).measured == pytest.approx(9.0)
    output = run_passport_review(m.model, read_passport(m.model), items, model_id=1)
    excess = [f for f in output.findings if f.rule_id == "AX-TEP-NET-AREA-EXCESS"]
    if has_void_label:
        assert not excess
    else:
        assert building["net_area_excess"].measured == pytest.approx(9.0)
        assert len(excess) == 1
        assert excess[0].status == "warning"
        assert excess[0].global_id == m.building.GlobalId
