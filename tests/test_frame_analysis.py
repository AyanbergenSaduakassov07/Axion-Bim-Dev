"""Known answers for the frame aid and its project-scoped endpoint."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from ifcopenshell.api import group, structural, unit

from axiom import frame_analysis as solver
from axiom.api import create_app
from axiom.beam_analysis import Load, solve_beam
from axiom.config import Settings
from axiom.services import auth, frame, projects, revisions
from tests.fixtures.domains import _reference_topology, structural_portal
from tests.fixtures.factory import stable_guid

L, E, A, INERTIA = 6.0, 200e9, 0.02, 8e-5
W, P = 12000.0, 15000.0
NODES = [solver.FrameNode(1, 0.0, 0.0), solver.FrameNode(2, L, 0.0)]
BEAM = [solver.FrameMember(1, 1, 2, E, A, INERTIA)]
FIXED = solver.FrameSupport(1, True, True, True)
PIN = solver.FrameSupport(1, True, True, False)
ROLLER = solver.FrameSupport(2, False, True, False)
UDL = solver.MemberLoad(1, -W)
PROPS = {"e_pa": E, "a_m2": A, "i_m4": INERTIA}


def known(value: float):
    return pytest.approx(value, rel=1e-6, abs=1e-9)


def test_simple_beam_matches_closed_form_with_one_element() -> None:
    result = solver.solve_frame(NODES, BEAM, [PIN, ROLLER], [UDL])
    beam = solve_beam(L, E, INERTIA, "pin", "roller", [Load(W, 1.0)])
    member = result.member_forces[1]
    assert result.method_version == "frame2d-v1"
    assert result.reactions[1].fy_n == known(W * L / 2)
    assert result.reactions[2].fy_n == known(W * L / 2)
    assert member.max_m_nm == known(W * L**2 / 8)
    assert member.max_transverse_displacement_m == known(5 * W * L**4 / (384 * E * INERTIA))
    assert member.max_m_nm == known(beam.max_moment_nm)
    assert member.max_transverse_displacement_m == known(beam.max_deflection_m)
    assert member.max_v_n == known(W * L / 2)
    assert member.max_n_n == known(0)


def test_cantilever_tip_load() -> None:
    result = solver.solve_frame(NODES, BEAM, [FIXED], [solver.NodalLoad(2, fy_n=-P)])
    assert result.reactions[1].mz_nm == known(P * L)
    assert result.member_forces[1].start.m_nm == known(P * L)
    assert result.member_forces[1].end.m_nm == known(0)
    assert result.displacements[2].uy_m == known(-P * L**3 / (3 * E * INERTIA))
    assert result.member_forces[1].max_transverse_displacement_m == known(P * L**3 / (3 * E * INERTIA))


def test_propped_cantilever() -> None:
    result = solver.solve_frame(NODES, BEAM, [FIXED, ROLLER], [UDL])
    assert result.reactions[2].fy_n == known(3 * W * L / 8)
    assert result.member_forces[1].max_m_nm == known(W * L**2 / 8)


def test_fixed_fixed_udl_retains_member_forces_and_deflection() -> None:
    result = solver.solve_frame(NODES, BEAM, [FIXED, solver.FrameSupport(2, True, True, True)], [UDL])
    member = result.member_forces[1]
    assert member.start.m_nm == known(W * L**2 / 12)
    assert member.end.m_nm == known(-W * L**2 / 12)
    assert member.max_transverse_displacement_m == known(W * L**4 / (384 * E * INERTIA))


def test_lateral_portal_balances_forces_and_moments() -> None:
    height, tip_moment = 3.0, 7000.0
    nodes = [
        solver.FrameNode(i, x, y)
        for i, (x, y) in enumerate([(0.0, 0.0), (0.0, height), (L, height), (L, 0.0)], start=1)
    ]
    members = [solver.FrameMember(i, i, i + 1, E, A, INERTIA) for i in range(1, 4)]
    result = solver.solve_frame(
        nodes,
        members,
        [FIXED, solver.FrameSupport(4, True, True, True)],
        [solver.NodalLoad(2, fx_n=P, mz_nm=tip_moment)],
    )
    left, right = result.reactions[1], result.reactions[4]
    assert left.fx_n + right.fx_n == known(-P)
    assert left.fy_n + right.fy_n == known(0)
    assert left.mz_nm + right.mz_nm + L * right.fy_n == known(P * height - tip_moment)
    assert result.member_forces[1].max_n_n == known(abs(left.fy_n))


@pytest.mark.parametrize("supports", [[], [PIN]])
def test_refuses_mechanisms(supports: list[solver.FrameSupport]) -> None:
    with pytest.raises(solver.FrameInputError, match="mechanism"):
        solver.solve_frame(NODES, BEAM, supports, [UDL])


def test_ifc_known_answer_and_nonplanar_refusal() -> None:
    ifc = structural_portal()
    model = ifc.by_guid(stable_guid("Portal analysis"))
    knee = ifc.by_guid(stable_guid("Knee"))
    action = ifc.by_type("IfcStructuralPointAction")[0]
    (assignment,) = action.AssignedToStructuralItem
    data = frame.FrameIfcIn(
        revision_id=1,
        model_step_id=model.id(),
        member_properties=[
            frame.FrameMemberProperties(member_id=m.id(), **PROPS)
            for m in ifc.by_type("IfcStructuralCurveMember")
        ],
    )
    with pytest.raises(solver.FrameInputError, match="point load must target a node"):
        frame.solve_ifc(ifc, data)

    assignment.RelatingElement = knee
    result = frame.solve_ifc(ifc, data)
    assert sum(r.fy_n for r in result.reactions.values()) == known(10000)
    assert result.plane is not None and result.plane.y_axis == known([0, 0, 1])
    assert result.element_global_ids == [stable_guid("Physical beam")]

    far = ifc.create_entity("IfcStructuralPointConnection")
    point = ifc.create_entity("IfcCartesianPoint", (2.0, 1.0, 1.0))
    vertex = ifc.create_entity("IfcVertexPoint", point)
    reference = knee.Representation.Representations[0].ContextOfItems
    _reference_topology(ifc, far, vertex, reference, "Vertex")
    far.ObjectPlacement = model.SharedPlacement
    group.assign_group(ifc, products=[far], group=model)
    with pytest.raises(solver.FrameInputError, match="3D model: plane solver not applicable"):
        frame.solve_ifc(ifc, data)


def test_ifc_member_udl_and_explicit_combination() -> None:
    ifc = structural_portal()
    model = ifc.by_guid(stable_guid("Portal analysis"))
    case = ifc.by_guid(stable_guid("LC1 Dead"))
    combination = ifc.by_guid(stable_guid("ULS 1.35·LC1"))
    beam = ifc.by_guid(stable_guid("Portal beam"))
    beam.Axis.DirectionRatios = (0.0, -1.0, 0.0)
    point_action = ifc.by_type("IfcStructuralPointAction")[0]
    (assignment,) = point_action.AssignedToStructuralItem
    assignment.RelatingElement = ifc.by_guid(stable_guid("Knee"))
    metre = next(u for u in ifc.by_type("IfcSIUnit") if u.UnitType == "LENGTHUNIT")
    force = next(u for u in ifc.by_type("IfcSIUnit") if u.UnitType == "FORCEUNIT")
    line_unit = unit.add_derived_unit(
        ifc, unit_type="LINEARFORCEUNIT", userdefinedtype=None, attributes={force: 1, metre: -1}
    )
    unit.assign_unit(ifc, units=[line_unit])
    load = ifc.create_entity("IfcStructuralLoadLinearForce", LinearForceY=-10.0)
    action = structural.add_structural_activity(
        ifc,
        applied_load=load,
        structural_member=beam,
        ifc_class="IfcStructuralLinearAction",
        global_or_local="LOCAL_COORDS",
        predefined_type="CONST",
    )
    action.ProjectedOrTrue = "TRUE_LENGTH"
    group.assign_group(ifc, products=[action], group=case)
    request = frame.FrameIfcIn(
        revision_id=1,
        model_step_id=model.id(),
        member_properties=[
            frame.FrameMemberProperties(member_id=m.id(), **PROPS)
            for m in ifc.by_type("IfcStructuralCurveMember")
        ],
    )
    result = frame.solve_ifc(ifc, request)
    assert sum(r.fy_n for r in result.reactions.values()) == known(10000 + 10000 * 4)
    combined_request = request.model_copy(update={"load_group_step_id": combination.id()})
    with pytest.raises(solver.FrameInputError, match="missing coefficient"):
        frame.solve_ifc(ifc, combined_request)
    combination.Coefficient = 1.0
    combined = frame.solve_ifc(ifc, combined_request)
    assert sum(r.fy_n for r in combined.reactions.values()) == known(1.35 * (10000 + 10000 * 4))
    replacement = frame.solve_ifc(
        ifc,
        request.model_copy(
            update={
                "loads": [solver.NodalLoad(ifc.by_guid(stable_guid("Knee")).id(), fy_n=-3000)],
            }
        ),
    )
    assert sum(r.fy_n for r in replacement.reactions.values()) == known(3000)

    group.unassign_group(ifc, products=[action], group=case)
    subgroup = ifc.create_entity("IfcStructuralLoadGroup", PredefinedType="LOAD_GROUP", Coefficient=0.5)
    group.assign_group(ifc, products=[action], group=subgroup)
    group.assign_group(ifc, products=[subgroup], group=case)
    by_case = frame.solve_ifc(ifc, request)
    assert sum(r.fy_n for r in by_case.reactions.values()) == known(10000 + 0.5 * 10000 * 4)


def test_frame_api_scopes_source_revision_and_does_not_save(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        project = projects.create_project(engine, "Frame")
        own_model = projects.ensure_model(engine, "Frame", "Frame structure")
        other_model = projects.ensure_model(engine, "Other", "Other structure")
        user = auth.create_user(engine, "frame-user")
        auth.set_member(engine, project, user, "viewer")
        headers = {"Authorization": f"Bearer {auth.issue_token(engine, user, max_days=90)}"}
        source = tmp_path / "frame.ifc"
        ifc = structural_portal()
        ifc.write(source)
        own_revision = revisions.ingest(engine, own_model, source, files_dir=settings.files_dir)
        other_revision = revisions.ingest(engine, other_model, source, files_dir=settings.files_dir)
        path = f"/api/v1/projects/{project}/frame-analysis"
        body = {
            "nodes": [{"id": 1, "x_m": 0, "y_m": 0}, {"id": 2, "x_m": L, "y_m": 0}],
            "members": [{"id": 1, "start_node": 1, "end_node": 2, **PROPS}],
            "supports": [{"node_id": 1, "fix_x": True, "fix_y": True, "fix_rz": True}],
            "loads": [{"node_id": 2, "fy_n": -P}],
        }
        assert client.post(path, json=body).status_code == 401
        response = client.post(path, json=body, headers=headers)
        assert response.status_code == 200, response.text
        assert response.headers["Cache-Control"] == "no-store"
        result = response.json()
        assert result["member_forces"]["1"]["max_m_nm"] == known(P * L)
        assert result["warning"] == solver.WARNING
        assert client.get(path.replace("frame-analysis", "calculations"), headers=headers).json() == []
        assert client.post(path, json={**body, "supports": []}, headers=headers).status_code == 422
        imported = {
            "revision_id": own_revision.revision_id,
            "model_step_id": ifc.by_guid(stable_guid("Portal analysis")).id(),
            "member_properties": [
                {"member_id": member.id(), **PROPS} for member in ifc.by_type("IfcStructuralCurveMember")
            ],
            "loads": [{"node_id": ifc.by_guid(stable_guid("Knee")).id(), "fy_n": -P}],
        }
        response = client.post(path, json=imported, headers=headers)
        assert response.status_code == 200, response.text
        assert sum(r["fy_n"] for r in response.json()["reactions"].values()) == known(P)
        assert (
            client.post(
                path, json=imported | {"revision_id": other_revision.revision_id}, headers=headers
            ).status_code
            == 404
        )


def test_chord_deflection_excludes_sway_and_matches_simple_span() -> None:
    e, i, length, h, w = 210e9, 8.0e-5, 6.0, 4.0, -10e3
    nodes = [
        solver.FrameNode(1, 0.0, 0.0),
        solver.FrameNode(2, 0.0, h),
        solver.FrameNode(3, length, h),
        solver.FrameNode(4, length, 0.0),
    ]
    members = [
        solver.FrameMember(1, 1, 2, e, 1.0, i),
        solver.FrameMember(2, 2, 3, e, 1.0, i),
        solver.FrameMember(3, 4, 3, e, 1.0, i),
    ]
    fixed = [solver.FrameSupport(1, True, True, True), solver.FrameSupport(4, True, True, True)]
    sway = solver.solve_frame(nodes, members, fixed, [solver.NodalLoad(2, fx_n=50e3)])
    # The column top sways ~11 mm; measured from its chord the column bends far less.
    column = sway.member_forces[1]
    assert column.max_transverse_displacement_m > 0.01
    assert column.max_chord_deflection_m < 0.2 * column.max_transverse_displacement_m
    beam = solver.solve_frame(
        [solver.FrameNode(1, 0.0, 0.0), solver.FrameNode(2, length, 0.0)],
        [solver.FrameMember(1, 1, 2, e, 1.0, i)],
        [solver.FrameSupport(1, True, True), solver.FrameSupport(2, False, True)],
        [solver.MemberLoad(1, w)],
    )
    assert beam.member_forces[1].max_chord_deflection_m == pytest.approx(
        5 * abs(w) * length**4 / (384 * e * i)
    )


def test_portal_moments_match_closed_form() -> None:
    # Fixed-base portal, k = (Ib/L)/(Ic/h) = 1: base = Ph/2·(3k+1)/(6k+1), top = Ph/2·3k/(6k+1).
    e, ic, length, h, p = 210e9, 8.0e-5, 6.0, 4.0, 50e3
    nodes = [
        solver.FrameNode(1, 0.0, 0.0),
        solver.FrameNode(2, 0.0, h),
        solver.FrameNode(3, length, h),
        solver.FrameNode(4, length, 0.0),
    ]
    members = [
        solver.FrameMember(1, 1, 2, e, 1e3, ic),
        solver.FrameMember(2, 2, 3, e, 1e3, ic * length / h),
        solver.FrameMember(3, 4, 3, e, 1e3, ic),
    ]
    fixed = [solver.FrameSupport(1, True, True, True), solver.FrameSupport(4, True, True, True)]
    result = solver.solve_frame(nodes, members, fixed, [solver.NodalLoad(2, fx_n=p)])
    assert abs(result.reactions[1].mz_nm) == pytest.approx(p * h / 2 * 4 / 7, rel=1e-4)
    assert abs(result.member_forces[1].end.m_nm) == pytest.approx(p * h / 2 * 3 / 7, rel=1e-4)
