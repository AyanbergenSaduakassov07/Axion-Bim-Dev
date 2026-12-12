from tests.test_api import V1, _upload, client  # noqa: F401  (client is a fixture)


def _project_with_revision(c, ifc, name: str) -> tuple[int, str]:
    project = c.post(f"{V1}/projects", json={"name": name}).json()["id"]
    model = c.post(f"{V1}/projects/{project}/models", json={"name": "ARC"}).json()["id"]
    _upload(c, model, ifc)
    sha = c.get(f"{V1}/models/{model}/revisions").json()[0]["file_sha256"]
    return project, sha


def test_delete_project_removes_rows_and_files_no_other_project_uses(client, ifc_path):  # noqa: F811
    files = client.app.state.settings.files_dir
    gone, shared = _project_with_revision(client, ifc_path("clean"), "Old")
    kept, same = _project_with_revision(client, ifc_path("clean"), "Keep")
    only, own = _project_with_revision(client, ifc_path("missing_material"), "Solo")
    assert shared == same

    assert client.delete(f"{V1}/projects/{gone}").status_code == 204
    assert client.delete(f"{V1}/projects/{only}").status_code == 204

    assert {p["id"] for p in client.get(f"{V1}/projects").json()} == {kept}
    assert (files / f"{shared}.ifc").exists()  # still used by "Keep"
    assert not list(files.glob(f"{own}.*"))
    assert client.delete(f"{V1}/projects/{only}").status_code == 404
