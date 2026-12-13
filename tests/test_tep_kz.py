"""ТЭП by СП РК 3.02-101 Прил. А and 3.02-107* Прил. Б on small IFC4 models with known answers."""

import ifcopenshell.api
import numpy as np
import pytest

from axiom.tep import measure_tep
from axiom.tep_kz import classify_space


def api(model, action, **kwargs):
    return ifcopenshell.api.run(action, model, **kwargs)


def _place(model, product, x=0.0, y=0.0, z=0.0, *, turn=False):
    matrix = np.eye(4)
    matrix[:3, 3] = (x, y, z)
    if turn:
        matrix[:2, :2] = [[0, -1], [1, 0]]
    api(model, "geometry.edit_object_placement", product=product, matrix=matrix)


class Model:
    """A building with metre-based storeys, slabs, spaces and walls."""

    def __init__(self, occupancy: str | None):
        self.model = api(None, "project.create_file", version="IFC4")
        project = api(self.model, "root.create_entity", ifc_class="IfcProject", name="P")
        api(self.model, "unit.assign_unit", length={"is_metric": True, "raw": "METERS"})
        world = api(self.model, "context.add_context", context_type="Model")
        self.body = api(
            self.model, "context.add_context", context_type="Model", context_identifier="Body",
            target_view="MODEL_VIEW", parent=world,
        )  # fmt: skip
        site = api(self.model, "root.create_entity", ifc_class="IfcSite", name="S")
        self.building = api(self.model, "root.create_entity", ifc_class="IfcBuilding", name="B")
        api(self.model, "aggregate.assign_object", relating_object=project, products=[site])
        api(self.model, "aggregate.assign_object", relating_object=site, products=[self.building])
        if occupancy:
            self.pset(self.building, "Pset_BuildingCommon", OccupancyType=occupancy)

    def pset(self, product, name, **props):
        definition = api(self.model, "pset.add_pset", product=product, name=name)
        api(self.model, "pset.edit_pset", pset=definition, properties=props)

    def storey(self, name: str, elevation: float):
        storey = api(self.model, "root.create_entity", ifc_class="IfcBuildingStorey", name=name)
        storey.Elevation = elevation
        api(self.model, "aggregate.assign_object", relating_object=self.building, products=[storey])
        _place(self.model, storey, z=elevation)
        return storey

    def _extrude(self, product, representation, x, y, z, *, turn=False):
        api(self.model, "geometry.assign_representation", product=product, representation=representation)
        _place(self.model, product, x, y, z, turn=turn)

    def slab(self, storey, side=10.0, name="Slab", x=0.0, top=0.0):
        slab = api(self.model, "root.create_entity", ifc_class="IfcSlab", predefined_type="FLOOR", name=name)
        api(self.model, "spatial.assign_container", relating_structure=storey, products=[slab])
        rect = [(0.0, 0.0), (side, 0.0), (side, side), (0.0, side), (0.0, 0.0)]
        rep = api(self.model, "geometry.add_slab_representation", context=self.body, depth=0.2, polyline=rect)
        self._extrude(slab, rep, x, 0.0, top - 0.2)
        return slab

    def space(self, storey, name, area, height=2.5, z=0.0):
        space = api(self.model, "root.create_entity", ifc_class="IfcSpace", name=name)
        api(self.model, "aggregate.assign_object", relating_object=storey, products=[space])
        rect = [(0.0, 0.0), (area, 0.0), (area, 1.0), (0.0, 1.0), (0.0, 0.0)]
        rep = api(
            self.model, "geometry.add_slab_representation", context=self.body, depth=height, polyline=rect
        )
        self._extrude(space, rep, 0.0, 0.0, z)

    def wall(self, storey, x, y, length, *, turn=False, height=3.0, external=True):
        wall = api(self.model, "root.create_entity", ifc_class="IfcWall", name="W")
        api(self.model, "spatial.assign_container", relating_structure=storey, products=[wall])
        rep = api(
            self.model, "geometry.add_wall_representation", context=self.body, length=length, height=height,
            thickness=0.2,
        )  # fmt: skip
        self._extrude(wall, rep, x, y, 0.0, turn=turn)
        self.pset(wall, "Pset_WallCommon", IsExternal=external)

    def shell(self, storey, side=10.0, **kwargs):
        """Four 0.2 m external walls on the slab edge: inner faces enclose (side - 0.4) squared."""
        self.wall(storey, 0.0, 0.0, side, **kwargs)
        self.wall(storey, 0.0, side - 0.2, side, **kwargs)
        self.wall(storey, 0.2, 0.0, side, turn=True, **kwargs)
        self.wall(storey, side, 0.0, side, turn=True, **kwargs)

    def items(self, rule_set):
        return {i.key: i for i in measure_tep(self.model, rule_set=rule_set) if i.ifc_class == "IfcBuilding"}


