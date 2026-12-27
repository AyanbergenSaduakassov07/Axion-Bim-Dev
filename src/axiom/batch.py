"""Sequential, process-isolated IFC audits."""

import csv
import json
import multiprocessing
import os
import re
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from axiom.config import load_settings
from axiom.jobs.runner import _kill_group
from axiom.report import _csv_safe
from axiom.score.gate import DECISIONS

Worker = Callable[[Path, Path], str]


def _child(worker: Worker, path: Path, report: Path, status: Path) -> None:
    if hasattr(os, "setpgrp"):
        os.setpgrp()
    try:
        decision = worker(path, report)
        if decision not in DECISIONS:
            raise ValueError(f"invalid worker decision: {decision!r}")
        payload = json.loads(report.read_text(encoding="utf-8"))
        report.write_text(json.dumps({**payload, "file": path.name}, indent=2), encoding="utf-8")
    except (Exception, SystemExit) as exc:
        cause = exc.__cause__ or exc
        status.write_text(f"{type(cause).__name__}: {cause}", encoding="utf-8", errors="backslashreplace")
        raise
    status.write_text(decision, encoding="utf-8")


def _one(worker: Worker, path: Path, report: Path, timeout: float) -> str:
    # Publish only after a clean exit, even if the native library crashes during teardown.
    with TemporaryDirectory(dir=report.parent) as tmp:
        draft = Path(tmp) / "report.json"
        status = Path(tmp) / "decision"
        process = multiprocessing.get_context("spawn").Process(
            target=_child, args=(worker, path, draft, status)
        )
        try:
            if not path.is_file():
                reason = "not a regular file or broken symlink"
            elif path.suffix.lower() == ".ifczip":
                reason = "IFCZIP is unsupported in batch mode"
            else:
                process.start()
                process.join(timeout)
                if process.is_alive():
                    _kill_group(process)
                    process.join(5)
                    reason = f"worker timeout after {timeout:g} s"
                else:
                    message = status.read_text(encoding="utf-8") if status.is_file() else ""
                    if process.exitcode == 0 and message in DECISIONS and draft.is_file():
                        draft.replace(report)
                        return message
                    reason = f"worker exited with code {process.exitcode} without a valid report"
                    if message and message not in DECISIONS:
                        reason = message
        except OSError as exc:
            reason = str(exc)
        finally:
            exit_code = process.exitcode
            if not process.is_alive():
                process.close()
        error = {"file": path.name, "decision": "error", "worker_exit": exit_code, "reason": reason}
        draft.write_text(json.dumps(error), encoding="utf-8")
        draft.replace(report)
        return "error"


def run_batch(folder: Path, out: Path, worker: Worker) -> int:
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".ifc", ".ifczip"})
    out.mkdir(parents=True, exist_ok=True)
    timeout = load_settings().job_timeout_s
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
                writer.writerow({**row, "file": _csv_safe(row["file"])})
        table.replace(out / table.name)
        summary.replace(out / summary.name)
    decisions = {row["decision"] for row in rows}
    if not rows or "error" in decisions:
        return 3
    if "rejected" in decisions:
        return 1
    return 2 if "undecided" in decisions else 0
