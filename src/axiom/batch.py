"""Sequential, process-isolated IFC audits."""

import csv
import json
import os
import pickle  # noqa: S403 - only the parent supplies the worker
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from axiom.config import load_settings
from axiom.csv_safe import csv_safe
from axiom.jobs.runner import _child_env, _kill_group, _limit_memory
from axiom.score.gate import DECISIONS

Worker = Callable[[Path, Path], str]


def _child(worker: Worker, path: Path, report: Path, status: Path) -> None:
    if hasattr(os, "setpgrp"):
        os.setpgrp()
    try:
        _limit_memory(load_settings().job_mem_mb)
        # Ingestion reopens its input several times. Only reopen a private snapshot.
        source = report.parent / "input" / path.name
        source.parent.mkdir()
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("not a regular file")
            with source.open("xb") as dest:
                shutil.copyfileobj(stream, dest)
        decision = worker(source, report)
        if decision not in DECISIONS:
            raise ValueError(f"invalid worker decision: {decision!r}")
        payload = json.loads(report.read_text(encoding="utf-8"))
        report.write_text(json.dumps({**payload, "file": path.name}, indent=2), encoding="utf-8")
    except (Exception, SystemExit) as exc:
        cause = exc.__cause__ or exc
        status.write_text(f"{type(cause).__name__}: {cause}", encoding="utf-8", errors="backslashreplace")
        raise
    status.write_text(decision, encoding="utf-8")


def _batch_env() -> dict[str, str]:
    db_url = os.environ.get("AXIOM_DB_URL", "")
    env = _child_env(db_url)
    if db_url:
        env["AXIOM_DB_URL"] = db_url
    return env


def _one(worker: Worker, path: Path, report: Path, timeout: float) -> str:
    # Publish only after a clean exit, even if the native library crashes during teardown.
    with TemporaryDirectory(dir=report.parent) as tmp:
        draft = Path(tmp) / "report.json"
        status = Path(tmp) / "decision"
        exit_code = None
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                reason = "not a regular file or a symbolic link"
            elif path.suffix.lower() == ".ifczip":
                reason = "IFCZIP is unsupported in batch mode"
            else:
                with subprocess.Popen(  # noqa: S603
                    [sys.executable, "-X", "faulthandler", "-m", "axiom.batch"],
                    stdin=subprocess.PIPE,
                    env=_batch_env(),
                    close_fds=False,  # allow posix_spawn after PROJ initialization
                ) as proc:
                    try:
                        proc.communicate(pickle.dumps((worker, path, draft, status)), timeout=timeout)
                    finally:
                        if proc.poll() is None:
                            _kill_group(proc)
                exit_code = proc.returncode
                message = status.read_text(encoding="utf-8") if status.is_file() else ""
                if exit_code == 0 and message in DECISIONS and draft.is_file():
                    draft.replace(report)
                    return message
                reason = f"worker exited with code {exit_code} without a valid report"
                if message and message not in DECISIONS:
                    reason = message
        except subprocess.TimeoutExpired:
            exit_code = proc.returncode
            reason = f"worker timeout after {timeout:g} s"
        except OSError as exc:
            reason = str(exc)
        error = {"file": path.name, "decision": "error", "worker_exit": exit_code, "reason": reason}
        draft.write_text(json.dumps(error), encoding="utf-8")
        draft.replace(report)
        return "error"


def run_batch(folder: Path, out: Path, worker: Worker) -> int:
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".ifc", ".ifczip"})
    out.mkdir(parents=True, exist_ok=True)
    timeout = load_settings().job_timeout_s
    marker = out / ".axiom-batch"
    signature = b"axiom batch v1"
    if not any(out.iterdir()):
        with marker.open("xb") as stream:
            stream.write(signature)
    elif (
        marker.is_symlink()
        or not marker.is_file()
        or marker.stat().st_size != len(signature)
        or marker.read_bytes() != signature
    ):
        raise FileExistsError(f"choose an empty or Axiom batch output directory: {out}")
    for old in out.iterdir():
        if old.name in {"summary.json", "summary.csv"} or re.fullmatch(r"report-[0-9]{4,}\.json", old.name):
            old.unlink()
    rows = []
    for index, path in enumerate(paths, 1):
        report = out / f"report-{index:04d}.json"
        decision = _one(worker, path, report, timeout)
        rows.append({"file": path.name, "decision": decision, "report": report.name})
    with TemporaryDirectory(dir=out) as tmp:
        summary = Path(tmp) / "summary.json"
        summary.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        table = Path(tmp) / "summary.csv"
        with table.open("w", encoding="utf-8", errors="backslashreplace", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["file", "decision", "report"])
            writer.writeheader()
            for row in rows:
                writer.writerow({**row, "file": csv_safe(row["file"])})
        table.replace(out / table.name)
        summary.replace(out / summary.name)
    decisions = {row["decision"] for row in rows}
    if not rows or "error" in decisions:
        return 3
    if "rejected" in decisions:
        return 1
    return 2 if "undecided" in decisions else 0


if __name__ == "__main__":
    _child(*pickle.load(sys.stdin.buffer))  # noqa: S301 - private parent pipe
