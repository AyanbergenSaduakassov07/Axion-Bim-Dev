import json
from dataclasses import asdict

import ifcopenshell.api
import numpy as np
import pytest
from typer.testing import CliRunner

from axiom.cli import app
from axiom.passport import read_passport


def api(model, action, **kwargs):
    return ifcopenshell.api.run(action, model, **kwargs)


def add_set(model, product, name, **properties):
    qto = name.startswith(("Qto_", "BaseQuantities"))
    kind = "qto" if qto else "pset"
    definition = api(model, f"pset.add_{kind}", product=product, name=name)
    api(model, f"pset.edit_{kind}", **{kind: definition}, properties=properties)
    return definition


def build_passport_model():
    model = api(None, "project.create_file", version="IFC4")
    org = api(model, "owner.add_organisation", identification="AX", name="Axiom fixture")
    person = api(model, "owner.add_person", given_name="Ayan")
    api(model, "owner.add_person_and_organisation", person=person, organisation=org)
    api(model, "owner.add_application", application_developer=org, application_full_name="Fixture CAD")
    project = api(model, "root.create_entity", ifc_class="IfcProject", name="Clinic")
    project.LongName, project.Phase, project.Description = "Test clinic", "Design", "<script>fixture</script>"
    api(model, "unit.assign_unit")
    world = api(model, "context.add_context", context_type="Model")
    body = api(
        model,
        "context.add_context",
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=world,
    )
    api(model, "georeference.add_georeferencing", name="EPSG:32643")
    api(model, "georeference.edit_georeferencing", coordinate_operation={"Eastings": 100.0})
    site = api(model, "root.create_entity", ifc_class="IfcSite", name="Campus")
    building = api(model, "root.create_entity", ifc_class="IfcBuilding", name="Main")
    site.SiteAddress = model.create_entity("IfcPostalAddress", Town="Almaty", AddressLines=["Main 2"])
    site.RefLatitude, site.RefLongitude, site.LandTitleNumber = (43, 15, 0), (76, 55, 0), "L-1"
    api(model, "aggregate.assign_object", relating_object=project, products=[site])
    api(model, "aggregate.assign_object", relating_object=site, products=[building])
    add_set(model, site, "Pset_SiteCommon", GrossPlannedArea=210.0)
    add_set(
        model,
        building,
        "Pset_BuildingCommon",
        NumberOfStoreys=3,
        GrossPlannedArea=200.0,
        NetPlannedArea=32.0,
        OccupancyType="Healthcare",
        IsLandmarked=model.create_entity("IfcBoolean", False),
    )
    add_set(
        model,
        building,
        "Qto_BuildingBaseQuantities",
        GrossFootprintArea=100.0,
        GrossFloorArea=200.0,
        Height=3280.0,
        GrossVolume=328.0,
    )
    for index, top in enumerate((0.0, 3.28)):
        storey = api(model, "root.create_entity", ifc_class="IfcBuildingStorey", name=f"Level {index}")
        storey.Elevation = index * 3250.0
        api(model, "aggregate.assign_object", relating_object=building, products=[storey])
        add_set(model, storey, "Qto_BuildingStoreyBaseQuantities", GrossFloorArea=100.0)
        slab = api(model, "root.create_entity", ifc_class="IfcSlab", predefined_type="FLOOR")
        space = api(model, "root.create_entity", ifc_class="IfcSpace", name=f"Room {index}")
        api(model, "spatial.assign_container", relating_structure=storey, products=[slab])
        api(model, "aggregate.assign_object", relating_object=storey, products=[space])
        for obj, side, z, depth in ((slab, 10, top - 0.2, 0.2), (space, 4, index * 3.25, 2.5)):
            rep = api(
                model,
                "geometry.add_slab_representation",
                context=body,
                depth=depth,
                polyline=[(0.0, 0.0), (side, 0.0), (side, side), (0.0, side), (0.0, 0.0)],
            )
            api(model, "geometry.assign_representation", product=obj, representation=rep)
            matrix = np.eye(4)
            matrix[2, 3] = z
            api(model, "geometry.edit_object_placement", product=obj, matrix=matrix)
        add_set(model, space, "Qto_SpaceBaseQuantities", NetFloorArea=16.0 + index)
    wall = api(model, "root.create_entity", ifc_class="IfcWall", name="Documented wall")
    doc = model.create_entity("IfcDocumentInformation", Identification="D-1", Name="Plan", Revision="A")
    ref = model.create_entity(
        "IfcDocumentReference", Identification="Sheet 1", Location="urn:plan", ReferencedDocument=doc
    )
    model.create_entity(
        "IfcRelAssociatesDocument",
        GlobalId=ifcopenshell.guid.new(),
        RelatingDocument=ref,
        RelatedObjects=[wall],
    )
    approval = model.create_entity("IfcApproval", Identifier="A-1", Name="Approved")
    model.create_entity(
        "IfcRelAssociatesApproval",
        GlobalId=ifcopenshell.guid.new(),
        RelatingApproval=approval,
        RelatedObjects=[wall],
    )
    classification = model.create_entity("IfcClassification", Name="Uniclass", Edition="2025", Source="NBS")
    model.create_entity("IfcClassificationReference", Identification="Ss", ReferencedSource=classification)
    zone = api(model, "root.create_entity", ifc_class="IfcZone", name="Clinic zone")
    api(model, "group.assign_group", group=zone, products=model.by_type("IfcSpace"))
    return model


