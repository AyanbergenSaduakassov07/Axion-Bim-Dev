import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from axiom.cli import app

runner = CliRunner()


@pytest.fixture
def pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AXIOM_AUTH", "off")
    monkeypatch.setenv("AXIOM_PROJECT_QUOTA_MB", "10")
    monkeypatch.setenv("AXIOM_MAX_UPLOAD_MB", "1")
    monkeypatch.setenv("AXIOM_COPILOT_EGRESS", "off")
    monkeypatch.delenv("AXIOM_PILOT_COPILOT", raising=False)
    (tmp_path / "files").mkdir()
    (tmp_path / "backups").mkdir()
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: SimpleNamespace(free=2 * 1024**2))
    return tmp_path


@pytest.mark.parametrize(
    ("host", "auth", "passes"),
    [
        ("127.0.0.2", "off", True),
        ("::1", "off", True),
        ("localhost", "off", True),
        ("0.0.0.0", "on", True),
        ("0.0.0.0", "off", False),
        ("testserver", "off", False),
    ],
)
def test_doctor_auth(
    pilot: Path, monkeypatch: pytest.MonkeyPatch, host: str, auth: str, passes: bool
) -> None:
    monkeypatch.setenv("AXIOM_AUTH", auth)
    if auth == "on":
        monkeypatch.setenv("AXIOM_ALLOWED_HOSTS", "axiom.example.kz")
    result = runner.invoke(app, ["doctor", "--host", host])
    assert result.exit_code == (0 if passes else 1), result.output
    assert ("Authentication is off" in result.output) is not passes


@pytest.mark.parametrize("quota", [None, "0", "-1", "10"])
def test_doctor_quota(pilot: Path, monkeypatch: pytest.MonkeyPatch, quota: str | None) -> None:
    if quota is None:
        monkeypatch.delenv("AXIOM_PROJECT_QUOTA_MB")
    else:
        monkeypatch.setenv("AXIOM_PROJECT_QUOTA_MB", quota)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == (0 if quota == "10" else 1), result.output
    assert ("Project quota is unlimited" in result.output) == (quota != "10")


@pytest.mark.parametrize("writable", [True, False])
def test_doctor_backup(pilot: Path, writable: bool) -> None:
    backup_dir = pilot / "custom-backups"
    if writable:
        backup_dir.mkdir()
    else:
        backup_dir.touch()
    result = runner.invoke(app, ["doctor", "--backup-dir", str(backup_dir)])
    assert result.exit_code == (0 if writable else 1), result.output
    assert ("Backup directory is not writable" in result.output) is not writable
    if writable:
        assert list(backup_dir.iterdir()) == []


@pytest.mark.parametrize("shortfall", [0, 1])
def test_doctor_disk(pilot: Path, monkeypatch: pytest.MonkeyPatch, shortfall: int) -> None:
    def disk_usage(path: Path) -> SimpleNamespace:
        assert path == pilot / "files"
        return SimpleNamespace(free=2 * 1024**2 - shortfall)

    monkeypatch.setattr(shutil, "disk_usage", disk_usage)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == shortfall, result.output
    assert ("Free disk space" in result.output) == bool(shortfall)


@pytest.mark.parametrize(
    ("egress", "opt_in", "passes"),
    [
        ("off", "", True),
        ("on", "1", True),
        ("on", "", False),
        ("on", "true", True),
        ("on", "on", True),
        ("on", "0", False),
    ],
)
def test_doctor_copilot(
    pilot: Path, monkeypatch: pytest.MonkeyPatch, egress: str, opt_in: str, passes: bool
) -> None:
    monkeypatch.setenv("AXIOM_COPILOT_EGRESS", egress)
    if opt_in:
        monkeypatch.setenv("AXIOM_PILOT_COPILOT", opt_in)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == (0 if passes else 1), result.output
    assert ("Copilot is enabled" in result.output) is not passes


def test_doctor_reports_each_failure(pilot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AXIOM_PROJECT_QUOTA_MB")
    monkeypatch.setenv("AXIOM_MAX_UPLOAD_MB", "2")
    monkeypatch.setenv("AXIOM_COPILOT_EGRESS", "on")
    (pilot / "backups").rmdir()
    result = runner.invoke(app, ["doctor", "--host", "0.0.0.0"])
    assert result.exit_code == 1, result.output
    assert len(result.stderr.splitlines()) == 5


def test_doctor_auth_off_with_public_allowed_hosts(pilot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_ALLOWED_HOSTS", "axiom.example.com")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1, result.output
    assert "Authentication is off" in result.output


def test_doctor_host_from_env(pilot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_HOST", "0.0.0.0")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1, result.output
    assert "Authentication is off" in result.output


def test_doctor_missing_backup_dir(pilot: Path) -> None:
    (pilot / "backups").rmdir()
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1, result.output
    assert f"Backup directory does not exist at {str(pilot / 'backups')!r}; create it" in result.output
    assert "not writable" not in result.output


def test_doctor_auth_on_requires_allowed_hosts(pilot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_AUTH", "on")
    result = runner.invoke(app, ["doctor", "--host", "0.0.0.0"])
    assert result.exit_code == 1 and "AXIOM_ALLOWED_HOSTS is unset" in result.output
    monkeypatch.setenv("AXIOM_ALLOWED_HOSTS", "axiom.example.kz")
    assert runner.invoke(app, ["doctor", "--host", "0.0.0.0"]).exit_code == 0


def test_doctor_rejects_bad_trusted_proxy(pilot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIOM_TRUSTED_PROXIES", "172.18.0.0/16,caddy")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1 and "'caddy' is not an IP or CIDR" in result.output
