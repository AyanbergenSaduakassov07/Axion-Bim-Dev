from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from axiom.api import create_app
from axiom.config import Settings
from axiom.jobs import Runner
from axiom.services import jobs
from tests.jobkinds import TEST_KINDS

HEALTH = "/api/v1/health"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}")
    with TestClient(create_app(settings, kinds=TEST_KINDS, run_jobs=False)) as client:
        yield client


def test_livez_is_public_with_auth_enabled(tmp_path: Path) -> None:
    settings = Settings(tmp_path, f"sqlite:///{tmp_path / 'test.db'}", auth=True)
    with TestClient(create_app(settings, run_jobs=False)) as client:
        response = client.get("/api/v1/livez")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert client.get(HEALTH).status_code == 401


def test_health_counts_errors_and_timeouts(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_ALERT_WEBHOOK", "")
    sender = Mock()
    monkeypatch.setattr(jobs, "_send_error_webhook", sender, raising=False)
    engine, settings = client.app.state.engine, client.app.state.settings
    runner = Runner(engine, settings, TEST_KINDS)

    assert client.get(HEALTH).json() == {
        "status": "ok",
        "store_missing": 0,
        "job_errors": 0,
        "job_timeouts": 0,
    }
    job_id = jobs.enqueue(engine, "boom", {}, kinds=TEST_KINDS)
    assert runner.run_once()
    assert jobs.get_job(engine, job_id)["status"] == "error"
    assert client.get(HEALTH).json()["job_errors"] == 1
    assert client.get(HEALTH).json()["job_timeouts"] == 0

    jobs.enqueue(engine, "sleep", {"s": 30}, kinds=TEST_KINDS)
    assert Runner(engine, replace(settings, job_timeout_s=0.5), TEST_KINDS).run_once()
    assert client.get(HEALTH).json()["job_errors"] == 2
    assert client.get(HEALTH).json()["job_timeouts"] == 1
    sender.assert_not_called()


@pytest.mark.parametrize("fail", [False, True])
def test_error_webhook_runs_once_after_commit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, fail: bool
) -> None:
    url = "https://alerts.example.test/secret"
    monkeypatch.setenv("AXIOM_ALERT_WEBHOOK", url)
    engine = client.app.state.engine
    job_id = jobs.enqueue(engine, "echo", {}, kinds=TEST_KINDS)
    assert jobs.claim_next(engine).id == job_id

    observed_statuses = []

    def send(_url: str, alert_job_id: int) -> None:
        observed_statuses.append(jobs.get_job(engine, alert_job_id)["status"])
        if fail:
            raise OSError(url)

    sender = Mock(side_effect=send)
    monkeypatch.setattr(jobs, "_send_error_webhook", sender, raising=False)
    jobs.finish(engine, job_id, error="forced error")
    jobs.finish(engine, job_id, error="forced error")
    sender.assert_called_once_with(url, job_id)
    assert observed_statuses == ["error"]
    assert jobs.get_job(engine, job_id)["error_message"] == "forced error"
    assert client.get(HEALTH).json()["job_errors"] == 1
    if fail:
        assert "webhook failed" in caplog.text
        assert url not in caplog.text


def test_recovered_jobs_each_alert_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    url = "https://alerts.example.test/"
    monkeypatch.setenv("AXIOM_ALERT_WEBHOOK", url)
    sender = Mock()
    monkeypatch.setattr(jobs, "_send_error_webhook", sender, raising=False)
    engine = client.app.state.engine
    job_id = jobs.enqueue(engine, "echo", {}, kinds=TEST_KINDS)
    assert jobs.claim_next(engine).id == job_id
    assert jobs.fail_orphans(engine) == 1
    assert jobs.fail_orphans(engine) == 0
    sender.assert_called_once_with(url, job_id)
