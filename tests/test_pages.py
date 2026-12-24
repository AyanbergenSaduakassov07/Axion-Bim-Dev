"""Known answers for project pages (P24/T9)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import audits, auth, projects, revisions

API = "/api/v1"
BODY = "# Site log\n\n- [x] Pour slab\n- [ ] Strip formwork\n\nSee @calc:1 and @finding:7"


@dataclass(frozen=True)
class Pages:
    client: TestClient
    project_id: int
    model_id: int
    users: dict[str, int]
    headers: dict[str, dict[str, str]]

    @property
    def path(self) -> str:
        return f"{API}/projects/{self.project_id}/pages"

    def post(self, actor: str = "owner", **fields: object):
        return self.client.post(self.path, json={"title": "Log"} | fields, headers=self.headers[actor])

    def create(self, **fields: object) -> dict:
        response = self.post(**fields)
        assert response.status_code == 201, response.text
        return response.json()

    def patch(self, page_id: int, actor: str = "owner", **fields: object):
        return self.client.patch(f"{self.path}/{page_id}", json=fields, headers=self.headers[actor])


@pytest.fixture
def pages(tmp_path: Path) -> Iterator[Pages]:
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
        yield Pages(client, project_id, model_id, users, headers)


def test_page_crud_keeps_markdown_and_authors(pages: Pages) -> None:
    page = pages.create(title="  Site log ", body=BODY)
    assert (page["title"], page["body"], page["parent_id"]) == ("Site log", BODY, None)
    assert (page["created_by"], page["updated_by"]) == (pages.users["owner"], pages.users["owner"])
    reader = pages.headers["viewer"]
    item = f"{pages.path}/{page['id']}"
    assert pages.client.get(item, headers=reader).json() == page
    assert pages.client.get(pages.path, headers=reader).json() == [page]

    edited = pages.patch(page["id"], "editor", body="- [ ] Cure")
    assert edited.status_code == 200, edited.text
    assert (edited.json()["body"], edited.json()["title"]) == ("- [ ] Cure", "Site log")
    assert (edited.json()["created_by"], edited.json()["updated_by"]) == (
        pages.users["owner"],
        pages.users["editor"],
    )
    assert pages.client.delete(item, headers=pages.headers["editor"]).status_code == 204
    assert pages.client.get(item, headers=reader).status_code == 404


def test_subpages_form_a_tree_and_delete_with_their_parent(pages: Pages) -> None:
    root = pages.create(title="Root")
    child = pages.create(title="Child", parent_id=root["id"])
    grandchild = pages.create(title="Grandchild", parent_id=child["id"])
    other = pages.create(title="Other")
    assert child["parent_id"] == root["id"]
    assert pages.patch(root["id"], parent_id=grandchild["id"]).status_code == 422  # cycle
    assert pages.patch(root["id"], parent_id=root["id"]).status_code == 422
    assert pages.post(title="Orphan", parent_id=999).status_code == 422
    assert pages.patch(other["id"], parent_id=child["id"]).json()["parent_id"] == child["id"]
    assert pages.patch(other["id"], parent_id=None).json()["parent_id"] is None
    assert (
        pages.client.delete(f"{pages.path}/{root['id']}", headers=pages.headers["owner"]).status_code == 204
    )
    remaining = pages.client.get(pages.path, headers=pages.headers["viewer"]).json()
    assert [p["id"] for p in remaining] == [other["id"]]


def test_roles_validation_and_audit_log(pages: Pages) -> None:
    page = pages.create()
    item = f"{pages.path}/{page['id']}"
    assert pages.client.get(item).status_code == 401
    assert pages.client.get(item, headers=pages.headers["outsider"]).status_code == 404
    assert pages.post("viewer").status_code == 403
    assert pages.patch(page["id"], "viewer", title="x").status_code == 403
    assert pages.client.delete(item, headers=pages.headers["viewer"]).status_code == 403
    for fields in ({"title": ""}, {"title": None}, {"body": None}, {"created_by": 1}, {"title": 5}):
        assert pages.patch(page["id"], **fields).status_code == 422
    assert pages.client.get(f"{pages.path}/9999", headers=pages.headers["viewer"]).status_code == 404

    pages.patch(page["id"], "editor", title="Renamed")
    audit = pages.client.get(f"{API}/projects/{pages.project_id}/audit-log", headers=pages.headers["owner"])
    writes = [(r["method"], r["user_id"], r["status"]) for r in audit.json() if "/pages" in r["path"]]
    assert ("POST", pages.users["owner"], 201) in writes
    assert ("PATCH", pages.users["editor"], 200) in writes


def test_gate_score_and_findings_are_identical_with_pages(
    pages: Pages, ifc_path: Callable[[str], Path]
) -> None:
    state = pages.client.app.state
    rev = revisions.ingest(state.engine, pages.model_id, ifc_path("rev1"), files_dir=state.settings.files_dir)
    audit = audits.run_audit(state.engine, rev.revision_id, files_dir=state.settings.files_dir)
    path = f"{API}/audits/{audit.audit_run_id}"
    reader = pages.headers["viewer"]
    before = [pages.client.get(path + suffix, headers=reader).json() for suffix in ("/gate", "/findings", "")]
    page = pages.create(body="@finding:1 resolved?")
    pages.patch(page["id"], body="- [x] @finding:1")
    after = [pages.client.get(path + suffix, headers=reader).json() for suffix in ("/gate", "/findings", "")]
    assert after == before
