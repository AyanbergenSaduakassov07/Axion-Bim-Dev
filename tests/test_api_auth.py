"""P18 T3 authorization checks using real tokens, membership and resource IDs."""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from axiom.api import create_app
from axiom.auth import hash_token
from axiom.config import Settings, load_settings
from axiom.copilot import tools
from axiom.copilot.agent import Answer
from axiom.repo import tables
from axiom.services import auth, edits, projects, revisions
from axiom.services import copilot as copilot_service
from tests.test_edits_service import _op

V1 = "/api/v1"
IDS = Path(__file__).resolve().parents[1] / "examples/ids/structural-basic.ids"
PUBLIC = {
    ("GET", f"{V1}/livez"),
    ("POST", f"{V1}/auth/login"),
    ("GET", f"{V1}/invites/{{code}}"),
    ("POST", f"{V1}/invites/{{code}}/accept"),
}
ROUTE_TEST_PASSWORD = "a-password-for-tests"
GLOBAL = {
    "list_projects",
    "health",
    "create_project",
    "upload_ids",
    "list_vocab_packs",
    "list_standards_packs",
    "get_itz_catalogue",
    "get_pack_loin",
    "copilot_status",
    "get_me",
    "change_password",
    "logout",
    "list_tokens",
    "create_token",
    "delete_token",
}
GLOBAL_STATUS = {"change_password": 401, "logout": 204, "delete_token": 404}
READ_DOWNLOADS = {"export_cobie": "application/zip"}
WRITE = {
    "request_analysis_run",
    "create_model",
    "set_model_section",
    "create_concept_model",
    "update_issues",
    "upload_revision",
    "add_project_ids",
    "create_project_itz",
    "set_project_standards",
    "set_required_sections",
    "set_default_ids",
    "rename_project_ids",
    "delete_project_ids",
    "request_comparison",
    "decide_identity_match",
    "request_clash_run",
    "propose_edit",
    "reject_edit",
}
APPROVE = {
    "issue_certificate",
    "set_gate_policy",
    "set_revision_stage",
    "approve_edit",
    "apply_edit",
    "undo_edit",
    "put_member",
    "delete_member",
    "create_invite",
    "list_invites",
    "delete_invite",
    "project_audit_log",
}


@dataclass(frozen=True)
class AuthCase:
    client: TestClient
    headers: dict[str, dict[str, str]]
    ids: dict[str, int | str]
    other_project_id: int
    other_revision_id: int
    users: dict[str, int]
    operation: dict


