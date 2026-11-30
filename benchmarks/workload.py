"""Team workload on SQLite + the local job runner: `uv run python benchmarks/workload.py [--models DIR]`.

Starts the real API (uvicorn, fresh temp data dir), seeds one project with every *.ifc in DIR (default
~/.cache/axiom-bench from benchmarks/run.py, else the synthetic `clean` fixture), then for each reader
count runs N concurrent readers (dashboard, element pages, findings) while one writer uploads changed
revisions that each run a full ingest + audit. Records read latency p50/p95/max, HTTP errors,
`database is locked` occurrences in the server log, and audit throughput. Writes
benchmarks/RESULTS-workload.md (or `--out FILE`). Input for decision D-57.
"""

from __future__ import annotations

import argparse
import logging
import platform
import socket
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from axiom.api import create_app
from axiom.config import Settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # tests.fixtures for the synthetic fallback
READERS = (1, 4, 8, 16)
ROUND_S = 20.0
V1 = "/api/v1"


class LockCounter(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.locked = 0

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage() + (str(record.exc_info[1]) if record.exc_info else "")
        self.locked += "database is locked" in text


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(data_dir: Path) -> tuple[str, uvicorn.Server]:
    settings = Settings(data_dir=data_dir, db_url=f"sqlite:///{data_dir / 'axiom.db'}", job_timeout_s=600)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(settings), port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base}{V1}/vocab/packs").status_code == 200:
                return base, server
        except httpx.TransportError:
            time.sleep(0.1)
    raise RuntimeError("server did not start")


def _wait(c: httpx.Client, job_id: int) -> dict:
    while True:
        job = c.get(f"{V1}/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.2)


def _upload(c: httpx.Client, model_id: int, path: Path, nonce: int = 0) -> int:
    # a trailing STEP comment changes the hash, so every upload is a real ingest + audit, not a dedup hit
    body = path.read_bytes() + (f"/* workload {nonce} */\n".encode() if nonce else b"")
    r = c.post(
        f"{V1}/models/{model_id}/revisions", files={"file": (path.name, body)}, data={"stage": "unknown"}
    )
    r.raise_for_status()
    return r.json()["job_id"]


def _seed(c: httpx.Client, models: list[Path]) -> tuple[int, list[tuple[int, Path]], list[str]]:
    project = c.post(f"{V1}/projects", json={"name": "Workload"}).json()["id"]
    seeded, read_urls = [], [f"{V1}/projects/{project}/dashboard"]
    for path in models:
        model_id = c.post(f"{V1}/projects/{project}/models", json={"name": path.stem}).json()["id"]
        result = _wait(c, _upload(c, model_id, path))["result"]
        rev, audit = result["revision_id"], result["audit_run_id"]
        read_urls += [f"{V1}/revisions/{rev}/elements?limit=200", f"{V1}/audits/{audit}/findings"]
        seeded.append((model_id, path))
    return project, seeded, read_urls


def _reader(base: str, urls: list[str], stop: threading.Event, lat: list[float], errors: list[int]) -> None:
    with httpx.Client(base_url=base, timeout=60) as c:
        i = 0
        while not stop.is_set():
            t0 = time.perf_counter()
            r = c.get(urls[i % len(urls)])
            lat.append(time.perf_counter() - t0)
            if r.status_code >= 400:
                errors.append(r.status_code)
            i += 1


def _writer(base: str, seeded: list[tuple[int, Path]], stop: threading.Event, done: list[str]) -> None:
    with httpx.Client(base_url=base, timeout=600) as c:
        i = 0
        while not stop.is_set():
            model_id, path = seeded[i % len(seeded)]
            done.append(_wait(c, _upload(c, model_id, path, nonce=time.time_ns()))["status"])
            i += 1


def _round(base: str, readers: int, urls: list[str], seeded: list[tuple[int, Path]]) -> dict:
    stop, lat, errors, jobs = threading.Event(), [], [], []
    threads = [threading.Thread(target=_reader, args=(base, urls, stop, lat, errors)) for _ in range(readers)]
    threads.append(threading.Thread(target=_writer, args=(base, seeded, stop, jobs)))
    for t in threads:
        t.start()
    time.sleep(ROUND_S)
    stop.set()
    for t in threads:
        t.join()
    q = statistics.quantiles(lat, n=20) if len(lat) >= 20 else [max(lat)] * 19
    return {
        "readers": readers,
        "requests": len(lat),
        "rps": len(lat) / ROUND_S,
        "p50_ms": statistics.median(lat) * 1000,
        "p95_ms": q[18] * 1000,
        "max_ms": max(lat) * 1000,
        "http_errors": len(errors),
        "audits_done": jobs.count("done"),
        "audits_error": jobs.count("error"),
    }


def _models(arg: Path | None, tmp: Path) -> list[Path]:
    found = sorted((arg or Path.home() / ".cache" / "axiom-bench").glob("*.ifc"))
    if found:
        return found
    from tests.fixtures.factory import build_fixture  # noqa: PLC0415 - only for the fallback, needs sys.path

    return [build_fixture("clean", tmp)]


def _write(rows: list[dict], models: list[Path], locked: int, out: Path) -> None:
    cols = ("readers", "requests", "rps", "p50_ms", "p95_ms", "max_ms", "http_errors", "audits_done",
            "audits_error")  # fmt: skip
    lines = [
        "# Workload: SQLite + local job runner",
        "",
        f"Machine: {platform.platform()}, Python {platform.python_version()}. Generated by "
        f"`benchmarks/workload.py`; {ROUND_S:.0f} s per row; one writer uploading revisions that queue "
        f"full audits throughout. Models: {', '.join(p.name for p in models)}.",
        "",
        "| " + " | ".join(cols) + " |",
        "|" + "---|" * len(cols),
        *(
            "| " + " | ".join(f"{r[c]:.1f}" if isinstance(r[c], float) else str(r[c]) for c in cols) + " |"
            for r in rows
        ),  # fmt: skip
        "",
        f"`database is locked` in the server log across all rows: **{locked}**.",
        "",
    ]
    out.write_text("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "RESULTS-workload.md")
    args = ap.parse_args()
    locks = LockCounter()
    logging.getLogger().addHandler(locks)
    with tempfile.TemporaryDirectory() as tmp:
        models = _models(args.models, Path(tmp))
        base, server = _serve(Path(tmp) / "data")
        with httpx.Client(base_url=base, timeout=600) as c:
            _, seeded, urls = _seed(c, models)
        rows = [_round(base, n, urls, seeded) for n in READERS]
        server.should_exit = True
    for r in rows:
        print(r)
    _write(rows, models, locks.locked, args.out)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
