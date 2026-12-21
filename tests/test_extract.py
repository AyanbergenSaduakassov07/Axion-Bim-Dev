from collections import Counter

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.root
import pytest
from sqlalchemy import select, update

from axiom.extract import extract
from axiom.repo import revisions, tables
from axiom.repo.db import get_engine, migrate
from axiom.repo.projects import insert_model, insert_project
from tests.conftest import load_expected
from tests.test_fixtures import FIXTURES


def by_name(snap, name):
    return next(e for e in snap.elements if e.name == name)


def storey_guid(snap, name):
    return next(n.global_id for n in snap.spatial if n.name == name)


@pytest.mark.parametrize("name", FIXTURES)
def test_element_counts_match_expected(name, ifc_path):
    snap = extract(ifc_path(name))
    assert dict(Counter(e.ifc_class for e in snap.elements)) == load_expected(name)["counts"]


def test_globalids_and_step_ids_round_trip(ifc_path):
    path = ifc_path("clean")
    snap = extract(path)
    f = ifcopenshell.open(path)
    assert {(e.global_id, e.step_id) for e in snap.elements} == {
        (e.GlobalId, e.id()) for e in f.by_type("IfcElement")
    }


def test_metadata(ifc_path):
    meta = extract(ifc_path("clean")).meta
    assert meta.schema_name == "IFC4"
    assert meta.project_name == "Axiom Fixture Project"
    assert meta.length_scale == 1.0
    assert meta.units["LENGTHUNIT"] == "METRE"
    assert len(meta.file_sha256) == 64
    assert meta.file_size > 0


def test_millimetre_quantities_normalize_to_metres(ifc_path):
    snap = extract(ifc_path("weird_units"))
    length = next(q for q in by_name(snap, "C2").quantities if q.name == "Length")
    assert (length.value, length.unit, length.si_value) == (3000.0, "MILLIMETRE", pytest.approx(3.0))
    volume = next(q for q in by_name(snap, "C2").quantities if q.name == "GrossVolume")
    assert volume.si_value == pytest.approx(0.27)
    assert snap.meta.length_scale == 0.001
    assert {n.name: n.elevation_m for n in snap.spatial if n.ifc_class == "IfcBuildingStorey"} == {
        "Level 0": 0.0,
        "Level 1": pytest.approx(3.0),
    }


def test_element_relations(ifc_path):
    snap = extract(ifc_path("uncontained"))
    c1, w6 = by_name(snap, "C1"), by_name(snap, "W6")
    assert c1.storey_global_id == storey_guid(snap, "Level 0")
    assert c1.has_representation and c1.representation_types == ("SweptSolid",)
    assert c1.materials[0].name == "C30/37" and c1.materials[0].kind == "IfcMaterial"
    assert c1.classifications[0].identification == "Ss_20_10_75_35"
    assert c1.classifications[0].system == "Uniclass 2015"
    assert (w6.storey_global_id, w6.container_global_id) == (None, None)


def test_properties_are_extracted_without_internal_ids(ifc_path):
    w1 = by_name(extract(ifc_path("clean")), "W1")
    props = {(p.pset, p.name): p.value for p in w1.properties}
    assert props[("Pset_WallCommon", "FireRating")] == "REI60"
    assert props[("Pset_WallCommon", "IsExternal")] is True
    assert not any(p.name == "id" for p in w1.properties)
    assert not any(p.pset.startswith("Qto_") for p in w1.properties)


def test_missing_data_is_none_not_invented(ifc_path):
    snap = extract(ifc_path("no_geometry"))
    b3 = by_name(snap, "B3")
    assert (b3.has_representation, b3.representation_types) == (False, ())
    assert by_name(extract(ifc_path("missing_material")), "C2").materials == ()