@pytest.fixture
def team(tmp_path, ifc_path):
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True, copilot_egress=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        users = {name: auth.create_user(engine, name) for name in ("owner", "editor", "viewer", "outsider")}
        headers = {
            name: {"Authorization": f"Bearer {auth.issue_token(engine, user_id, max_days=90)}"}
            for name, user_id in users.items()
        }
        model = projects.ensure_model(engine, "Private", "Structural")
        other_model = projects.ensure_model(engine, "Other", "Structural")
        project = auth.project_id_for_name(engine, "Private")
        other_project = auth.project_id_for_name(engine, "Other")
        for role in ("owner", "editor", "viewer"):
            auth.set_member(engine, project, users[role], role)
        auth.set_member(engine, other_project, users["outsider"], "owner")
        rev = revisions.ingest(engine, model, ifc_path("rev2"), files_dir=settings.files_dir).revision_id
        other_rev = revisions.ingest(
            engine, other_model, ifc_path("rev2"), files_dir=settings.files_dir
        ).revision_id
        operation = _op(engine, rev)
        action = edits.propose(engine, settings.files_dir, model, operation, proposed_by="fixture")
        with engine.begin() as conn:
            audit = conn.execute(
                tables.audit_runs.insert().values(
                    revision_id=rev, ruleset_version="1", engine_version="1", status="done", summary_json={}
                )
            ).inserted_primary_key[0]
            comparison = conn.execute(
                tables.comparisons.insert().values(
                    base_revision_id=rev, head_revision_id=rev, identity_unstable=False, summary_json={}
                )
            ).inserted_primary_key[0]
            match = conn.execute(
                tables.identity_matches.insert().values(
                    comparison_id=comparison,
                    base_global_id="base",
                    head_global_id="head",
                    ifc_class="IfcWall",
                    confidence=0.75,
                    reasons_json=["tag", "origin_near", "name"],
                )
            ).inserted_primary_key[0]
            entry = conn.execute(
                tables.project_ids.insert().values(
                    project_id=project, name="IDS", ids_hash="0" * 64, is_default=True
                )
            ).inserted_primary_key[0]
            clash_run = conn.execute(
                tables.clash_runs.insert().values(
                    project_id=project, tolerance_m=0.01, status="done", revision_ids=[rev],
                    engine="ifcopenshell-tree", duration_s=0.0,
                )
            ).inserted_primary_key[0]  # fmt: skip
        ids = {
            "project_id": project,
            "model_id": model,
            "revision_id": rev,
            "audit_id": audit,
            "audit_run_id": audit,
            "comparison_id": comparison,
            "match_id": match,
            "action_id": action.id,
            "job_id": app.state.enqueue("pipeline", {"model_id": model}),
            "entry_id": entry,
            "run_id": clash_run,
            "identity_key": "0" * 40,
            "global_id": operation.global_id,
            "code": "axi_" + "0" * 43,
            "pack_id": "kz-itz-template-buildings",
            "user_id": users["viewer"],
            "invite_id": 1,
            "id": 1,
        }
        yield AuthCase(client, headers, ids, other_project, other_rev, users, operation.model_dump())


def _request_args(name: str, team: AuthCase) -> dict[str, Any]:
    pid, rev = team.ids["project_id"], team.ids["revision_id"]
    bodies = {
        "create_model": {"name": "MEP"},
        "set_model_section": {"section": "АР"},
        "set_required_sections": {"required_sections": ["АР"]},
        "create_concept_model": {
            "name": "Concept",
            "length_m": 8,
            "width_m": 6,
            "wall_height_m": 3,
            "wall_thickness_m": 0.2,
            "slab_thickness_m": 0.15,
        },  # fmt: skip
        "create_project": {"name": "Created"},
        "update_issues": {"identity_keys": [team.ids["identity_key"]], "state": "open"},
        "set_default_ids": {"is_default": True},
        "rename_project_ids": {"name": "Renamed"},
        "create_project_itz": {"stage": "П", "sections": ["АР"], "object_type": "building"},
        "request_comparison": {"base_revision_id": rev, "head_revision_id": rev},
        "decide_identity_match": {"decision": "confirm"},
        "propose_edit": team.operation,
        "approve_edit": {"preview_digest": "0" * 64},
        "issue_certificate": {"issued_by": "Reviewer"},
        "set_gate_policy": {"min_score": 80, "block_severity": "critical", "require_ids": True},
        "set_revision_stage": {"stage": "design"},
        "project_query": {"pack": "synthetic@1.0.0", "revision_id": rev, "term": "wall"},
        "check_delivery_plan": {"plan_csv": "container,suitability,due_stage\nStructural,,\n"},
        "copilot_query": {"project_id": pid, "question": "walls?"},
        "request_clash_run": {"tolerance_m": 0.01},
        "request_analysis_run": {"beam_global_id": "0" * 22},
        "login": {"name": "owner", "password": ROUTE_TEST_PASSWORD},
        "accept_invite": {"name": "new", "password": ROUTE_TEST_PASSWORD},
        "change_password": {"current": "wrong", "new": ROUTE_TEST_PASSWORD},
        "create_token": {"label": "script"},
        "put_member": {"role": "editor"},
        "create_invite": {"role": "editor"},
    }
    if name == "upload_revision":
        return {"files": {"file": (IDS.name, IDS.read_bytes())}, "data": {"stage": "unknown"}}
    if name in {"upload_ids", "add_project_ids"}:
        return {"files": {"file": (IDS.name, IDS.read_bytes())}}
    if name == "diff_project_ids":
        return {"params": {"against": team.ids["entry_id"]}}
    return {"json": bodies[name]} if name in bodies else {}


