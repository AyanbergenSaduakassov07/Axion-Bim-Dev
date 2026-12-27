"""Known answers for structural analysis IFC reads and revision access."""

from pathlib import Path

import ifcopenshell
import pytest
from fastapi.testclient import TestClient
from ifcopenshell.api import group, structural

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs import runner
from axiom.services import auth, projects, revisions
from axiom.structural import read_analysis
from tests.fixtures.domains import structural_portal
from tests.fixtures.factory import stable_guid


def test_reads_portal_geometry_supports_load_and_result() -> None:
    ifc = structural_portal()
    (model,) = read_analysis(ifc)["models"]
    assert model["name"] == "Portal analysis"
    assert model["predefined_type"] == "IN_PLANE_LOADING_2D"
    assert model["orientation"] == {
        "origin": [0.0, 0.0, 0.0],
        "axis": [0.0, -1.0, 0.0],
        "ref_direction": [1.0, 0.0, 0.0],
    }
    leg, beam = model["members"]
    assert leg["name"] == "Portal leg"
    assert leg["physical_element"] is None
    assert beam["step_id"] == ifc.by_guid(stable_guid("Portal beam")).id()
    assert beam["end_nodes"] == [[0.0, 0.0, 3.0], [4.0, 0.0, 3.0]]
    assert beam["length"] == {"value": 4.0, "unit": "m"}
    assert beam["physical_element"]["global_id"] == stable_guid("Physical beam")
    assert beam["profile"][0]["attributes"]["ProfileName"] == "CHS"
    assert beam["material"]["profiles"][0]["material"]["attributes"]["Name"] == "Steel"
    supports = [node for node in model["connections"] if node["boundary_conditions"] is not None]
    assert [node["coordinates"] for node in supports] == [[0.0, 0.0, 0.0], [4.0, 0.0, 3.0]]
    fixed = {
        f"{kind}Stiffness{axis}": {"value": True, "unit": None}
        for kind in ("Translational", "Rotational")
        for axis in "XYZ"
    }
    assert all(node["boundary_conditions"] == fixed for node in supports)

    case, combination = model["load_groups"]
    assert (
        case["name"],
        case["predefined_type"],
        case["action_type"],
        case["action_source"],
        case["coefficient"],
    ) == ("LC1 Dead", "LOAD_CASE", "PERMANENT_G", "DEAD_LOAD_G", 1.0)
    assert combination["name"] == "ULS 1.35·LC1"
    (factor,) = combination["cases"]
    assert factor["case"]["global_id"] == stable_guid("LC1 Dead")
    assert factor["factor"] == 1.35
    (load,) = model["loads"]
    assert load["class"] == "IfcStructuralPointAction"
    assert load["target"]["global_id"] == stable_guid("Portal beam")
    assert load["load_group"]["global_id"] == stable_guid("LC1 Dead")
    assert load["applied_load"]["components"]["ForceZ"] == {"value": -10.0, "unit": "kN"}
    assert load["applied_load"]["components"]["ForceX"]["value"] is None
    (result,) = model["results"]
    assert result["load_group"]["global_id"] == stable_guid("LC1 Dead")
    (reaction,) = result["reactions"]
    assert reaction["class"] == "IfcStructuralPointReaction"
    assert reaction["target"]["global_id"] == stable_guid("Tip")
    assert reaction["applied_load"]["components"] == {
        "ForceX": {"value": -2.5, "unit": "kN"},
        "ForceY": {"value": 0.0, "unit": "kN"},
        "ForceZ": {"value": 6.25, "unit": "kN"},
        "MomentX": {"value": None, "unit": "kN.m"},
        "MomentY": {"value": 3.75, "unit": "kN.m"},
        "MomentZ": {"value": None, "unit": "kN.m"},
    }


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3"])
def test_empty_file_has_no_analysis_models(schema: str) -> None:
    assert read_analysis(ifcopenshell.file(schema=schema)) == {"models": []}


def test_partial_data_and_surface_member_are_preserved() -> None:
    ifc = ifcopenshell.file(schema="IFC4")
    analysis = ifc.create_entity("IfcStructuralAnalysisModel")
    slab = ifc.create_entity("IfcStructuralSurfaceMember")
    connection = ifc.create_entity("IfcStructuralPointConnection")
    spring = ifc.create_entity("IfcLinearStiffnessMeasure", 125.0)
    connection.AppliedCondition = ifc.create_entity(
        "IfcBoundaryNodeCondition", TranslationalStiffnessX=spring
    )
    structural.assign_structural_analysis_model(
        ifc, products=[slab, connection], structural_analysis_model=analysis
    )
    load = ifc.create_entity("IfcStructuralLoadLinearForce", LinearForceY=2.5)
    structural.add_structural_activity(
        ifc, applied_load=load, structural_member=slab, ifc_class="IfcStructuralCurveAction"
    )
    (model,) = read_analysis(ifc)["models"]
    assert model["name"] is None and model["orientation"] is None
    (member,) = model["members"]
    assert member["class"] == "IfcStructuralSurfaceMember"
    assert all(
        member[key] is None for key in ("end_nodes", "length", "profile", "material", "physical_element")
    )
    (node,) = model["connections"]
    assert node["coordinates"] is None
    assert node["boundary_conditions"]["TranslationalStiffnessX"] == {"value": 125.0, "unit": None}
    assert node["boundary_conditions"]["RotationalStiffnessX"]["value"] is None
    (action,) = model["loads"]
    assert action["load_group"] is None
    assert action["applied_load"]["components"]["LinearForceY"] == {"value": 2.5, "unit": None}


