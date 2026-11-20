"""P19/R6 C2: beam analysis runs and the duplicate-GlobalId prerequisite."""

from fastapi.testclient import TestClient

from tests.test_api import V1, _model, _upload
from tests.test_api import client as shared_client

client = shared_client


def test_duplicate_global_id_is_409_not_the_first_match(client: TestClient, ifc_path) -> None:
    rev = _upload(client, _model(client), ifc_path("duplicate_guid"))["result"]["revision_id"]
    items = client.get(f"{V1}/revisions/{rev}/elements", params={"limit": 500}).json()["items"]
    gids = [e["global_id"] for e in items]
    dup = next(g for g in gids if gids.count(g) > 1)
    r = client.get(f"{V1}/revisions/{rev}/elements/{dup}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "ambiguous_global_id"
    unique = next(g for g in gids if gids.count(g) == 1)
    assert client.get(f"{V1}/revisions/{rev}/elements/{unique}").status_code == 200