@pytest.mark.parametrize("name", ["clean", "weird_units"])  # weird_units stores lengths in mm
def test_element_origin_is_world_placement_in_metres(name, ifc_path):
    snap = extract(ifc_path(name))
    assert by_name(snap, "W1").origin_m == pytest.approx((0.0, 0.0, 3.0))
    assert by_name(snap, "S1").origin_m == pytest.approx((3.0, 3.0, -0.2))


def test_element_tag_is_kept_as_the_authoring_tool_id(ifc_path, tmp_path):
    # Revit writes its ElementId to IfcElement.Tag; BCF add-ins use it to select the element in Revit
    f = ifcopenshell.open(ifc_path("clean"))
    next(e for e in f.by_type("IfcWall") if e.Name == "W1").Tag = "348812"
    f.write(str(tmp_path / "tagged.ifc"))
    snap = extract(tmp_path / "tagged.ifc")
    assert by_name(snap, "W1").tag == "348812"
    assert by_name(snap, "S1").tag is None


@pytest.fixture
def representation_model(ifc_path):
    f = ifcopenshell.open(ifc_path("clean"))
    wall = next(e for e in f.by_type("IfcWall") if e.Name == "W1")
    body = wall.Representation.Representations[0]
    axis = f.create_entity(
        "IfcPolyline",
        Points=[
            f.create_entity("IfcCartesianPoint", Coordinates=p) for p in [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]
        ],
    )

    def set_identifiers(identifiers):
        wall.Representation.Representations = tuple(
            f.create_entity(
                "IfcShapeRepresentation",
                ContextOfItems=body.ContextOfItems,
                RepresentationIdentifier=identifier,
                RepresentationType="Curve3D" if identifier == "Axis" else body.RepresentationType,
                Items=[axis] if identifier == "Axis" else body.Items,
            )
            for identifier in identifiers
        )
        return f, wall

    return set_identifiers


@pytest.mark.parametrize(
    ("identifiers", "expected"),
    [
        (("Axis", "Body"), ("Axis", "Body")),
        (("Body", "Axis"), ("Body", "Axis")),
        (("Axis",), ("Axis",)),
        ((None, "", "FootPrint", "Body", "Body"), ("FootPrint", "Body", "Body")),
        ((None,), ()),
        ((), ()),
    ],
)
def test_representation_identifiers_follow_file_order(representation_model, tmp_path, identifiers, expected):
    f, wall = representation_model(identifiers)
    if not identifiers:
        wall.Representation = None
    path = tmp_path / "representations.ifc"
    f.write(str(path))
    element = by_name(extract(path), "W1")
    assert element.representation_identifiers == expected
    assert element.has_representation is bool(identifiers)
    if identifiers == ("Axis",):
        assert element.representation_types == ("Curve3D",)
    if identifiers == (None,):
        assert element.representation_types == ("SweptSolid",)


def test_topology_representation_is_not_a_shape_identifier(representation_model, tmp_path):
    f, wall = representation_model(())
    wall.Representation.Representations = [
        f.create_entity(
            "IfcTopologyRepresentation",
            ContextOfItems=f.by_type("IfcGeometricRepresentationContext")[0],
            RepresentationIdentifier="Body",
            RepresentationType="Vertex",
            Items=[
                f.create_entity(
                    "IfcVertexPoint",
                    VertexGeometry=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)),
                )
            ],
        )
    ]
    path = tmp_path / "topology.ifc"
    f.write(str(path))
    element = by_name(extract(path), "W1")
    assert element.representation_identifiers == ()
    assert element.has_representation is True


@pytest.mark.parametrize("ifc_class", ["IfcStair", "IfcCurtainWall", "IfcElementAssembly"])
@pytest.mark.parametrize("own_representation", [False, True])
def test_aggregate_representation_identifiers_are_not_inherited(
    representation_model, tmp_path, ifc_class, own_representation
):
    f, wall = representation_model(("Body",))
    parent = ifcopenshell.api.root.create_entity(f, ifc_class=ifc_class, name="Parent")
    if own_representation:
        parent.Representation = f.create_entity(
            "IfcProductDefinitionShape", Representations=[wall.Representation.Representations[0]]
        )
        parent.Representation.Representations[0].RepresentationIdentifier = "Axis"
        representation_model(("Body",))
    ifcopenshell.api.aggregate.assign_object(f, products=[wall], relating_object=parent)
    path = tmp_path / "aggregate.ifc"
    f.write(str(path))
    snap = extract(path)
    assert by_name(snap, "Parent").representation_identifiers == (("Axis",) if own_representation else ())
    assert by_name(snap, "W1").representation_identifiers == ("Body",)