def test_reads_nested_case_and_curve_reactions_in_their_own_model() -> None:
    ifc = structural_portal()
    analysis = ifc.by_guid(stable_guid("Portal analysis"))
    case = ifc.by_guid(stable_guid("LC1 Dead"))
    combination = ifc.by_guid(stable_guid("ULS 1.35·LC1"))
    analysis.LoadedBy = [combination]
    ifc.create_entity("IfcStructuralAnalysisModel", Name="Unrelated")
    beam = ifc.by_guid(stable_guid("Portal beam"))
    station_loads = [
        ifc.create_entity("IfcStructuralLoadSingleForce", MomentY=value) for value in (1.25, -2.5)
    ]
    configuration = ifc.create_entity(
        "IfcStructuralLoadConfiguration", Values=station_loads, Locations=[[0.0], [4.0]]
    )
    reaction = structural.add_structural_activity(
        ifc,
        applied_load=configuration,
        structural_member=beam,
        ifc_class="IfcStructuralCurveReaction",
        predefined_type="DISCRETE",
        global_or_local="LOCAL_COORDS",
    )
    (result,) = analysis.HasResults
    result.ResultForLoadGroup = combination
    group.assign_group(ifc, products=[reaction], group=result)
    model, unrelated = read_analysis(ifc)["models"]
    assert unrelated["members"] == unrelated["loads"] == unrelated["results"] == []
    assert [item["name"] for item in model["load_groups"]] == [case.Name, combination.Name]
    assert len(model["loads"]) == 1
    _, curve = model["results"][0]["reactions"]
    assert curve["target"]["global_id"] == stable_guid("Portal beam")
    assert curve["global_or_local"] == "LOCAL_COORDS"
    applied = curve["applied_load"]
    assert applied["locations"] == [[0.0], [4.0]]
    assert applied["location_unit"] == "m"
    assert [value["components"]["MomentY"]["value"] for value in applied["values"]] == [1.25, -2.5]


def test_reads_explicit_length_only_and_keeps_missing_endpoint() -> None:
    ifc = structural_portal()
    beam = ifc.by_guid(stable_guid("Portal beam"))
    (definition,) = beam.IsDefinedBy
    ifc.remove(definition)
    (representation,) = beam.Representation.Representations
    (edge,) = representation.Items
    ifc.remove(edge.EdgeStart)

    _, read_beam = read_analysis(ifc)["models"][0]["members"]
    assert read_beam["end_nodes"] == [None, [4.0, 0.0, 3.0]]
    assert read_beam["length"] is None


def test_structural_route_and_inspector_share_revision_auth_and_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        project_id = projects.create_project(engine, "Private")
        model_id = projects.ensure_model(engine, "Private", "Portal")
        viewer = auth.create_user(engine, "viewer")
        auth.set_member(engine, project_id, viewer, "viewer")
        outsider = auth.create_user(engine, "outsider")
        viewer_headers = {"Authorization": f"Bearer {auth.issue_token(engine, viewer, max_days=90)}"}
        outsider_headers = {"Authorization": f"Bearer {auth.issue_token(engine, outsider, max_days=90)}"}
        source = tmp_path / "portal.ifc"
        ifc = structural_portal()
        member = ifc.by_guid(stable_guid("Portal beam"))
        second_beam = ifc.create_entity("IfcBeam", GlobalId=stable_guid("Second beam"), Name="Second beam")
        structural.assign_product(ifc, relating_product=member, related_object=second_beam)
        ifc.write(source)
        revision = revisions.ingest(engine, model_id, source, files_dir=settings.files_dir)
        prefix = f"/api/v1/revisions/{revision.revision_id}"
        structural_path = f"{prefix}/structural"
        inspect_paths = [
            f"{prefix}/elements/{stable_guid(name)}/inspect" for name in ("Physical beam", "Second beam")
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
        for route in (structural_path, *inspect_paths):
            assert client.get(route).status_code == 401
            assert client.get(route, headers=outsider_headers).status_code == 404
        assert not opened
        response = client.get(structural_path, headers=viewer_headers)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["models"][0]["name"] == "Portal analysis"
        for path in inspect_paths:
            inspection = client.get(path, headers=viewer_headers)
            assert inspection.status_code == 200
            (linked,) = inspection.json()["structural"]
            assert linked["name"] == "Portal beam"
            assert linked["physical_element"]["global_id"] == path.split("/")[-2]
            (reaction,) = linked["reactions"]
            assert reaction["target"]["global_id"] == stable_guid("Tip")
            assert reaction["result_group"]["name"] == "LC1 results"
            assert reaction["load_group"]["global_id"] == stable_guid("LC1 Dead")
            assert reaction["applied_load"]["components"]["ForceZ"]["value"] == 6.25
        assert len(opened) == 3  # one child per distinct read
        assert client.get("/api/v1/revisions/987654/structural", headers=viewer_headers).status_code == 404