def public_model():
    m = Model("Healthcare")
    ground = m.storey("Level 1", 0.0)
    m.slab(ground)
    m.shell(ground)
    for name, area in (
        ("Кабинет", 20.0),
        ("Коридор", 10.0),
        ("Лестничная клетка", 15.0),
        ("Лифт", 4.0),
        ("Тамбур", 3.0),
        ("Котельная", 5.0),
        ("Лоджия", 6.0),
    ):
        m.space(ground, name, area)
    return m


def test_public_areas_follow_b1_to_b4():
    items = public_model().items(None)
    assert items["gross_area"].measured == pytest.approx(9.6**2)  # Б.1 inner faces of external walls
    assert items["useful_area"].measured == pytest.approx(
        35.0
    )  # Б.2 minus stair, lift; Б.4 minus tambour, loggia
    assert items["design_area"].measured == pytest.approx(20.0)  # Б.3 minus corridor and engineering room
    assert "Б.3" in items["design_area"].method
    assert items["gross_area"].method.startswith(
        "Геометрический метод Axiom по СП РК 3.02-107-2014* Прил. Б Б.1"
    )


def test_low_attic_is_excluded_by_b4_but_a_high_attic_counts():
    m = public_model()
    ground = m.model.by_type("IfcBuildingStorey")[0]
    m.space(ground, "Чердак низкий", 8.0, height=1.5)
    m.space(ground, "Чердак высокий", 6.0, height=2.4)
    assert m.items(None)["useful_area"].measured == pytest.approx(41.0)


def test_residential_open_rooms_use_a8_coefficients():
    m = Model("residential")
    flat = m.storey("Level 1", 0.0)
    m.slab(flat)
    for name, area in (
        ("Спальня", 12.0),
        ("Лоджия", 4.0),
        ("Балкон", 3.0),
        ("Веранда", 5.0),
        ("Лоджия-балкон", 2.0),
    ):
        m.space(flat, name, area)
    items = m.items(None)
    assert items["gross_area"].measured == pytest.approx(12.0)  # А.7 closed rooms only
    assert items["open_area"].measured == pytest.approx(4 * 0.5 + 3 * 0.3 + 5 * 0.8 + 2 * 0.4)
    assert "СП РК 3.02-101-2012 Прил. А А.8" in items["open_area"].method


def test_plinth_storey_counts_only_when_its_ceiling_is_2m_above_ground():
    for plinth, expected in ((-0.2, 2), (-1.5, 1)):
        m = Model("residential")
        low = m.storey("Plinth", plinth)
        m.slab(low, top=plinth)
        main = m.storey("Level 1", 0.4 if plinth == -1.5 else 3.0)
        m.slab(main, top=main.Elevation)
        assert m.items(None)["storeys"].measured == expected, plinth


def test_technical_storey_above_top_is_dropped_for_public_only():
    def build(occupancy):
        m = Model(occupancy)
        for name, z in (("Level 1", 0.0), ("Level 2", 3.5), ("Технический этаж", 7.0)):
            level = m.storey(name, z)
            m.slab(level, top=z)
        return m

    assert build("public").items(None)["storeys"].measured == 2  # Б.8
    assert build("residential").items(None)["storeys"].measured == 3  # А.5* exclusion is for lift sizing only


def test_volume_splits_at_zero_and_leaves_projecting_slabs_out_of_it():
    m = Model("public")
    basement = m.storey("Basement", -3.0)
    m.slab(basement, top=-3.0)
    ground = m.storey("Level 1", 0.0)
    m.slab(ground, top=0.0)
    m.slab(ground, side=2.0, name="Балкон", x=10.0, top=0.0)
    m.wall(ground, 0.0, 0.0, 10.0, height=3.0)
    items = m.items(None)
    assert items["volume_below"].measured == pytest.approx(300.0)
    assert items["volume_above"].measured == pytest.approx(300.0)
    assert items["volume"].measured == pytest.approx(600.0)
    assert items["footprint"].measured == pytest.approx(100.0 + 4.0)  # А.4/Б.7: projecting parts included


def test_rule_set_defaults_from_declared_use_and_can_be_overridden():
    assert "Б.7" in Model("Healthcare").items(None)["footprint"].method
    unknown = Model(None)
    level = unknown.storey("Level 1", 0.0)
    unknown.slab(level)
    footprint = unknown.items(None)["footprint"]
    assert "Набор правил СП РК не определён" in footprint.method
    assert "Б.7" not in footprint.method
    assert "А.4" in unknown.items("kz_residential")["footprint"].method
    with pytest.raises(ValueError, match="unknown rule_set"):
        measure_tep(unknown.model, rule_set="gost")


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Лестничная клетка", "stair"),
        ("Treppenhaus West", "stair"),
        ("Коридор 2", "corridor"),
        ("1-19", "unnamed"),
    ],
)
def test_space_classes(name, kind):
    m = Model(None)
    level = m.storey("L", 0.0)
    m.space(level, name, 5.0)
    assert classify_space(m.model.by_type("IfcSpace")[0]) == kind