def _api_routes(app):
    # FastAPI 0.162 stores included routers as lazy route contexts.
    for route in app.routes:
        for resolved in (
            route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else (route,)
        ):
            if resolved.path.startswith(f"{V1}/"):
                for method in resolved.methods:
                    yield method, resolved


def test_every_route_declares_and_enforces_authorization(team):
    app, covered = team.client.app, set()
    public_seen = set()
    engine, owner = app.state.engine, team.users["owner"]
    auth.set_password(engine, owner, "owner", ROUTE_TEST_PASSWORD)
    for method, route in _api_routes(app):
        name = route.endpoint.__name__
        ids = team.ids
        if route.path.startswith(f"{V1}/projects/{{id}}/"):
            ids = {**ids, "id": ids["project_id"]}
        public = (method, route.path)
        if public in PUBLIC and "{code}" in route.path:
            invite = auth.create_invite(engine, ids["project_id"], "viewer", owner)
            ids = {**ids, "code": invite["code"]}
        path = route.path.format_map(ids)
        covered.add((route.path, method.lower()))
        args = _request_args(name, team)
        response = team.client.request(method, path, **args)
        if public in PUBLIC:
            public_seen.add(public)
            assert response.status_code == 200, (method, route.path, response.text)
            continue
        assert response.status_code == 401, (method, path, response.text)
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert response.json()["error"]["code"] == "unauthenticated"
        assert route.dependencies, (method, route.path)
        headers = team.headers["outsider"]
        if name == "logout":
            token = auth.issue_token(app.state.engine, team.users["outsider"], max_days=90)
            headers = {"Authorization": f"Bearer {token}"}
        outsider = team.client.request(method, path, headers=headers, **args)
        if name in GLOBAL:
            expected = {GLOBAL_STATUS[name]} if name in GLOBAL_STATUS else {200, 201}
            assert outsider.status_code in expected, (method, path, outsider.text)
            continue
        assert outsider.status_code == 404, (method, path, outsider.text)
        if name in READ_DOWNLOADS:
            download = team.client.request(method, path, headers=team.headers["viewer"], **args)
            assert download.status_code == 200, (method, path, download.text)
            assert download.headers["content-type"] == READ_DOWNLOADS[name]
            assert download.headers["content-disposition"].startswith("attachment;")
            assert download.content.startswith(b"PK")
        for role in ("viewer", "editor") if name in APPROVE else ("viewer",) if name in WRITE else ():
            denied = team.client.request(method, path, headers=team.headers[role], **args)
            assert denied.status_code == 403, (method, path, denied.text)
            assert denied.json()["error"]["code"] == "forbidden"
    assert public_seen == PUBLIC
    assert READ_DOWNLOADS.keys() <= {route.endpoint.__name__ for _, route in _api_routes(app)}
    assert covered == {
        (path, method) for path, methods in app.openapi()["paths"].items() for method in methods
    }


def test_cobie_requires_an_audited_revision(team: AuthCase) -> None:
    response = team.client.get(
        f"{V1}/revisions/{team.other_revision_id}/cobie", headers=team.headers["outsider"]
    )
    assert response.status_code == 404
    assert "has no audit" in response.json()["error"]["message"]


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.1", "team.example", "*"])
def test_auth_off_refuses_non_loopback_settings(tmp_path, host):
    settings = Settings(tmp_path, "sqlite://", allowed_hosts=("localhost", host))
    with pytest.raises(ValueError, match="AXIOM_AUTH"):
        create_app(settings, run_jobs=False)
    create_app(replace(settings, auth=True), run_jobs=False)


def test_auth_settings_from_environment(monkeypatch):
    monkeypatch.setenv("AXIOM_AUTH", "on")
    monkeypatch.setenv("AXIOM_PROJECT_QUOTA_MB", "123")
    settings = load_settings()
    assert settings.auth and settings.project_quota_mb == 123


