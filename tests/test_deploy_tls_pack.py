"""Static checks on the pilot TLS deploy pack (deploy/*.example, docker-compose.tls.yml)."""

import re
from ipaddress import ip_network
from pathlib import Path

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


def test_compose_override_references_existing_services():
    base = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    override = yaml.safe_load((DEPLOY / "docker-compose.tls.yml").read_text())["services"]
    for name, svc in override.items():
        for dep in svc.get("depends_on", []):
            assert dep in base, f"{name} depends on unknown {dep}"
    assert set(override) - set(base) == {"proxy"}
    assert "AXIOM_AUTH=on" in override["api"]["environment"]
    assert re.search(r"reverse_proxy\s+web:80", _text("Caddyfile.example"))
    assert re.search(r"proxy_pass\s+http://web:80", _text("nginx-tls.conf.example"))


def _service_env(services: dict, name: str) -> dict[str, str]:
    return dict(entry.split("=", 1) for entry in services[name]["environment"])


def test_tls_override_trusts_the_network_it_pins():
    override = yaml.safe_load((DEPLOY / "docker-compose.tls.yml").read_text())
    subnet = override["networks"]["default"]["ipam"]["config"][0]["subnet"]
    default = re.fullmatch(r"\$\{AXIOM_COMPOSE_SUBNET:-(.+)\}", subnet)
    assert default and ip_network(default[1]).is_private
    trusted = _service_env(override["services"], "api")["AXIOM_TRUSTED_PROXIES"]
    assert trusted.split(",")[0] == subnet


def test_compose_passes_upload_limits():
    env = _service_env(yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"], "api")
    assert env["AXIOM_PROJECT_QUOTA_MB"] == "${AXIOM_PROJECT_QUOTA_MB:-0}"
    assert env["AXIOM_MAX_UPLOAD_MB"] == f"${{AXIOM_MAX_UPLOAD_MB:-{MIN_BODY_MB}}}"


def test_containers_are_hardened():
    base = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    override = yaml.safe_load((DEPLOY / "docker-compose.tls.yml").read_text())["services"]
    for name, svc in {**base, "proxy": override["proxy"]}.items():
        assert svc["cap_drop"] == ["ALL"], name
        assert "no-new-privileges:true" in svc["security_opt"], name
        assert svc["mem_limit"], name
