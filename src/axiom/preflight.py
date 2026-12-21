"""Check the configuration and filesystem for a pilot deployment."""

import os
import shutil
from ipaddress import ip_address
from pathlib import Path
from tempfile import TemporaryDirectory

from axiom.config import Settings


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


def check_pilot(settings: Settings, host: str, backup_dir: Path) -> list[str]:
    """Return one message per failed preflight check."""
    failures: list[str] = []
    if not settings.auth and not _is_loopback(host):
        failures.append(f"Authentication is off for bind host {host!r}. Set AXIOM_AUTH=on or bind locally.")
    if settings.project_quota_mb <= 0:
        failures.append("Project quota is unlimited. Set AXIOM_PROJECT_QUOTA_MB to a positive value.")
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
    if settings.copilot_egress and os.environ.get("AXIOM_PILOT_COPILOT") != "1":
        failures.append("Copilot is enabled. Turn off AXIOM_COPILOT_EGRESS or set AXIOM_PILOT_COPILOT=1.")
    return failures