ifc_fixture = pytest.fixture(name="passport_model")(build_passport_model)


def test_ifc4_passport(passport_model):
    data = json.loads(json.dumps(asdict(read_passport(passport_model)), allow_nan=False))
    assert data["schema"] == "IFC4"
    assert data["projects"][0]["attributes"]["LongName"] == "Test clinic"
    assert data["units"] == {"length": "MILLIMETRE", "area": "SQUARE_METRE", "volume": "CUBIC_METRE"}
    assert data["applications"][0]["attributes"]["ApplicationFullName"] == "Fixture CAD"
    assert data["organisations"][0]["attributes"]["Name"] == "Axiom fixture"
    assert data["sites"][0]["addresses"][0]["attributes"]["Town"] == "Almaty"
    assert data["sites"][0]["attributes"]["LandTitleNumber"] == "L-1"
    assert data["map_conversions"][0]["attributes"]["Eastings"] == 100.0
    assert data["projected_crs"][0]["attributes"]["Name"] == "EPSG:32643"
    assert [s["attributes"]["Elevation"] for s in data["buildings"][0]["storeys"]] == [0.0, 3250.0]
    props = data["buildings"][0]["property_sets"][0]["members"]
    assert {p["attributes"]["Name"]: p["attributes"]["NominalValue"] for p in props}["IsLandmarked"] is False
    wall_gid = passport_model.by_type("IfcWall")[0].GlobalId
    ref = next(doc for doc in data["documents"] if doc["class"] == "IfcDocumentReference")
    info = next(doc for doc in data["documents"] if doc["class"] == "IfcDocumentInformation")
    assert ref["attachments"] == info["attachments"] == {"IfcWall": {"count": 1, "global_ids": [wall_gid]}}
    assert data["approvals"][0]["attachments"]["IfcWall"]["count"] == 1
    assert data["classifications"][0]["reference_count"] == 1
    assert data["zones"][0]["member_count"] == 2


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4X3"])
def test_passport_schema_variants(schema):
    model = api(None, "project.create_file", version=schema)
    org = api(model, "owner.add_organisation", identification="Org", name="Legacy exporter")
    person = api(model, "owner.add_person", identification="P1")
    api(model, "owner.add_person_and_organisation", person=person, organisation=org)
    api(model, "owner.add_application", application_developer=org)
    api(model, "root.create_entity", ifc_class="IfcProject", name="Project")
    if schema == "IFC2X3":
        address = model.create_entity("IfcPostalAddress", Town="Astana")
        site = api(model, "root.create_entity", ifc_class="IfcSite", name="Site")
        site.SiteAddress = address
        model.create_entity("IfcDocumentReference", ItemReference="2X3", Location="urn:legacy")
    data = asdict(read_passport(model))
    assert data["schema"].startswith(schema)
    assert data["organisations"][0]["attributes"]["Name"] == "Legacy exporter"
    if schema == "IFC2X3":
        assert data["creation_time"]
        assert data["sites"][0]["addresses"][0]["attributes"]["Town"] == "Astana"
        assert data["documents"][0]["attributes"]["ItemReference"] == "2X3"


def test_passport_cli_prints_json(passport_model, tmp_path):
    path = tmp_path / "clinic.ifc"
    passport_model.write(path)
    result = CliRunner().invoke(app, ["passport", str(path)])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["passport"]["projects"][0]["attributes"]["Name"] == "Clinic"
    assert any(i["key"] == "volume" and i["status"] == "agree" for i in data["tep"])
    assert data["pending_source"]
