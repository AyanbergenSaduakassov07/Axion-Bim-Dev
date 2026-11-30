"""P18 §3: per-project upload quota counted from stored revision sizes."""

from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.services.jobs import KINDS
from tests.test_api import V1, _wait

PAD = 600 * 1024  # two padded uploads exceed a 1 MB quota, one does not


def _padded(ifc_path, nonce: int) -> bytes:
    return ifc_path("clean").read_bytes() + f"/* {nonce} {'x' * PAD} */\n".encode()


def test_upload_over_project_quota_is_rejected_with_413(tmp_path, ifc_path):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}", project_quota_mb=1)
    stage = {"stage": "unknown"}
    with TestClient(create_app(settings, kinds=KINDS, poll_s=0.05)) as c:
        project = c.post(f"{V1}/projects", json={"name": "Q"}).json()["id"]
        model = c.post(f"{V1}/projects/{project}/models", json={"name": "S"}).json()["id"]
        first = c.post(
            f"{V1}/models/{model}/revisions", files={"file": ("a.ifc", _padded(ifc_path, 1))}, data=stage
        )
        assert first.status_code == 202, first.text
        assert _wait(c, first.json()["job_id"])["status"] == "done"

        second = c.post(
            f"{V1}/models/{model}/revisions", files={"file": ("b.ifc", _padded(ifc_path, 2))}, data=stage
        )
        assert second.status_code == 413
        assert second.json()["error"]["code"] == "quota_exceeded"

        other = c.post(f"{V1}/projects", json={"name": "Other"}).json()["id"]
        other_model = c.post(f"{V1}/projects/{other}/models", json={"name": "S"}).json()["id"]
        fresh = c.post(
            f"{V1}/models/{other_model}/revisions",
            files={"file": ("c.ifc", _padded(ifc_path, 3))},
            data=stage,
        )
        assert fresh.status_code == 202, "the quota is per project"


def test_zero_quota_means_unlimited(tmp_path, ifc_path):
    settings = Settings(data_dir=tmp_path, db_url=f"sqlite:///{tmp_path / 'a.db'}")
    with TestClient(create_app(settings, kinds=KINDS, poll_s=0.05)) as c:
        project = c.post(f"{V1}/projects", json={"name": "Q"}).json()["id"]
        model = c.post(f"{V1}/projects/{project}/models", json={"name": "S"}).json()["id"]
        for nonce in (1, 2):
            r = c.post(
                f"{V1}/models/{model}/revisions",
                files={"file": ("a.ifc", _padded(ifc_path, nonce))},
                data={"stage": "unknown"},
            )
            assert r.status_code == 202
            assert _wait(c, r.json()["job_id"])["status"] == "done"
