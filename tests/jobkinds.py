"""Test-only job kinds, imported by spawned job children (D-18)."""

import errno
import os
import resource
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from axiom import conformance
from axiom.config import Settings
from axiom.jobs import progress
from axiom.services import revisions


def echo(payload: dict, settings) -> dict:
    return {"echo": payload["x"]}


def sleep(payload: dict, settings) -> dict:
    time.sleep(payload["s"])
    return {}


def abort(payload: dict, settings) -> dict:
    os.abort()  # simulates a native crash (segfault in ifcopenshell)


def boom(payload: dict, settings) -> dict:
    raise RuntimeError("/secret/path/internal detail")


def exit_one(payload: dict, settings: Settings) -> dict:
    os._exit(1)


def over_memory(payload: dict, settings: Settings) -> dict:
    if payload.get("simulate"):
        raise MemoryError
    limit = settings.job_mem_mb * 1024**2
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == limit
    bytearray(limit + 1)
    return {}


def disk_full(payload: dict, settings: Settings) -> dict:
    raise OSError(errno.ENOSPC, "No space left on device", "/secret/path")


def artifact_disk_full(payload: dict, settings: Settings) -> dict:
    files = settings.files_dir
    files.mkdir()

    def fail_copy(_source: Path, target: Path) -> None:
        target.write_bytes(b"partial")
        raise OSError(errno.ENOSPC, "disk full")

    def failed_validator(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess:
        Path(command[-1]).write_text("partial")
        return subprocess.CompletedProcess(command, errno.ENOSPC)

    with pytest.MonkeyPatch.context() as patch:
        if payload["artifact"] == "revision":
            patch.setattr(revisions.shutil, "copyfile", fail_copy)
            revisions.store_file(settings.data_dir / "input.ifc", files, "sha")
        else:
            patch.setattr(tempfile, "tempdir", str(files))
            patch.setattr(conformance.subprocess, "run", failed_validator)
            conformance.validate_file(settings.data_dir / "input.ifc", timeout_s=settings.job_timeout_s)
    return {}


def half_then_fail(payload: dict, settings: Settings) -> dict:
    progress.report(1, 2)
    raise ValueError("stopped after half")


TEST_KINDS = {
    k: f"tests.jobkinds:{k}"
    for k in ("echo", "sleep", "abort", "boom", "exit_one", "over_memory", "half_then_fail", "disk_full")
}
TEST_KINDS["artifact_disk_full"] = "tests.jobkinds:artifact_disk_full"