@pytest.mark.parametrize("identifiers", [("Axis", "Body"), (), None])
def test_representation_identifiers_persist(representation_model, tmp_path, identifiers):
    f, _ = representation_model(identifiers or ())
    path = tmp_path / "persist.ifc"
    f.write(str(path))
    snap = extract(path)
    wall = by_name(snap, "W1")
    if identifiers is None:
        legacy_wall = wall.model_dump(exclude={"representation_identifiers"})
        wall = type(wall).model_validate(legacy_wall)
        assert wall.representation_identifiers is None
        snap = snap.model_copy(update={"elements": (wall,)})
    engine = get_engine(f"sqlite:///{tmp_path / 'identifiers.db'}")
    migrate(engine)
    with engine.begin() as conn:
        model_id = insert_model(conn, insert_project(conn, "Demo"), "Model")
        revision = revisions.insert_snapshot(conn, model_id, snap)
        stored = conn.execute(
            select(tables.elements.c.representation_identifiers).where(tables.elements.c.name == "W1")
        ).scalar_one()
        assert stored == (None if identifiers is None else ",".join(identifiers))
        assert revisions.load_snapshot(conn, revision.id) == snap
        assert (
            revisions.load_element(conn, revision.id, wall.global_id).representation_identifiers
            == identifiers
        )
        conn.execute(update(tables.elements).values(representation_identifiers=None))
        assert all(
            e.representation_identifiers is None for e in revisions.load_snapshot(conn, revision.id).elements
        )
        assert revisions.load_element(conn, revision.id, wall.global_id).representation_identifiers is None


def test_malformed_files_still_extract(tmp_path):
    # Shapes from buildingSMART test files that crashed the whole audit: no IfcProject, `$` GlobalIds,
    # a material layer without a Material.
    f = ifcopenshell.file(schema="IFC4")
    site = f.create_entity("IfcSite", Name="S")
    wall = f.create_entity("IfcWall", Name="W")
    f.create_entity("IfcRelAggregates", RelatingObject=site, RelatedObjects=[f.create_entity("IfcBuilding")])
    layer = f.create_entity("IfcMaterialLayer", LayerThickness=0.2)
    layer_set = f.create_entity("IfcMaterialLayerSet", MaterialLayers=[layer])
    f.create_entity("IfcRelAssociatesMaterial", RelatedObjects=[wall], RelatingMaterial=layer_set)
    path = tmp_path / "malformed.ifc"
    f.write(str(path))

    snap = extract(path)

    assert snap.elements[0].global_id == f"#{wall.id()}"
    assert snap.elements[0].materials == ()
    assert {n.global_id for n in snap.spatial} == {
        f"#{site.id()}",
        f"#{site.IsDecomposedBy[0].RelatedObjects[0].id()}",
    }
    assert snap.meta.units == {}


@pytest.mark.parametrize("name", FIXTURES)
def test_shared_rows_keep_exact_values(name, ifc_path):
    # Rows are shared per distinct content; sharing must not merge 1, True and 1.0 or change a row.
    snap = extract(ifc_path(name))
    rows = [r for e in snap.elements for r in (*e.properties, *e.quantities)]
    assert len({id(r) for r in rows}) < len(rows) or len(rows) < 2
    for r in rows:
        assert type(r)(**r.model_dump()) == r
        assert all(type(getattr(r, f)) is type(v) for f, v in r.model_dump().items())
