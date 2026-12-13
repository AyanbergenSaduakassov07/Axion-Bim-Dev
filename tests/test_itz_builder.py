"""Known answers for the Annex Д/Е ИТЗ builder and project IDS library."""

from collections import Counter
from pathlib import Path

import ifcopenshell
import pytest
from ifctester import ids

from axiom.ids import load_ids, run_ids
from axiom.itz import build_itz, itz_to_ids, load_catalogue
from tests.test_api import V1
from tests.test_api_auth import team  # noqa: F401 - imported fixture

BUILDINGS = Path(__file__).resolve().parents[1] / "standards" / "kz" / "itz-template-buildings.ids"
AR = {"stage": "П", "sections": ["АР"], "object_type": "building"}


def test_catalogue_cites_every_row_and_preserves_stage_columns() -> None:
    catalogue = load_catalogue()
    assert all(row.row.strip() for row in catalogue.rows)
    assert all(row.citation.startswith("СП РК 1.02-114-2018, табл.") for row in catalogue.rows)
    assert len({row.id for row in catalogue.rows}) == len(catalogue.rows)
    assert Counter(row.table for row in catalogue.rows) == {
        "Д.1": 11,
        "Д.2": 2,
        "Д.3": 7,
        "Е.1": 12,
        "Е.2": 7,
        "Е.3": 1,
        "Е.4": 26,
        "Е.5": 8,
        "Е.6": 7,
    }
    design = build_itz(**AR)
    working = build_itz("РД", ["АР"], "building")
    assert "номинальными" in next(row for row in design.rows if row.id == "LOD-WALL").lod["П"]
    assert "детальными" in next(row for row in working.rows if row.id == "LOD-WALL").lod["РД"]
    assert all(row.id != "LOD-RAIL" for row in working.rows)


def test_stage_p_architecture_known_answer(tmp_path: Path) -> None:
    spec = build_itz(**AR)
    path = tmp_path / "arch.ids"
    path.write_bytes(itz_to_ids(spec))
    doc = ids.open(str(path), validate=True)
    assert doc.info["title"].endswith("(draft)")
    assert doc.info["milestone"] == "П"
    assert len(doc.specifications) == 11
    assert spec.section_counts == {"АР": 11}
    by_id = {item.identifier: item for item in load_ids(path).specifications}
    door = by_id["AR-DOOR"]
    assert "СП РК 1.02-114-2018, табл. Е.1, п. 2 «Дверь»" in door.instructions
    assert any(getattr(facet, "baseName", None) == "FireRating" for facet in door.requirements)
    assert "табл. Е.1, п. 8 «Помещение»" in by_id["AR-SPACE"].instructions
    assert {facet.name for facet in by_id["AR-SPACE"].requirements} == {"Name", "LongName"}
    assert "табл. Е.1, п. 7 «Кровля»" in by_id["AR-ROOF"].instructions
    assert [facet.name for facet in by_id["AR-ROOF"].requirements] == ["Name"]
    roof = next(row for row in spec.rows if row.id == "AR-ROOF")
    assert "Материал" in roof.properties and "Рубероид, металлочерепица" in roof.note
    assert all("СП РК 1.02-114-2018" in item.instructions for item in doc.specifications)