def test_projects_are_filtered_and_creator_is_owner(team):
    client, headers = team.client, team.headers["outsider"]
    before = client.get(f"{V1}/projects", headers=headers)
    assert [p["id"] for p in before.json()] == [team.other_project_id]
    for role in ("owner", "editor", "viewer"):
        roles = {p["id"]: p["role"] for p in client.get(f"{V1}/projects", headers=team.headers[role]).json()}
        assert roles[team.ids["project_id"]] == role
    created = client.post(f"{V1}/projects", headers=headers, json={"name": "New project"})
    assert created.status_code == 201
    project_id = created.json()["id"]
    policy = {"min_score": 80, "block_severity": "critical", "require_ids": True}
    path = f"{V1}/projects/{project_id}/gate-policy"
    assert client.put(path, headers=headers, json=policy).status_code == 200
    assert client.get(path, headers=team.headers["owner"]).status_code == 404


def test_missing_invalid_malformed_and_revoked_credentials(team):
    client, engine = team.client, team.client.app.state.engine
    token = auth.issue_token(engine, team.users["owner"], max_days=90)
    with engine.connect() as conn:
        tokens = tables.api_tokens.c
        token_id = conn.execute(
            select(tokens.id).where(tokens.token_sha256 == hash_token(token))
        ).scalar_one()
    auth.revoke_token(engine, token_id)
    for value in ("", "Basic unused", "Bearer invalid", f"Bearer {token}"):
        response = client.get(f"{V1}/projects", headers={"Authorization": value})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    bad_json = client.post(f"{V1}/projects", content="{", headers={"Content-Type": "application/json"})
    assert bad_json.status_code == 401
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/redoc").status_code == 404


def test_audit_records_one_row_per_write_or_denial(team):
    client, engine = team.client, team.client.app.state.engine
    path = f"{V1}/projects/{team.ids['project_id']}/models"
    client.get(path, headers=team.headers["viewer"])
    client.get(path)
    client.post(path, headers=team.headers["viewer"], json={"name": "Denied"})
    client.post(path, headers=team.headers["editor"], json={"name": "Accepted"})
    client.post(path, headers=team.headers["outsider"], json={"name": "Hidden"})
    rows = list(reversed(auth.list_audit_log(engine)))
    assert [(r["method"], r["status"]) for r in rows] == [
        ("GET", 401),
        ("POST", 403),
        ("POST", 201),
        ("POST", 404),
    ]
    assert all(r["path"] == path for r in rows)
    assert [r["user_id"] for r in rows] == [None, *(team.users[r] for r in ("viewer", "editor", "outsider"))]
    assert rows[1]["action"] == "write" and rows[1]["project_id"] == team.ids["project_id"]


def test_identity_match_decisions_are_scoped_persisted_and_audited(team):
    client, engine = team.client, team.client.app.state.engine
    comparison_id, match_id = team.ids["comparison_id"], team.ids["match_id"]
    path = f"{V1}/comparisons/{comparison_id}/matches"
    editor, viewer = team.headers["editor"], team.headers["viewer"]
    response = client.get(path, headers=viewer)
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": match_id,
            "base_global_id": "base",
            "head_global_id": "head",
            "ifc_class": "IfcWall",
            "confidence": 0.75,
            "reasons": ["tag", "origin_near", "name"],
            "status": "suggested",
            "decided_at": None,
        }
    ]
    with engine.begin() as conn:
        another = conn.execute(
            tables.comparisons.insert().values(
                base_revision_id=team.ids["revision_id"],
                head_revision_id=team.ids["revision_id"],
                identity_unstable=False,
                summary_json={},
            )
        ).inserted_primary_key[0]

    other_path = f"{V1}/comparisons/{another}/matches/{match_id}"
    match_path = f"{path}/{match_id}"
    assert client.post(other_path, headers=editor, json={"decision": "confirm"}).status_code == 404
    assert client.post(match_path, headers=viewer, json={"decision": "reject"}).status_code == 403
    assert client.post(match_path, headers=editor, json={"decision": "unknown"}).status_code == 422
    rejected = client.post(match_path, headers=editor, json={"decision": "reject"})
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert client.get(path, headers=viewer).json() == [rejected.json()]
    with engine.connect() as conn:
        row = conn.execute(
            select(tables.identity_matches).where(tables.identity_matches.c.id == match_id)
        ).one()
    assert row.decided_by == team.users["editor"] and row.decided_at is not None
    records = [r for r in auth.list_audit_log(engine) if r["path"] == match_path and r["status"] == 200]
    assert len(records) == 1 and records[0]["action"] == "write"
    assert records[0]["user_id"] == team.users["editor"]


