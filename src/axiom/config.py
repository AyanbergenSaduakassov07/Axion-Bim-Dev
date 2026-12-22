"""Runtime settings from environment. No secrets here; the copilot key is read where it is used."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_HOSTS = ("localhost", "127.0.0.1", "::1", "testserver")  # testserver = Starlette TestClient


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_url: str
    max_upload_mb: int = 500
    job_timeout_s: float = 900.0
    job_mem_mb: int = 8192
    allowed_hosts: tuple[str, ...] = DEFAULT_HOSTS
    copilot_egress: bool = False
    auth: bool = False
    project_quota_mb: int = 0
    trusted_proxies: tuple[str, ...] = ()  # IPs/CIDRs allowed to set X-Forwarded-For
    max_user_jobs: int = 3  # queued+running jobs per signed-in user; 0 = unlimited (AXIOM_MAX_USER_JOBS)
    max_user_uploads_per_hour: int = 60  # pipeline jobs per user per hour; 0 = unlimited
    token_max_days: int = 90  # API token lifetime when none is asked for, and the ceiling

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"


log = logging.getLogger(__name__)


def _token_max_days() -> int:
    days = int(os.environ.get("AXIOM_TOKEN_MAX_DAYS", "90"))
    if days <= 0:  # 0 or negative would mint tokens that are already expired
        log.warning("AXIOM_TOKEN_MAX_DAYS=%s is not positive; using 90", days)
        return 90
    return days


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("AXIOM_DATA_DIR", "data"))
    hosts = os.environ.get("AXIOM_ALLOWED_HOSTS", "").strip()  # "" from docker-compose = default
    proxies = os.environ.get("AXIOM_TRUSTED_PROXIES", "")
    return Settings(
        data_dir=data_dir,
        db_url=os.environ.get("AXIOM_DB_URL", f"sqlite:///{data_dir / 'axiom.db'}"),
        max_upload_mb=int(os.environ.get("AXIOM_MAX_UPLOAD_MB", "500")),
        job_timeout_s=float(os.environ.get("AXIOM_JOB_TIMEOUT_S", "900")),
        job_mem_mb=int(os.environ.get("AXIOM_JOB_MEM_MB", "8192")),
        allowed_hosts=tuple(h.strip() for h in hosts.split(",")) if hosts else DEFAULT_HOSTS,
        copilot_egress=os.environ.get("AXIOM_COPILOT_EGRESS", "").strip().lower() in {"on", "1", "true"},
        auth=os.environ.get("AXIOM_AUTH", "").strip().lower() in {"on", "1", "true"},
        project_quota_mb=int(os.environ.get("AXIOM_PROJECT_QUOTA_MB", "0")),
        max_user_jobs=int(os.environ.get("AXIOM_MAX_USER_JOBS", "3")),
        max_user_uploads_per_hour=int(os.environ.get("AXIOM_MAX_USER_UPLOADS_PER_HOUR", "60")),
        token_max_days=_token_max_days(),
        trusted_proxies=tuple(p.strip() for p in proxies.split(",") if p.strip()),
    )
