"""Known answers for IFC inspection and revision-scoped domain reads."""

from pathlib import Path

import ifcopenshell
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from axiom.api import create_app
from axiom.config import Settings
from axiom.inspect import inspect_element, list_geotechnics, list_systems
from axiom.jobs import runner
from axiom.services import auth, projects, revisions
from tests.fixtures.domains import borehole, duct_system
from tests.fixtures.factory import stable_guid


def test_lists_duct_system_and_reads_port_neighbours_in_both_directions() -> None:
    ifc = duct_system()
    ducts = [stable_guid(f"Duct {i}") for i in (1, 2, 3)]
    (supply,) = list_systems(ifc)
    assert supply["name"] == "Supply air"
    assert supply["predefined_type"] == "VENTILATION"
    assert set(supply["member_global_ids"]) == set(ducts)
    for local, remote, port_name, direction in [
        (ducts[0], ducts[1], "Supply outlet", "SOURCE"),
        (ducts[1], ducts[0], "Supply inlet", "SINK"),
    ]:
        inspected = inspect_element(ifc, local)
        assert [system["global_id"] for system in inspected["systems"]] == [stable_guid("Supply air")]
        (port,) = inspected["ports"]
        assert port["global_id"] == stable_guid(port_name)
        assert port["attributes"]["FlowDirection"] == direction
        assert [item["global_id"] for item in port["connected_elements"]] == [remote]
        assert len(port["connected_ports"]) == 1
    assert inspect_element(ifc, ducts[2])["ports"] == []


def test_inspects_direct_attributes_and_related_ifc_data() -> None:
    ifc = duct_system()
    guid = stable_guid("Duct 1")
    result = inspect_element(ifc, guid)
    assert result["class"] == "IfcDuctSegment"
    element = ifc.by_guid(guid)
    assert set(result["attributes"]) == {element.attribute_name(i) for i in range(len(element))}
    assert result["attributes"]["Name"] == "Duct 1"
    assert result["type"]["global_id"] == stable_guid("Duct type")
    assert {
        (pset["source"], pset["members"][0]["attributes"]["NominalValue"]) for pset in result["psets"]
    } == {("occurrence", "Painted"), ("type", "Bare")}
    assert {(qto["source"], qto["members"][0]["attributes"]["LengthValue"]) for qto in result["qtos"]} == {
        ("occurrence", 2.5),
        ("type", 3.0),
    }

    (layer,) = result["material"]["layers"]
    assert layer["attributes"]["LayerThickness"] == 0.002
    assert layer["material"]["attributes"]["Name"] == "Steel"
    assert layer["attributes"]["Material"] == {
        "class": "IfcMaterial",
        "step_id": layer["material"]["step_id"],
    }
    (profile,) = inspect_element(ifc, stable_guid("Duct 2"))["material"]["profiles"]
    assert profile["profile"]["attributes"]["Radius"] == 0.2

    (reference,) = result["classification_refs"]
    assert reference["attributes"]["Identification"] == "D-01"
    assert reference["classification"]["attributes"]["Name"] == "Fixture classification"
    assert result["spatial_container"]["global_id"] == stable_guid("Level 01")
    assert result["aggregate_parent"]["global_id"] == stable_guid("Duct assembly")
    assembly = inspect_element(ifc, stable_guid("Duct assembly"))
    assert {child["global_id"] for child in assembly["aggregate_children"]} == {
        stable_guid(f"Duct {i}") for i in (1, 2, 3)
    }


def test_reads_borehole_strata_in_top_to_bottom_order() -> None:
    ifc = borehole()
    (well,) = list_geotechnics(ifc)
    assert well["global_id"] == stable_guid("BH-01")
    assert [
        (stratum["name"], stratum["top_level"], stratum["bottom_level"]) for stratum in well["strata"]
    ] == [("Clay", 100.0, 96.0), ("Rock", 96.0, 90.0)]
    (pset,) = well["psets"]
    assert pset["attributes"]["Name"] == "Pset_BoreholeCommon"
    assert pset["members"][0]["attributes"]["NominalValue"] == 1.5
    for name, ifc_class in [
        ("BH-01", "IfcBorehole"),
        ("Clay", "IfcGeotechnicalStratum"),
        ("Site geology", "IfcGeomodel"),
        ("Section A", "IfcGeoslice"),
    ]:
        assert inspect_element(ifc, stable_guid(name))["class"] == ifc_class


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_older_schema_has_no_geotechnics(schema: str) -> None:
    assert list_geotechnics(ifcopenshell.file(schema=schema)) == []


def test_unknown_global_id_raises_lookup_error() -> None:
    with pytest.raises(LookupError):
        inspect_element(duct_system(), stable_guid("Missing"))


def _ingest(ifc: ifcopenshell.file, path: Path, settings: Settings, model_id: int, engine: Engine) -> int:
    ifc.write(path)
    return revisions.ingest(engine, model_id, path, files_dir=settings.files_dir).revision_id


def test_revision_routes_scope_access_and_cache_results_per_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        project_id = projects.create_project(engine, "Private")
        model_id = projects.ensure_model(engine, "Private", "Domains")
        viewer = auth.create_user(engine, "viewer")
        auth.set_member(engine, project_id, viewer, "viewer")
        outsider = auth.create_user(engine, "outsider")
        viewer_headers = {"Authorization": f"Bearer {auth.issue_token(engine, viewer, max_days=90)}"}
        outsider_headers = {"Authorization": f"Bearer {auth.issue_token(engine, outsider, max_days=90)}"}
        duct_id, borehole_id = [
            _ingest(model, tmp_path / filename, settings, model_id, app.state.engine)
            for model, filename in [(duct_system(), "duct.ifc"), (borehole(), "borehole.ifc")]
        ]

        opened = []  # child runs; the API process itself must never open the upload
        real_run = runner._run

        def track_run(target: str, payload: dict, *args: object) -> tuple:
            opened.append(payload["args"][0])
            return real_run(target, payload, *args)

        def refuse(*_: object) -> None:
            raise AssertionError("IFC parsed in the API process")

        monkeypatch.setattr(runner, "_run", track_run)
        monkeypatch.setattr(ifcopenshell, "open", refuse)
        duct = f"/api/v1/revisions/{duct_id}"
        geo = f"/api/v1/revisions/{borehole_id}"
        inspect_path = f"{duct}/elements/{stable_guid('Duct 1')}/inspect"
        for path in (inspect_path, f"{duct}/systems", f"{geo}/geotechnics"):
            assert client.get(path).status_code == 401
            assert client.get(path, headers=outsider_headers).status_code == 404
        assert not opened

        assert client.get(inspect_path, headers=viewer_headers).json()["class"] == "IfcDuctSegment"
        assert client.get(f"{duct}/systems", headers=viewer_headers).json()[0]["name"] == "Supply air"
        assert client.get(f"{duct}/geotechnics", headers=viewer_headers).json() == []
        assert len(opened) == 3  # one child per distinct read
        assert client.get(f"{geo}/geotechnics", headers=viewer_headers).json()[0]["name"] == "BH-01"
        assert client.get(f"{duct}/systems", headers=viewer_headers).status_code == 200
        assert len(opened) == 4 and opened[3] != opened[0]  # the repeat was cached

        unknown = f"{duct}/elements/{stable_guid('Missing')}/inspect"
        assert client.get(unknown, headers=viewer_headers).status_code == 404
        assert client.get("/api/v1/revisions/987654/systems", headers=viewer_headers).status_code == 404
