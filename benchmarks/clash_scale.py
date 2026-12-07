"""Run the production clash job on a synthetic IFC federation of a requested size."""

from __future__ import annotations

import argparse
import logging
import platform
import re
import resource
import sys
import tempfile
from itertools import combinations
from math import comb
from pathlib import Path
from time import perf_counter
from typing import Any
from unittest.mock import patch

import ifcopenshell
from sqlalchemy import Engine

from axiom.config import Settings
from axiom.extract import file_sha256
from axiom.extract.snapshot import RevisionMeta, Snapshot
from axiom.jobs.kinds import clash_check
from axiom.jobs.runner import _execute
from axiom.repo.db import get_engine, migrate
from axiom.repo.revisions import insert_snapshot
from axiom.services import clash, projects
from tests.fixtures.clash_factory import _extrude, _model, _rectangle
from tests.fixtures.factory import stable_guid

MIB = 1024 * 1024
GRID_WIDTH = 1024
OFFSET = (0.7, 0.1, 0.2)
RESULTS = Path(__file__).with_name("RESULTS-clash-scale.md")
STEP_ID = re.compile(r"#(\d+)")
log = logging.getLogger(__name__)


def _element_template(model_index: int) -> tuple[str, str, str, int, int]:
    """Serialize one fixture solid, with the project, units and profile shared across copies."""
    model, body = _model()
    model.header.file_name.time_stamp = "2026-01-01T00:00:00"
    model.by_type("IfcProject")[0].GlobalId = stable_guid(f"clash-scale-project-{model_index}")
    profile = _rectangle(model, 1.0, 1.0)
    head, _, tail = model.to_string().rpartition("ENDSEC;")
    boundary = max(entity.id() for entity in model)
    kind = "IfcDuctSegment" if model_index % 2 else "IfcBeam"
    _extrude(model, body, kind, "Element", profile, origin=(10000001.0, 10000002.0, 10000003.0), depth=1.0)
    model.by_type("IfcElement")[0].GlobalId = "{guid}"
    entities = [entity for entity in model if entity.id() > boundary]
    source = "".join(f"{entity.to_string()};\n" for entity in entities)

    def renumber(match: re.Match[str]) -> str:
        entity_id = int(match[1])
        return f"#{{{entity_id - boundary - 1}}}" if entity_id > boundary else match[0]

    template = STEP_ID.sub(renumber, source)
    for coordinate, marker in zip("xyz", ("10000001.", "10000002.", "10000003."), strict=True):
        template = template.replace(marker, "{" + coordinate + "}")
    return head, template, "ENDSEC;" + tail, boundary + 1, max(e.id() for e in entities) - boundary


def _write_model(path: Path, target_bytes: int, index: int, models: int) -> int:
    head, template, tail, first_id, stride = _element_template(index)
    planted = [
        (cell, OFFSET if index == b else (0.0, 0.0, 0.0))
        for cell, (a, b) in enumerate(combinations(range(models), 2))
        if index in (a, b)
    ]
    cells = comb(models, 2)
    # Stream one solid at a time so even a gigabyte of IFC does not accumulate in the generator.
    with path.open("wb") as stream:
        stream.write(head.encode())
        count = 0
        while count < len(planted) or stream.tell() + len(tail) < target_bytes:
            if count < len(planted):
                cell, (dx, dy, z) = planted[count]
            else:
                cell = cells + index + (count - len(planted)) * models
                dx, dy, z = 0.0, 0.0, 0.0
            y, x = divmod(cell, GRID_WIDTH)
            start = first_id + count * stride
            stream.write(
                template.format(
                    *range(start, start + stride),
                    guid=stable_guid(f"clash-scale-{index}-{count}"),
                    x=3 * x + dx,
                    y=3 * y + dy,
                    z=z,
                ).encode()
            )
            count += 1
        stream.write(tail.encode())
    return count


def _register_model(engine: Engine, project_id: int, source: Path, index: int, size: int) -> None:
    sha = file_sha256(source)
    source.rename(source.with_name(f"{sha}.ifc"))
    model_id = projects.create_model(engine, project_id, f"Synthetic model {index + 1}")
    meta = RevisionMeta(
        schema_name="IFC4",
        length_scale=1.0,
        units={"LENGTHUNIT": "METRE"},
        authoring_app=None,
        project_name="Clash scale",
        georef=None,
        file_sha256=sha,
        file_size=size,
        has_grid_axes=False,
    )
    # The clash job reads the IFC directly. Seed revision metadata without running upload extraction.
    with engine.begin() as conn:
        insert_snapshot(conn, model_id, Snapshot(meta=meta, spatial=(), elements=()))


def _generate(settings: Settings, target_bytes: int, models: int) -> tuple[int, int, int]:
    settings.files_dir.mkdir()
    engine = get_engine(settings.db_url)
    try:
        migrate(engine)
        project_id = projects.create_project(engine, "Clash scale")
        total_bytes = elements = 0
        quota, remainder = divmod(target_bytes, models)
        for index in range(models):
            source = settings.files_dir / f"model-{index}.ifc"
            elements += _write_model(source, quota + (index < remainder), index, models)
            size = source.stat().st_size
            total_bytes += size
            _register_model(engine, project_id, source, index, size)
        return project_id, total_bytes, elements
    finally:
        engine.dispose()


