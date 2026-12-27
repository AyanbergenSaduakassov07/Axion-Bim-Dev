"""Sequential, process-isolated IFC audits."""

import csv
import json
import logging
import multiprocessing
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from axiom.report import _csv_safe
from axiom.score.gate import DECISIONS

Worker = Callable[[Path, Path], str]


def _child(worker: Worker, path: Path, report: Path, status: Path) -> None:
    status.write_text(worker(path, report), encoding="utf-8")


def _one(worker: Worker, path: Path, report: Path) -> str:
    # Publish only after a clean exit, even if the native library crashes during teardown.
    with TemporaryDirectory(dir=report.parent) as tmp:
        draft = Path(tmp) / "report.json"
        status = Path(tmp) / "decision"
        process = multiprocessing.get_context("spawn").Process(
            target=_child, args=(worker, path, draft, status)
        )
        try:
            process.start()
            process.join()
            if process.exitcode == 0 and draft.is_file() and status.is_file():
                decision = status.read_text(encoding="utf-8")
                if decision in DECISIONS:
                    draft.replace(report)
                    return decision
        except OSError:
            logging.exception("batch: %r", path.name)
        finally:
            exit_code = process.exitcode
            if not process.is_alive():
                process.close()
        draft.write_text(
            json.dumps({"file": path.name, "decision": "error", "worker_exit": exit_code}), encoding="utf-8"
        )
        draft.replace(report)
        return "error"


def run_batch(folder: Path, out: Path, worker: Worker) -> int:
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".ifc" and p.is_file())
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, path in enumerate(paths, 1):
        report = out / f"report-{index:04d}.json"
        decision = _one(worker, path, report)
        rows.append({"file": path.name, "decision": decision, "report": report.name})
    with TemporaryDirectory(dir=out) as tmp:
        summary = Path(tmp) / "summary.json"
        summary.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        table = Path(tmp) / "summary.csv"
        with table.open("w", encoding="utf-8", newline="") as stream:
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
