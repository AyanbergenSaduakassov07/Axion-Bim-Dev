from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.services import auth, projects, revisions
from tests.test_rooms import HEADER, _model

type RoomRevision = tuple[TestClient, str, dict[str, dict[str, str]], list[str]]


@pytest.fixture
def room_revision(tmp_path: Path) -> Iterator[RoomRevision]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    app = create_app(settings, run_jobs=False)
    with TestClient(app) as client:
        engine = app.state.engine
        model_id = projects.ensure_model(engine, "Room programme", "Architecture")
        project_id = auth.project_id_for_name(engine, "Room programme")
        viewer = auth.create_user(engine, "viewer")
        outsider = auth.create_user(engine, "outsider")
        auth.set_member(engine, project_id, viewer, "viewer")
        headers = {
            role: {"Authorization": f"Bearer {auth.issue_token(engine, user_id, max_days=90)}"}
            for role, user_id in (("viewer", viewer), ("outsider", outsider))
        }
        model = _model()
        path = tmp_path / "rooms.ifc"
        model.write(path)
        revision = revisions.ingest(engine, model_id, path, files_dir=settings.files_dir)
        gids = [space.GlobalId for space in model.by_type("IfcSpace")]
        yield client, f"/api/v1/revisions/{revision.revision_id}/rooms", headers, gids


def test_viewer_can_check_room_programme(room_revision: RoomRevision) -> None:
    client, url, headers, gids = room_revision
    csv = "\ufeff" + (HEADER + "Office*,2,2,42,42\nWC,1,1,1,5\n").replace("\n", "\r\n")
    response = client.post(url, json={"programme_csv": csv}, headers=headers["viewer"])

    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "match": "Office*",
            "count_min": 2,
            "count_max": 2,
            "area_min_m2": 42,
            "area_max_m2": 42,
            "count": 2,
            "area_m2": 42,
            "global_ids": sorted(gids[:2]),
            "status": "pass",
        },
        {
            "match": "WC",
            "count_min": 1,
            "count_max": 1,
            "area_min_m2": 1,
            "area_max_m2": 5,
            "count": 1,
            "area_m2": None,
            "global_ids": gids[2:],
            "status": "not_evaluated",
        },
    ]


@pytest.mark.parametrize(("role", "status"), [(None, 401), ("outsider", 404)])
def test_room_programme_requires_revision_read_access(
    room_revision: RoomRevision, role: str | None, status: int
) -> None:
    client, url, headers, _ = room_revision

    response = client.post(url, json={"programme_csv": HEADER}, headers=headers[role] if role else {})

    assert response.status_code == status, response.text


@pytest.mark.parametrize(
    ("csv", "message"),
    [
        ("match,count\n", "invalid room programme header"),
        (HEADER + "Office*,3,2,,\n", "room programme line 2: count_min cannot exceed count_max"),
        (HEADER + "a" * (256 * 1024), "programme_csv"),
        (HEADER + "é" * (128 * 1024), "programme_csv"),
    ],
)
def test_room_programme_rejects_invalid_csv(room_revision: RoomRevision, csv: str, message: str) -> None:
    client, url, headers, _ = room_revision

    response = client.post(url, json={"programme_csv": csv}, headers=headers["viewer"])

    assert response.status_code == 422, response.text
    assert message in response.json()["error"]["message"]