def test_secondary_revision_cannot_cross_project_boundary(team):
    client, headers = team.client, team.headers["editor"]
    rev = team.ids["revision_id"]
    comparison = {"base_revision_id": team.other_revision_id, "head_revision_id": rev}
    assert client.post(f"{V1}/comparisons", headers=headers, json=comparison).status_code == 404
    assert (
        client.get(
            f"{V1}/revisions/{rev}/quantities", headers=headers, params={"against": team.other_revision_id}
        ).status_code
        == 404
    )


def test_jobs_resolve_pipeline_comparison_and_clash_project(team):
    client = team.client
    rev = team.ids["revision_id"]
    result = client.post(
        f"{V1}/comparisons",
        headers=team.headers["editor"],
        json={"base_revision_id": rev, "head_revision_id": rev},
    )
    assert result.status_code == 202
    clash_job = client.post(
        f"{V1}/projects/{team.ids['project_id']}/clash-runs", headers=team.headers["editor"], json={}
    )
    assert clash_job.status_code == 202
    for job_id in (team.ids["job_id"], result.json()["job_id"], clash_job.json()["job_id"]):
        path = f"{V1}/jobs/{job_id}"
        assert client.get(path, headers=team.headers["viewer"]).status_code == 200
        assert client.get(path, headers=team.headers["outsider"]).status_code == 404


def test_authenticated_revision_file_is_not_cached(team):
    response = team.client.get(
        f"{V1}/revisions/{team.ids['revision_id']}/file", headers=team.headers["viewer"]
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_edit_proposal_and_approval_record_the_actor(team):
    client = team.client
    proposal = client.post(
        f"{V1}/models/{team.ids['model_id']}/edits", headers=team.headers["editor"], json=team.operation
    )
    assert proposal.status_code == 201
    action = proposal.json()
    path = f"{V1}/edits/{action['id']}"
    assert action["proposed_by"] == "editor"
    approved = client.post(
        f"{path}/approve", headers=team.headers["owner"], json={"preview_digest": action["preview_digest"]}
    )
    assert approved.status_code == 200
    assert approved.json()["approved_by"] == "owner"
    assert client.get(path, headers=team.headers["viewer"]).json()["approved_by"] == "owner"


def test_copilot_tools_receive_role_user_and_project_scope(team, monkeypatch):
    def ask(_client, scope, question, **kwargs):
        with pytest.raises(tools.ToolError, match="not found in this project"):
            tools.run_tool(scope, "mhi", {"revision_id": team.other_revision_id})
        if question == "viewer":
            with pytest.raises(tools.ToolError, match="editor"):
                tools.run_tool(scope, "propose_edit", {})
        else:
            proposal = tools.run_tool(
                scope, "propose_edit", team.operation | {"model_id": team.ids["model_id"]}
            )
            assert edits.get(scope.engine, proposal["action_id"]).proposed_by == "editor"
        return Answer("ok", (), (), (), "end_turn")

    monkeypatch.setattr(copilot_service, "available", lambda: True)
    monkeypatch.setattr(copilot_service, "_client", object)
    monkeypatch.setattr(copilot_service.agent, "ask", ask)
    for role in ("viewer", "editor"):
        response = team.client.post(
            f"{V1}/copilot/query",
            headers=team.headers[role],
            json={"project_id": team.ids["project_id"], "question": role, "consent": True},
        )
        assert response.status_code == 200, response.text
