"""Check the configuration and filesystem for a pilot deployment."""

import os
import shutil
from ipaddress import ip_address, ip_network
from pathlib import Path
from tempfile import TemporaryDirectory

from axiom.config import DEFAULT_HOSTS, Settings


def _is_loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _free_upload_bytes(files_dir: Path) -> int:
    # Uploads create the store on demand. Use its nearest existing ancestor until then.
    path = files_dir.absolute()
    while not path.exists() and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path).free


def _check_proxy_and_hosts(settings: Settings) -> list[str]:
    failures: list[str] = []
    if settings.auth and settings.allowed_hosts == DEFAULT_HOSTS:
        failures.append(
            "Authentication is on but AXIOM_ALLOWED_HOSTS is unset, so browsers get 400 invalid_host. "
            "Set it to the public hostname (for example AXIOM_ALLOWED_HOSTS=axiom.example.kz)."
        )
    for entry in settings.trusted_proxies:
        try:
            ip_network(entry, strict=False)
        except ValueError:
            failures.append(
                f"AXIOM_TRUSTED_PROXIES entry {entry!r} is not an IP or CIDR. Use the proxy network, "
                "for example 172.18.0.0/16 (docker network inspect), never a public range."
            )
    return failures


def check_bind(settings: Settings, host: str) -> list[str]:
    """Failures that make serving unsafe regardless of deployment size: auth off on a reachable bind."""
    failures: list[str] = []
    if not settings.auth:
        public = [h for h in settings.allowed_hosts if h not in DEFAULT_HOSTS and not _is_loopback(h)]
        if not _is_loopback(host):
            failures.append(
                f"Authentication is off for bind host {host!r}. Set AXIOM_AUTH=on or bind locally."
            )
        elif public:
            failures.append(
                f"Authentication is off but AXIOM_ALLOWED_HOSTS has non-local hosts {public}. "
                "Set AXIOM_AUTH=on."
            )
    return failures


def check_pilot(settings: Settings, host: str, backup_dir: Path) -> list[str]:
    """Return one message per failed preflight check."""
    failures = check_bind(settings, host)
    failures += _check_proxy_and_hosts(settings)
    if settings.project_quota_mb <= 0:
        failures.append("Project quota is unlimited. Set AXIOM_PROJECT_QUOTA_MB to a positive value.")
    if not backup_dir.exists():
        failures.append(f"Backup directory does not exist at {str(backup_dir)!r}; create it.")
    else:
        try:
            with TemporaryDirectory(dir=backup_dir):
                pass
        except OSError:
            failures.append(f"Backup directory is not writable at {str(backup_dir)!r}.")
    try:
        free = _free_upload_bytes(settings.files_dir)
    except OSError:
        failures.append(f"Could not check free disk space for uploads at {str(settings.files_dir)!r}.")
    else:
        required = 2 * settings.max_upload_mb * 1024**2
        if free < required:
            failures.append(
                f"Free disk space for uploads is {free:,} bytes. "
                f"At least {required:,} bytes are needed (twice the maximum upload size)."
            )
    if settings.copilot_egress and os.environ.get("AXIOM_PILOT_COPILOT", "").strip().lower() not in {
        "on",
        "1",
        "true",
    }:
        failures.append("Copilot is enabled. Turn off AXIOM_COPILOT_EGRESS or set AXIOM_PILOT_COPILOT=1.")
    return failures
