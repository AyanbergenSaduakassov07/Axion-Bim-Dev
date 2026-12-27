"""Known answers for the project calculation register (P24/T2)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import audits, auth, projects, revisions
from tests.fixtures.factory import stable_guid

API = "/api/v1"
B1 = stable_guid("B1")
CALC = {
    "title": "Beam B1",
    "discipline": "structural",
    "method": "Lira-SAPR 2024 frame model",
    "element_global_ids": [B1],
    "results_json": [{"name": "Bending moment", "value": 25.5, "unit": "kN·m"}],
}


@dataclass(frozen=True)
class Register:
    client: TestClient
    project_id: int
    model_id: int
    users: dict[str, int]
    headers: dict[str, dict[str, str]]

    @property
    def path(self) -> str:
        return f"{API}/projects/{self.project_id}/calculations"

    def create(self, **fields: object) -> dict:
        response = self.client.post(self.path, json=CALC | fields, headers=self.headers["owner"])
        assert response.status_code == 201, response.text
        return response.json()

    def add_owner(self, name: str) -> None:
        engine = self.client.app.state.engine
        self.users[name] = auth.create_user(engine, name)
        token = auth.issue_token(engine, self.users[name], max_days=90)
        self.headers[name] = {"Authorization": f"Bearer {token}"}
        auth.set_member(engine, self.project_id, self.users[name], "owner")

    def patch(self, calc_id: int, actor: str, **fields: object):
        return self.client.patch(f"{self.path}/{calc_id}", json=fields, headers=self.headers[actor])


@pytest.fixture
def register(tmp_path: Path) -> Iterator[Register]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        model_id = projects.ensure_model(engine, "Private", "Structure")
        project_id = auth.project_id_for_name(engine, "Private")
        assert project_id is not None
        users, headers = {}, {}
        for role in ("owner", "editor", "viewer", "outsider"):
            users[role] = auth.create_user(engine, role)
            headers[role] = {"Authorization": f"Bearer {auth.issue_token(engine, users[role], max_days=90)}"}
            if role != "outsider":
                auth.set_member(engine, project_id, users[role], role)
        yield Register(client, project_id, model_id, users, headers)


def test_calculation_crud_preserves_results_and_derives_clause_source(register: Register) -> None:
    calc = register.create(clause="   ")
    assert {key: calc[key] for key in CALC} == CALC
    assert (calc["status"], calc["clause"], calc["clause_source"]) == ("draft", "", "pending_source")
    assert (calc["created_by"], calc["checked_by"], calc["approved_by"]) == (
        register.users["owner"], None, None
    )  # fmt: skip
    reader, owner = register.headers["viewer"], register.headers["owner"]
    item = f"{register.path}/{calc['id']}"
    assert register.client.get(item, headers=reader).json() == calc
    assert register.client.get(register.path, headers=reader).json() == [calc]

    updated = register.patch(calc["id"], "owner", clause="Engineer reference, § 5.2")
    assert updated.status_code == 200, updated.text
    assert updated.json()["clause"] == "Engineer reference, § 5.2"
    assert updated.json()["clause_source"] == "engineer_entered"
    assert register.patch(calc["id"], "owner", clause="").json()["clause_source"] == "pending_source"
    assert register.client.delete(item, headers=owner).status_code == 204
    assert register.client.get(item, headers=reader).status_code == 404
    assert register.client.get(register.path, headers=reader).json() == []


def test_review_transitions_require_distinct_checker_and_reset_on_edit(register: Register) -> None:
    cid = register.create()["id"]
    assert register.patch(cid, "owner", status="approved").status_code == 409
    assert register.patch(cid, "owner", status="checked").status_code == 409
    assert register.patch(cid, "viewer", status="checked").status_code == 403
    checked = register.patch(cid, "editor", status="checked")
    assert checked.status_code == 200, checked.text
    assert (checked.json()["status"], checked.json()["checked_by"]) == ("checked", register.users["editor"])
    assert checked.json()["checked_at"] is not None
    assert register.patch(cid, "viewer", status="approved").status_code == 403

    edited = register.patch(cid, "owner", method="Updated frame model")
    assert edited.json()["status"] == "draft"
    assert (edited.json()["checked_by"], edited.json()["checked_at"]) == (None, None)
    assert register.patch(cid, "owner", status="approved").status_code == 409
    assert register.patch(cid, "editor", status="checked").status_code == 200
    register.add_owner("boss")  # neither author nor checker
    approved = register.patch(cid, "boss", status="approved")
    assert approved.status_code == 200, approved.text
    assert (approved.json()["status"], approved.json()["approved_by"]) == ("approved", register.users["boss"])
    assert approved.json()["approved_at"] is not None
    assert register.patch(cid, "owner", status="draft").status_code == 409
    edited = register.patch(cid, "owner", title="Revised B1")
    assert edited.json()["status"] == "draft"
    assert (edited.json()["approved_by"], edited.json()["approved_at"]) == (None, None)

    audit = register.client.get(
        f"{API}/projects/{register.project_id}/audit-log", headers=register.headers["owner"]
    ).json()
    resets = [row for row in audit if row["action"] == "calculation_reset"]
    assert [(row["user_id"], row["status"], row["detail"]) for row in resets] == [
        (register.users["owner"], 200, "approved → draft"),
        (register.users["owner"], 200, "checked → draft"),
    ]


def test_invalid_input_and_cross_project_ids_are_rejected(register: Register) -> None:
    cid = register.create()["id"]
    item = f"{register.path}/{cid}"
    assert register.client.get(item).status_code == 401
    assert register.client.get(item, headers=register.headers["outsider"]).status_code == 404
    assert register.patch(cid, "viewer", title="Forbidden").status_code == 403
    for fields in ({"clause_source": "engineer_entered"}, {"checked_by": 42}, {"method": None}):
        assert register.patch(cid, "owner", **fields).status_code == 422
    assert register.patch(cid, "editor", status="checked", title="Changed").status_code == 422
    assert (
        register.client.post(
            register.path, json=CALC | {"discipline": "unknown"}, headers=register.headers["owner"]
        ).status_code
        == 422
    )

    outsider = register.headers["outsider"]
    other = register.client.post(f"{API}/projects", json={"name": "Other"}, headers=outsider).json()
    other_item = f"{API}/projects/{other['id']}/calculations/{cid}"
    assert register.client.get(other_item, headers=outsider).status_code == 404
    assert register.client.patch(other_item, json={"title": "Tampered"}, headers=outsider).status_code == 404
    assert register.client.delete(other_item, headers=outsider).status_code == 404
    assert (
        register.client.post(
            f"{other_item}/files", files={"file": ("test.txt", b"x")}, headers=outsider
        ).status_code
        == 404
    )


def test_attachments_are_stored_by_sha256_and_reset_review(register: Register) -> None:
    cid = register.create()["id"]
    assert register.patch(cid, "editor", status="checked").status_code == 200
    item = f"{register.path}/{cid}"
    path = item + "/files"
    content = b"\x00frame model\n\xff"
    assert (
        register.client.post(
            path, files={"file": ("model.lir", content)}, headers=register.headers["viewer"]
        ).status_code
        == 403
    )
    owner = register.headers["owner"]
    a = register.client.post(path, files={"file": ("model.lir", content)}, headers=owner)
    b = register.client.post(path, files={"file": ("copy.s2k", content)}, headers=owner)
    assert (a.status_code, b.status_code) == (201, 201), (a.text, b.text)
    first, second = a.json(), b.json()
    checksum = sha256(content).hexdigest()
    assert (first["filename"], first["size_bytes"], first["sha256"]) == ("model.lir", len(content), checksum)
    assert second["sha256"] == checksum
    calc = register.client.get(item, headers=owner).json()
    assert calc["files"] == [first, second]
    assert (calc["status"], calc["checked_by"]) == ("draft", None)
    settings = register.client.app.state.settings
    (stored,) = settings.files_dir.glob(f"**/{checksum}*")
    assert stored.read_bytes() == content


@pytest.mark.parametrize(("mb", "configured_mb"), [(1, 1), (50, 500)])
def test_attachment_limit_uses_the_lower_of_configured_limit_and_50_mb(
    register: Register, mb: int, configured_mb: int
) -> None:
    cid = register.create()["id"]
    state = register.client.app.state
    path = f"{register.path}/{cid}/files"
    owner = register.headers["owner"]
    state.settings = replace(state.settings, max_upload_mb=configured_mb)
    content = b"x" * (mb * 1024 * 1024 + 1)
    response = register.client.post(path, files={"file": ("big.bin", content)}, headers=owner)
    assert response.status_code == 413, response.text
    assert not list(state.settings.files_dir.rglob("*.*"))
    assert register.client.get(f"{register.path}/{cid}", headers=owner).json()["files"] == []


def test_element_calculations_follow_global_id_within_project_across_revisions(
    register: Register, ifc_path: Callable[[str], Path]
) -> None:
    state = register.client.app.state
    path = ifc_path("rev1")
    first = revisions.ingest(state.engine, register.model_id, path, files_dir=state.settings.files_dir)
    second = revisions.ingest(
        state.engine, register.model_id, ifc_path("rev2"), files_dir=state.settings.files_dir
    )
    other_model = projects.ensure_model(state.engine, "Other", "Structure")
    other = revisions.ingest(state.engine, other_model, path, files_dir=state.settings.files_dir)
    outsider = register.headers["outsider"]
    other_id = auth.project_id_for_name(state.engine, "Other")
    assert other_id is not None
    auth.set_member(state.engine, other_id, register.users["outsider"], "owner")
    linked = register.create()
    register.create(element_global_ids=[stable_guid("C1")])
    for rev in (first, second):
        url = f"{API}/revisions/{rev.revision_id}/elements/{B1}/calculations"
        response = register.client.get(url, headers=register.headers["viewer"])
        assert response.status_code == 200, response.text
        assert response.json() == [linked]
        assert register.client.get(url, headers=outsider).status_code == 404
    url = f"{API}/revisions/{other.revision_id}/elements/{B1}/calculations"
    assert register.client.get(url, headers=outsider).json() == []


def test_gate_score_and_findings_are_identical_with_calculation(
    register: Register, ifc_path: Callable[[str], Path]
) -> None:
    state = register.client.app.state
    rev = revisions.ingest(
        state.engine, register.model_id, ifc_path("rev1"), files_dir=state.settings.files_dir
    )
    audit = audits.run_audit(state.engine, rev.revision_id, files_dir=state.settings.files_dir)
    path = f"{API}/audits/{audit.audit_run_id}"
    reader = register.headers["viewer"]
    before = register.client.get(path + "/gate", headers=reader)
    assert before.status_code == 200, before.text
    findings = register.client.get(path + "/findings", headers=reader)
    assert findings.status_code == 200, findings.text
    assert findings.json()
    summary = register.client.get(path, headers=reader)
    assert summary.status_code == 200, summary.text
    cid = register.create(clause="Engineer reference")["id"]
    assert register.patch(cid, "editor", status="checked").status_code == 200
    register.add_owner("boss")
    assert register.patch(cid, "boss", status="approved").status_code == 200
    assert register.client.get(path + "/gate", headers=reader).json() == before.json()
    assert register.client.get(path + "/findings", headers=reader).json() == findings.json()
    assert register.client.get(path, headers=reader).json()["mhi"] == summary.json()["mhi"]