def _measure_job(payload: dict[str, Any], settings: Settings) -> dict[str, Any]:
    open_s = 0.0
    open_ifc = ifcopenshell.open

    def timed_open(path: str) -> ifcopenshell.file:
        nonlocal open_s
        started = perf_counter()
        try:
            return open_ifc(path)
        finally:
            open_s += perf_counter() - started

    started = perf_counter()
    with patch.object(ifcopenshell, "open", timed_open):
        job = clash_check(payload, settings)
    mesh_clash_s = perf_counter() - started - open_s
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    engine = get_engine(settings.db_url)
    try:
        run = clash.get_run(engine, job["clash_run_id"])
    finally:
        engine.dispose()
    return {
        "pairs": len(run["model_pairs"]),
        "hits": run["result_count"],
        "open_s": open_s,
        "mesh_clash_s": mesh_clash_s,
        "peak_rss_mib": peak_rss / (MIB if sys.platform == "darwin" else 1024),
        "address_limit": resource.getrlimit(resource.RLIMIT_AS)[0] == settings.job_mem_mb * MIB,
        "error": (run["reason"] or run["status"]) if run["status"] != "done" else None,
    }


def _metric(value: float | int | None) -> str:
    return "—" if value is None else f"{value:.3f}" if isinstance(value, float) else str(value)


def _benchmark(settings: Settings, target_mb: int, models: int) -> tuple[str, str, bool]:
    started = perf_counter()
    project_id, size, elements = _generate(settings, target_mb * MIB, models)
    generate_s = perf_counter() - started
    log.info("Generated %.3f MiB across %d IFCs (%d elements)", size / MIB, models, elements)
    started = perf_counter()
    result, error = _execute(
        "benchmarks.clash_scale:_measure_job",
        {"project_id": project_id, "tolerance_m": clash.DEFAULT_TOLERANCE_M},
        settings,
    )
    job_s = perf_counter() - started
    result = result or {}
    pairs, hits, rss = (result.get(key) for key in ("pairs", "hits", "peak_rss_mib"))
    planted = comb(models, 2)
    memory = "—" if rss is None else "PASS" if rss <= settings.job_mem_mb else "FAIL"
    timeout = "PASS" if job_s <= settings.job_timeout_s else "FAIL"
    error = error or result.get("error")
    if error:
        log.error("Clash job failed: %s", error)
    passed = not error and memory == timeout == "PASS" and pairs == hits == planted
    cells = (
        target_mb,
        size / MIB,
        models,
        elements,
        pairs,
        hits,
        planted,
        generate_s,
        result.get("open_s"),
        result.get("mesh_clash_s"),
        job_s,
        rss,
    )
    row = "| " + " | ".join([*map(_metric, cells), memory, timeout, "PASS" if passed else "FAIL"]) + " |"
    enforced = {True: "applied", False: "unavailable"}.get(result.get("address_limit"), "unknown")
    environment = (
        f"Environment ({target_mb} MiB) — Python {platform.python_version()}, "
        f"IfcOpenShell {ifcopenshell.version}, "
        f"{platform.system()} {platform.release()} {platform.machine()}, address-space limit {enforced}."
    )
    return row, environment, passed


def _write_results(out: Path, target_mb: int, row: str, environment: str, settings: Settings) -> None:
    old = out.read_text(encoding="utf-8").splitlines() if out.exists() else []
    rows = {int(match[1]): line for line in old if (match := re.match(r"\| (\d+) \|", line))}
    environments = {
        int(match[1]): line for line in old if (match := re.match(r"Environment \((\d+) MiB\)", line))
    }
    rows[target_mb], environments[target_mb] = row, environment
    lines = [
        "# Federation clash scale benchmark",
        "",
        "The production job checks every unordered model pair for hard clashes "
        f"at {clash.DEFAULT_TOLERANCE_M:g} m tolerance. The federation alternates beam and duct models "
        "with rectangular extrusions and one planted overlap per model pair. File sizes and RSS use MiB.",
        "",
        f"The job limits are {settings.job_mem_mb:,} MiB and {settings.job_timeout_s:g} s. "
        "Job time includes worker startup and shutdown. Mesh + clash includes service and persistence time "
        "after subtracting IFC opens. Generation includes seeding the temporary database. "
        "A dash indicates an unavailable measurement.",
        "",
        "| Target MiB | Total MiB | Models | Elements | Model pairs | Hits | Planted | Generate s | Open s | "
        "Mesh + clash s | Job s | Peak RSS MiB | RSS cap | Timeout | Outcome |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
        *(rows[target] for target in sorted(rows)),
        "",
        "\n\n".join(environments[target] for target in sorted(environments)),
        "",
        f"Reproduce with `uv run python -m benchmarks.clash_scale --target-mb {min(rows)}` "
        "from the repo root. Set `--target-mb` and `--models` to the values in the row.",
        "",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-mb", required=True, type=int, help="minimum summed IFC size in MiB")
    parser.add_argument("--models", type=int, default=4)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    if args.target_mb < 1 or args.models < 2:
        parser.error("--target-mb must be positive and --models must be at least 2")

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with tempfile.TemporaryDirectory(prefix="axiom-clash-scale-") as temp:
        directory = Path(temp)
        settings = Settings(data_dir=directory, db_url=f"sqlite:///{directory / 'benchmark.db'}")
        row, environment, passed = _benchmark(settings, args.target_mb, args.models)
        _write_results(args.out, args.target_mb, row, environment, settings)
    log.info("%s\n%s", environment, row)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