def test_ifc4_rooms_pass_and_fail_generated_ids(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4")
    model.create_entity("IfcSpace", GlobalId=ifcopenshell.guid.new(), Name="101", LongName="Кухня")
    model.create_entity("IfcSpace", GlobalId=ifcopenshell.guid.new(), Name="102")
    roof = model.create_entity("IfcRoof", GlobalId=ifcopenshell.guid.new(), Name="Кровля")
    slab = model.create_entity(
        "IfcSlab", GlobalId=ifcopenshell.guid.new(), Name="Скат", PredefinedType="ROOF"
    )
    model.create_entity(
        "IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=roof, RelatedObjects=[slab]
    )
    model.create_entity(
        "IfcRelAssociatesMaterial",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=[slab],
        RelatingMaterial=model.create_entity("IfcMaterial", Name="Металлочерепица"),
    )
    ifc_path = tmp_path / "rooms.ifc"
    model.write(str(ifc_path))
    ids_path = tmp_path / "arch.ids"
    ids_path.write_bytes(itz_to_ids(build_itz(**AR)))
    result = run_ids(ifc_path, ids_path, model_id=1)
    assert result.counts["IDS:AR-SPACE"] == {"pass": 3, "fail": 1}
    assert result.counts["IDS:AR-ROOF"] == {"pass": 1}
    assert [
        (f.element_name, f.issue_key.split("/", 1)[1])
        for f in result.findings
        if f.status == "fail" and f.rule_id == "IDS:AR-SPACE"
    ] == [
        ("102", "attribute/LongName"),
    ]


def test_multisection_ids_validates_with_shared_and_project_requirements(tmp_path: Path) -> None:
    sections = list(load_catalogue().sections)
    extra = ids.Specification(name="Project room description", identifier="customer-id")
    extra.applicability.append(ids.Entity(name="IFCSPACE"))
    extra.requirements.append(ids.Attribute(name="Description"))
    spec = build_itz("РП", sections, "building", extra=[extra])
    generated = itz_to_ids(spec)
    path = tmp_path / "all-sections.ids"
    path.write_bytes(generated)
    ids.open(str(path), validate=True)
    assert generated == itz_to_ids(build_itz("РП", reversed(sections), "building", extra=[extra]))
    assert set(spec.section_counts) == set(sections)
    assert all(spec.section_counts.values())
    project = spec.checks[-1]
    assert project.identifier == "ITZ-PROJECT-1"
    assert "ИТЗ заказчика" in project.instructions and extra.identifier == "customer-id"
    valves = [check for check in spec.checks if check.identifier in {"VK-VALVE", "OV-VALVE"}]
    assert len(valves) == 1 and "сноска 4" in valves[0].instructions
    boards = [check for check in spec.checks if check.applicability[0].name == "IFCELECTRICDISTRIBUTIONBOARD"]
    assert len(boards) == 1
    ip_code = next(facet for facet in boards[0].requirements if getattr(facet, "baseName", None) == "IP_Code")
    assert "1. Вводно-распределительные устройства" in ip_code.instructions
    assert "2. Силовые и распределительные щиты" in ip_code.instructions


@pytest.mark.parametrize("stage", ["П", "РП", "РД"])
def test_buildings_pack_facets_are_covered(stage: str, tmp_path: Path) -> None:
    def facets(path: Path) -> set:
        result = set()
        for spec in load_ids(path).specifications:
            selector = spec.applicability[0]
            classes = (
                selector.name if isinstance(selector.name, str) else selector.name.options["enumeration"]
            )
            for entity in [classes] if isinstance(classes, str) else classes:
                for version in spec.ifcVersion:
                    for facet in spec.requirements:
                        data = facet.asdict("requirements")
                        data.pop("@instructions", None)
                        result.add(
                            (
                                version,
                                entity,
                                selector.predefinedType,
                                spec.minOccurs,
                                spec.maxOccurs,
                                type(facet).__name__,
                                repr(data),
                            )
                        )
        return result

    path = tmp_path / "buildings.ids"
    path.write_bytes(itz_to_ids(build_itz(stage, ["АР", "КЖ"], "building")))
    old, new = facets(BUILDINGS), facets(path)
    assert old <= new
    assert {(facet[1], facet[5]) for facet in new - old} == {("IFCTRANSPORTELEMENT", "Attribute")}


def test_editor_can_generate_and_viewer_can_read_but_cannot_generate(team) -> None:  # noqa: F811
    client, pid = team.client, team.ids["project_id"]
    editor, viewer = team.headers["editor"], team.headers["viewer"]
    catalogue = client.get(f"{V1}/itz/catalogue", headers=viewer)
    assert catalogue.status_code == 200
    assert {item["id"] for item in catalogue.json()["stages"]} == {"П", "РП", "РД"}
    assert catalogue.json()["object_types"][0]["label"] == {"ru": "Здание", "kk": "Ғимарат"}
    labels = {item["id"]: item["label"] for item in catalogue.json()["sections"]}
    assert labels["АР"] == {"ru": "Архитектурные элементы", "kk": "Сәулет"}
    assert labels["ЭЛ"] == {"ru": "ЭЛ"}
    url = f"{V1}/projects/{pid}/itz"
    assert client.post(url, headers=viewer, json=AR).status_code == 403
    assert client.post(url, headers=editor, json={**AR, "stage": "ЭП"}).status_code == 422
    response = client.post(url, headers=editor, json={**AR, "name": "АР проект"})
    assert response.status_code == 201, response.text
    entry, summary = response.json()["entry"], response.json()["summary"]
    assert entry["name"] == "АР проект"
    assert summary["spec_count_by_section"] == {"АР": 11}
    assert "СП РК 1.02-114-2018, табл. Е.1, п. 2 «Дверь»" in summary["sources"]
    entries = client.get(f"{V1}/projects/{pid}/ids", headers=viewer)
    assert entries.status_code == 200
    assert entry in entries.json()
    assert client.post(url, headers=editor, json=AR).json()["entry"] == entry
