"""Known-answer checks for the COBie 2.4 exchange."""

import csv
import io
import json
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.project
import ifcopenshell.guid
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from typer.testing import CliRunner

from axiom.cli import app
from axiom.report.cobie import _prepare_sheets, export_cobie, qc_failures
from tests.test_api import V1, _model, _upload
from tests.test_api import client as shared_client

client = shared_client

EXPECTED = {
    "Contact": (1, 2),
    "Facility": (1, 5),
    "Floor": (2, 2),
    "Space": (3, 3),
    "Zone": (1, 1),
    "Type": (2, 25),
    "Component": (3, 9),
    "System": (1, 1),
    **dict.fromkeys(
        (
            "Instruction",
            "Assembly",
            "Connection",
            "Spare",
            "Resource",
            "Job",
            "Impact",
            "Document",
            "Attribute",
            "Coordinate",
            "Issue",
            "PickLists",
        ),
        (0, 0),
    ),
}


def _root(model: ifcopenshell.file, ifc_class: str, name: str, **attributes) -> ifcopenshell.entity_instance:
    return model.create_entity(ifc_class, GlobalId=ifcopenshell.guid.new(), Name=name, **attributes)


def _owner(model: ifcopenshell.file) -> ifcopenshell.entity_instance:
    address = model.create_entity("IfcTelecomAddress", ElectronicMailAddresses=["author@example.test"])
    person = model.create_entity("IfcPerson", GivenName="Ari", Addresses=[address])
    company = model.create_entity("IfcOrganization", Name="Test Design")
    actor = model.create_entity("IfcPersonAndOrganization", ThePerson=person, TheOrganization=company)
    application = model.create_entity(
        "IfcApplication",
        ApplicationDeveloper=company,
        Version="1",
        ApplicationFullName="Fixture author",
        ApplicationIdentifier="Fixture",
    )
    return model.create_entity(
        "IfcOwnerHistory",
        OwningUser=actor,
        OwningApplication=application,
        CreationDate=0,
        ChangeAction="ADDED",
    )


def _known_model() -> ifcopenshell.file:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    owner = _owner(model)

    def named(ifc_class: str, name: str, **attributes) -> ifcopenshell.entity_instance:
        return _root(model, ifc_class, name, OwnerHistory=owner, **attributes)

    length = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")
    units = model.create_entity("IfcUnitAssignment", Units=[length])
    project = named("IfcProject", "Project", UnitsInContext=units)
    site = named("IfcSite", "Site")
    building = named("IfcBuilding", "Building")
    floors = [named("IfcBuildingStorey", name, Elevation=i * 3.0) for i, name in enumerate(("L0", "L1"))]
    spaces = [named("IfcSpace", name, Description=name) for name in ("A", "B", "C")]
    hierarchy = [
        (project, [site]),
        (site, [building]),
        (building, floors),
        (floors[0], spaces[:2]),
        (floors[1], spaces[2:]),
    ]
    for parent, children in hierarchy:
        ifcopenshell.api.aggregate.assign_object(model, relating_object=parent, products=children)

    types = [named("IfcWallType", name, PredefinedType="STANDARD") for name in ("Wall A", "Wall B")]
    types[0].Description = "Wall type description"
    walls = [named("IfcWall", f"W{i}", Description=f"Wall {i}") for i in range(1, 5)]
    for wall_type, members in zip(types, [walls[:2], walls[2:3]], strict=True):
        named("IfcRelDefinesByType", "Type", RelatingType=wall_type, RelatedObjects=members)
    for room, wall in zip(spaces, walls[:3], strict=True):
        named("IfcRelContainedInSpatialStructure", "Space", RelatingStructure=room, RelatedElements=[wall])

    zone = named("IfcZone", "Zone")
    system = named("IfcSystem", "System")
    named("IfcRelAssignsToGroup", "Zone assignment", RelatingGroup=zone, RelatedObjects=[spaces[0]])
    named(
        "IfcRelAssignsToGroup", "System assignment", RelatingGroup=system, RelatedObjects=[walls[1], walls[3]]
    )
    return model


def _read(archive: ZipFile, sheet: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(archive.read(f"{sheet}.csv").decode("utf-8-sig"))))


