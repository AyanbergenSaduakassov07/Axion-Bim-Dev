"""Configuration checks on the pilot TLS deploy pack (deploy/*.example, docker-compose.tls.yml)."""

import json
import os
import re
import shutil
import subprocess
from ipaddress import ip_network
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
MIN_BODY_MB = 500  # AXIOM_MAX_UPLOAD_MB default
MIN_TIMEOUT_S = 900  # job timeout


def _text(name: str) -> str:
    return (DEPLOY / name).read_text()


def _seconds(value: str, unit: str) -> int:
    return int(value) * {"s": 1, "m": 60, "h": 3600}[unit or "s"]


def test_upload_limit_matches_default():
    nginx = re.search(r"client_max_body_size\s+(\d+)([MG])", _text("nginx-tls.conf.example"))
    caddy = re.search(r"max_size\s+(\d+)(MB|GB)", _text("Caddyfile.example"))
    assert nginx and caddy
    assert int(nginx[1]) * (1024 if nginx[2] == "G" else 1) >= MIN_BODY_MB
    assert int(caddy[1]) * (1000 if caddy[2] == "GB" else 1) >= MIN_BODY_MB


def test_timeouts_cover_job_timeout():
    nginx = _text("nginx-tls.conf.example")
    for key in ("proxy_read_timeout", "proxy_send_timeout"):
        m = re.search(rf"{key}\s+(\d+)([smh]?);", nginx)
        assert m and _seconds(m[1], m[2]) >= MIN_TIMEOUT_S, key
    caddy = _text("Caddyfile.example")
    for key in ("read_timeout", "write_timeout", "response_header_timeout"):
        m = re.search(rf"{key}\s+(\d+)([smh]?)\b", caddy)
        assert m and _seconds(m[1], m[2]) >= MIN_TIMEOUT_S, key


def test_hsts_present():
    for name in ("Caddyfile.example", "nginx-tls.conf.example"):
        assert "Strict-Transport-Security" in _text(name), name
        assert re.search(r"max-age=(\d{7,})", _text(name)), name


def test_proxy_targets_web():
    assert re.search(r"reverse_proxy\s+web:80", _text("Caddyfile.example"))
    assert re.search(r"proxy_pass\s+http://web:80", _text("nginx-tls.conf.example"))


@pytest.fixture(scope="module")
def tls():
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI required for config rendering")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AXIOM_", "COMPOSE_"))}
    env["AXIOM_ALLOWED_HOSTS"] = "pilot.example.org"
    return json.loads(
        subprocess.check_output(
            [
                "docker",
                "compose",
                "--env-file",
                os.devnull,
                "-f",
                "docker-compose.yml",
                "-f",
                "deploy/docker-compose.tls.yml",
                "config",
                "--format",
                "json",
            ],
            cwd=ROOT,
            env=env,
        )
    )


def test_tls_trusts_only_proxy_addresses(tls):
    subnet = ip_network(tls["networks"]["default"]["ipam"]["config"][0]["subnet"])
    services = tls["services"]
    addresses = {services[n]["networks"]["default"]["ipv4_address"] for n in ("web", "proxy")}
    assert addresses == {str(subnet[10]), str(subnet[11])}
    assert set(services["api"]["environment"]["AXIOM_TRUSTED_PROXIES"].split(",")) == addresses
    assert not services["api"].get("ports")
    assert not services["web"].get("ports")


def test_tls_limits_and_readiness(tls):
    services = tls["services"]
    api = services["api"]
    env = api["environment"]
    assert env["AXIOM_AUTH"] == "on"
    assert env["AXIOM_PROJECT_QUOTA_MB"] == "2048"
    assert int(env["AXIOM_JOB_MEM_MB"]) * 1024**2 < int(api["mem_limit"])
    probe = " ".join(api["healthcheck"]["test"])
    assert "/api/v1/livez" in probe and "&& axiom store-check" in probe
    assert services["web"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert services["proxy"]["depends_on"]["web"]["condition"] == "service_started"


def _service_env(services: dict, name: str) -> dict[str, str]:
    return dict(entry.split("=", 1) for entry in services[name]["environment"])


def test_compose_passes_upload_limits():
    env = _service_env(yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"], "api")
    assert env["AXIOM_PROJECT_QUOTA_MB"] == "${AXIOM_PROJECT_QUOTA_MB:-0}"
    assert env["AXIOM_MAX_UPLOAD_MB"] == f"${{AXIOM_MAX_UPLOAD_MB:-{MIN_BODY_MB}}}"


def test_containers_are_hardened(tls):
    allowed = {
        "api": set(),
        "web": {"CHOWN", "SETGID", "SETUID", "NET_BIND_SERVICE"},
        "proxy": {"NET_BIND_SERVICE"},
    }
    for name, svc in tls["services"].items():
        assert svc["cap_drop"] == ["ALL"], name
        assert set(svc.get("cap_add", [])) == allowed[name]
        assert "no-new-privileges:true" in svc["security_opt"], name
        assert svc["mem_limit"], name