def test_known_answer_cobie(tmp_path: Path) -> None:
    ifc, out = tmp_path / "known.ifc", tmp_path / "known.zip"
    _known_model().write(ifc)
    result = CliRunner().invoke(app, ["cobie", str(ifc), "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert "Missing required cells" in result.output
    with ZipFile(out) as archive:
        summary = json.loads(archive.read("summary.json"))
        assert summary == {
            sheet: {
                "rows": rows,
                "missing_required_cells": missing,
                "required_sheet_empty": 0,
                "duplicate_names": 0,
                "broken_references": 0,
            }
            for sheet, (rows, missing) in EXPECTED.items()
        }
        assert qc_failures(summary) == 48
        assert set(archive.namelist()) == {"summary.json", *(f"{sheet}.csv" for sheet in EXPECTED)}
        assert all(len(_read(archive, sheet)) == rows for sheet, (rows, _) in EXPECTED.items())
        assert (
            archive.read("Assembly.csv")
            .splitlines()[0]
            .startswith(b"\xef\xbb\xbfName,CreatedBy,CreatedOn,SheetName,")
        )
        components = _read(archive, "Component")
        assert [(row["Name"], row["TypeName"], row["Space"]) for row in components] == [
            ("W1", "Wall A", "A"),
            ("W2", "Wall A", "B"),
            ("W3", "Wall B", "C"),
        ]
        assert all(
            row["CreatedBy"] == "author@example.test" and row["SerialNumber"] == "n/a" for row in components
        )
        assert _read(archive, "Zone")[0]["SpaceNames"] == "A"
        assert _read(archive, "System")[0]["ComponentNames"] == "W2"
        assert _read(archive, "Floor")[0]["Elevation"] == "0.0"
        facility = _read(archive, "Facility")[0]
        assert (facility["Name"], facility["ProjectName"], facility["SiteName"]) == (
            "Building",
            "Project",
            "Site",
        )
        assert facility["LinearUnits"] == "meters"


def test_cobie_xlsx_matches_csv_and_stores_ifc_text_as_values(tmp_path: Path) -> None:
    model = _known_model()
    model.by_type("IfcWall")[0].Description = "=1+1"
    model.by_type("IfcWall")[1].Description = "#N/A"
    path, out = tmp_path / "known.ifc", tmp_path / "known.xlsx"
    model.write(path)

    result = CliRunner().invoke(app, ["cobie", str(path), "--format", "xlsx", "-o", str(out)])
    assert result.exit_code == 0, result.output
    workbook = load_workbook(out)
    body, _ = export_cobie(path)
    with ZipFile(io.BytesIO(body)) as archive:
        sheets = [name.removesuffix(".csv") for name in archive.namelist() if name.endswith(".csv")]
        assert workbook.sheetnames == [*sheets, "Summary"]
        for sheet in sheets:
            csv_rows = list(csv.reader(io.StringIO(archive.read(f"{sheet}.csv").decode("utf-8-sig"))))
            xlsx_rows = list(workbook[sheet].values)
            assert len(xlsx_rows) == len(csv_rows) == EXPECTED[sheet][0] + 1
            for csv_row, xlsx_row in zip(csv_rows, xlsx_rows, strict=True):
                assert xlsx_row == tuple(
                    float(text) if isinstance(value, (int, float)) else text
                    for text, value in zip(csv_row, xlsx_row, strict=True)
                )

        summary = json.loads(archive.read("summary.json"))
        columns = (
            "rows",
            "missing_required_cells",
            "required_sheet_empty",
            "duplicate_names",
            "broken_references",
        )
        assert list(workbook["Summary"].values) == [
            ("sheet", *columns),
            *((sheet, *(summary[sheet][column] for column in columns)) for sheet in sheets),
        ]

    component = workbook["Component"]
    description = [cell.value for cell in component[1]].index("Description") + 1
    for row, expected in [(2, "'=1+1"), (3, "#N/A")]:
        cell = component.cell(row, description)
        assert (cell.value, cell.data_type) == (expected, "s")


def test_cobie_api_downloads_xlsx(client: TestClient, ifc_path: Callable[[str], Path]) -> None:
    revision_id = _upload(client, _model(client), ifc_path("rev1"))["result"]["revision_id"]
    path = f"{V1}/revisions/{revision_id}/cobie"
    response = client.get(path, params={"format": "xlsx"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["content-disposition"] == (
        f'attachment; filename="axiom-revision-{revision_id}-cobie.xlsx"'
    )
    assert "Summary" in load_workbook(io.BytesIO(response.content)).sheetnames
    assert client.get(path, params={"format": "pdf"}).status_code == 422


def test_group_rows_reference_each_distinct_exported_member(tmp_path: Path) -> None:
    model = _known_model()
    rooms = model.by_type("IfcSpace")
    rooms[1].Name = rooms[0].Name
    zone_assignment = next(
        relation
        for relation in model.by_type("IfcRelAssignsToGroup")
        if relation.RelatingGroup.is_a("IfcZone")
    )
    zone_assignment.RelatedObjects = rooms[:2]
    system_assignment = next(
        relation
        for relation in model.by_type("IfcRelAssignsToGroup")
        if relation.RelatingGroup.is_a() == "IfcSystem"
    )
    system_assignment.RelatedObjects = model.by_type("IfcWall")[:2]
    path = tmp_path / "group.ifc"
    model.write(path)

    body, summary = export_cobie(path)
    assert summary["Space"]["duplicate_names"] == 1
    assert summary["Zone"]["duplicate_names"] == summary["System"]["duplicate_names"] == 0
    assert summary["Zone"]["rows"] == summary["System"]["rows"] == 2
    assert all(counts["broken_references"] == 0 for counts in summary.values())
    with ZipFile(io.BytesIO(body)) as archive:
        space_names = [row["Name"] for row in _read(archive, "Space")]
        assert len(set(space_names)) == 3
        assert [row["Space"] for row in _read(archive, "Component")] == space_names
        assert [row["SpaceNames"] for row in _read(archive, "Zone")] == space_names[:2]


def test_cobie_counts_broken_foreign_key_cells() -> None:
    _, summary = _prepare_sheets(
        {
            "Contact": [{"Email": "author@example.test", "CreatedBy": "missing@example.test"}],
            "Facility": [{"Name": "Building", "CreatedBy": "author@example.test"}],
            "Floor": [{"Name": "L0"}],
            "Space": [{"Name": "A", "FloorName": "L0"}, {"Name": "B", "FloorName": "L1"}],
            "Type": [{"Name": "Wall"}],
            "Component": [
                {"Name": "W1", "TypeName": "Wall", "Space": "A, B"},
                {"Name": "W2", "TypeName": "Wall", "Space": "A, Missing1, Missing2"},
                {"Name": "W3", "TypeName": "Missing type", "Space": "n/a"},
                {"Name": "W4", "TypeName": " ", "Space": ""},
            ],
            "Zone": [{"Name": "Zone", "SpaceNames": "Missing"}],
            "System": [{"Name": "System", "ComponentNames": "Missing"}],
            "Spare": [{"Name": "Spare", "CreatedBy": "missing@example.test"}],
        }
    )
    assert {
        sheet: counts["broken_references"] for sheet, counts in summary.items() if counts["broken_references"]
    } == {"Contact": 1, "Space": 1, "Component": 2, "Zone": 1, "System": 1, "Spare": 1}


def test_rev1_cobie(ifc_path: Callable[[str], Path], tmp_path: Path) -> None:
    original = ifc_path("rev1")
    raw = tmp_path / "raw.zip"
    runner = CliRunner()
    assert runner.invoke(app, ["cobie", str(original), "-o", str(raw)]).exit_code == 0
    with ZipFile(raw) as archive:
        assert len(_read(archive, "Floor")) == 2
        assert not _read(archive, "Component")

    # rev1 has no type assignments. Add one to a copy for the positive export check.
    model = ifcopenshell.open(original)
    wall = model.by_type("IfcWall")[0]
    wall_type = _root(model, "IfcWallType", "Fixture wall type", PredefinedType="STANDARD")
    _root(model, "IfcRelDefinesByType", "Fixture type", RelatingType=wall_type, RelatedObjects=[wall])
    typed, out = tmp_path / "rev1-typed.ifc", tmp_path / "rev1-typed.zip"
    model.write(typed)
    result = runner.invoke(app, ["cobie", str(typed), "-o", str(out)])
    assert result.exit_code == 0, result.output
    with ZipFile(out) as archive:
        assert _read(archive, "Floor")
        assert [(row["Name"], row["Space"]) for row in _read(archive, "Component")] == [(wall.Name, "n/a")]


def test_model_without_building_flags_empty_facility_and_floor(tmp_path: Path) -> None:
    model = _known_model()
    for entity in model.by_type("IfcBuildingStorey") + model.by_type("IfcBuilding"):
        model.remove(entity)
    path = tmp_path / "no-building.ifc"
    model.write(path)
    _, summary = export_cobie(path)
    assert summary["Facility"] == {
        "rows": 0,
        "missing_required_cells": 0,
        "required_sheet_empty": 1,
        "duplicate_names": 0,
        "broken_references": 0,
    }
    assert summary["Floor"]["required_sheet_empty"] == 1 and summary["Contact"]["required_sheet_empty"] == 0


def test_xlsx_drops_control_characters_from_ifc_text(tmp_path: Path) -> None:
    model = _known_model()
    model.by_type("IfcSpace")[0].Name = "Room\x01A"
    path = tmp_path / "ctrl.ifc"
    model.write(path)
    body, _ = export_cobie(path, format="xlsx")
    space = load_workbook(io.BytesIO(body))["Space"]
    names = [row[0] for row in space.iter_rows(min_row=2, values_only=True)]
    assert "RoomA" in names
