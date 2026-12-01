"""Benchmark the upload services on a deterministic, synthetic IFC4 building."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import platform
import re
import resource
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.feature
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.guid
import numpy as np

from axiom.config import Settings, load_settings
from axiom.conformance import _peak_mb
from axiom.extract import file_sha256
from axiom.jobs.kinds import _ingest
from axiom.jobs.runner import _execute
from axiom.repo.db import get_engine, migrate
from axiom.services import audits, projects, quantities

log = logging.getLogger(__name__)
MIB = 1024 * 1024
FLOOR_HEIGHT_M = 3.3
ELEVATION_MARKER = 10_000_001.0
FLOOR_TOKENS = re.compile(rb"#(\d+)|10000001\.|@floor@")
STEPS = ("ingest", "schema", "audit", "quantities")
DEFAULT_MARKDOWN = Path(__file__).resolve().parents[1] / "docs/benchmarks/large-models.md"
WORKER_MODULE = __spec__.name if __spec__ else "bench_large"


def _guid(prefix: str, step_id: int) -> str:
    return ifcopenshell.guid.compress(f"{prefix}{step_id:016x}")


def _building() -> tuple[ifcopenshell.file, ifcopenshell.entity_instance, ifcopenshell.entity_instance]:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    model.header.file_name.time_stamp = "2026-01-01T00:00:00"
    project, site, building = (
        ifcopenshell.api.root.create_entity(model, ifc_class=f"Ifc{kind}", name=kind)
        for kind in ("Project", "Site", "Building")
    )
    units = [
        ifcopenshell.api.unit.add_si_unit(model, unit_type=kind)
        for kind in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")
    ]
    ifcopenshell.api.unit.assign_unit(model, units=units).Units = units
    context = ifcopenshell.api.context.add_context(model, context_type="Model")
    body = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=context
    )
    for parent, child in ((project, site), (site, building)):
        ifcopenshell.api.aggregate.assign_object(model, products=[child], relating_object=parent)
        ifcopenshell.api.geometry.edit_object_placement(model, product=child)
    return model, building, body


def _solid(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    product: ifcopenshell.entity_instance,
    origin: tuple[float, float, float],
    size: tuple[float, float, float],
) -> None:
    width, length, height = size
    profile = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=width, YDim=length)
    shape = ifcopenshell.api.geometry.add_profile_representation(
        model, context=body, profile=profile, depth=height
    )
    ifcopenshell.api.geometry.assign_representation(model, product=product, representation=shape)
    matrix = np.eye(4)
    matrix[:3, 3] = origin
    ifcopenshell.api.geometry.edit_object_placement(model, product=product, matrix=matrix)


def _product(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    storey: ifcopenshell.entity_instance,
    kind: str,
    name: str,
    *,
    origin: tuple[float, float, float],
    size: tuple[float, float, float],
    values: dict[str, float],
) -> ifcopenshell.entity_instance:
    product = ifcopenshell.api.root.create_entity(model, ifc_class=f"Ifc{kind}", name=name)
    ifcopenshell.api.spatial.assign_container(model, products=[product], relating_structure=storey)
    _solid(model, body, product, origin, size)
    pset = ifcopenshell.api.pset.add_pset(model, product=product, name=f"Pset_{kind}Common")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Reference": name})
    qto = ifcopenshell.api.pset.add_qto(model, product=product, name=f"Qto_{kind}BaseQuantities")
    ifcopenshell.api.pset.edit_qto(model, qto=qto, properties=values)
    return product


def _floor(
    model: ifcopenshell.file,
    building: ifcopenshell.entity_instance,
    body: ifcopenshell.entity_instance,
) -> ifcopenshell.entity_instance:
    storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level @floor@")
    element_placement = ifcopenshell.api.geometry.edit_object_placement(model, product=storey)
    element_placement.PlacementRelTo = building.ObjectPlacement
    _product(
        model,
        body,
        storey,
        "Slab",
        "Floor slab",
        origin=(6.0, 4.0, -0.25),
        size=(12.0, 8.0, 0.25),
        values={"GrossArea": 96.0, "NetArea": 96.0, "GrossVolume": 24.0, "NetVolume": 24.0},
    )
    _frame(model, body, storey)
    walls = []
    for i, (x, y, dx, dy) in enumerate(
        ((6.0, 0.1, 12.0, 0.2), (6.0, 7.9, 12.0, 0.2), (0.1, 4.0, 0.2, 7.6), (11.9, 4.0, 0.2, 7.6))
    ):
        volume = dx * dy * 3.0
        wall = _product(
            model,
            body,
            storey,
            "Wall",
            f"Wall {i + 1}",
            origin=(x, y, 0.0),
            size=(dx, dy, 3.0),
            values={
                "Length": max(dx, dy),
                "GrossVolume": volume,
                "NetVolume": volume - (0.9 * 0.2 * 2.1 if i == 0 else 0.0),
            },
        )
        walls.append(wall)
    _door(model, body, storey, walls[0])
    # Update the storey placement after authoring products in its local coordinates.
    element_placement.RelativePlacement.Location.Coordinates = (0.0, 0.0, ELEVATION_MARKER)
    storey.Elevation = ELEVATION_MARKER
    containment = storey.ContainsElements[0]
    containment.RelatedElements = sorted(containment.RelatedElements, key=lambda product: product.id())
    return storey


def _frame(
    model: ifcopenshell.file, body: ifcopenshell.entity_instance, storey: ifcopenshell.entity_instance
) -> None:
    for i, (x, y) in enumerate(((0.4, 0.4), (11.6, 0.4), (0.4, 7.6), (11.6, 7.6)), 1):
        _product(
            model,
            body,
            storey,
            "Column",
            f"Column {i}",
            origin=(x, y, 0.0),
            size=(0.4, 0.4, 2.85),
            values={"Length": 2.85, "NetVolume": 0.4 * 0.4 * 2.85},
        )
    beams = ((6.0, 0.4, 11.6, 0.3), (6.0, 7.6, 11.6, 0.3), (0.4, 4.0, 0.3, 6.8), (11.6, 4.0, 0.3, 6.8))
    for i, (x, y, dx, dy) in enumerate(beams, 1):
        _product(
            model,
            body,
            storey,
            "Beam",
            f"Beam {i}",
            origin=(x, y, 2.85),
            size=(dx, dy, 0.45),
            values={"Length": max(dx, dy), "NetVolume": dx * dy * 0.45},
        )


def _door(
    model: ifcopenshell.file,
    body: ifcopenshell.entity_instance,
    storey: ifcopenshell.entity_instance,
    wall: ifcopenshell.entity_instance,
) -> None:
    opening = ifcopenshell.api.root.create_entity(model, ifc_class="IfcOpeningElement", name="Door opening")
    _solid(model, body, opening, (6.0, 0.1, 0.0), (0.9, 0.2, 2.1))
    ifcopenshell.api.feature.add_feature(model, feature=opening, element=wall)
    door = _product(
        model,
        body,
        storey,
        "Door",
        "Entrance door",
        origin=(6.0, 0.1, 0.0),
        size=(0.9, 0.05, 2.1),
        values={"Width": 0.9, "Height": 2.1, "Area": 0.9 * 2.1},
    )
    door.OverallWidth, door.OverallHeight = 0.9, 2.1
    ifcopenshell.api.feature.add_filling(model, opening=opening, element=door)


def _floor_chunk(
    template: list[tuple[int, bytes]],
    boundary: int,
    offset: int,
    floor: int,
    prefix: str,
) -> bytes:
    elevation = f"{floor * FLOOR_HEIGHT_M:.1f}".encode()
    floor_name = str(floor + 1).encode()

    def substitute(match: re.Match[bytes]) -> bytes:
        if raw_id := match[1]:
            step_id = int(raw_id)
            return f"#{step_id + offset}".encode() if step_id > boundary else match[0]
        return floor_name if match[0] == b"@floor@" else elevation

    parts = []
    for entity_id, line in template:
        rendered = FLOOR_TOKENS.sub(substitute, line)
        if b"'!guid!'" in line:
            rendered = rendered.replace(b"'!guid!'", f"'{_guid(prefix, entity_id + offset)}'".encode())
        parts.append(rendered)
    return b"".join(parts)


def _building_relation(step_id: int, prefix: str, building_id: int) -> bytes:
    return f"#{step_id}=IFCRELAGGREGATES('{_guid(prefix, step_id)}',$,$,$,#{building_id},(".encode()


def build_model(path: Path, target_bytes: int, seed: int) -> int:
    """Stream whole storeys up to the byte budget without holding a large IFC graph in memory."""
    model, building, body = _building()
    prefix = hashlib.sha256(str(seed).encode()).hexdigest()[:16]
    for entity in model.by_type("IfcRoot"):
        entity.GlobalId = _guid(prefix, entity.id())
    shared, _, footer = model.to_string().rpartition("ENDSEC;")
    footer = b"));\nENDSEC;" + footer.encode()
    boundary = max(entity.id() for entity in model)
    storey = _floor(model, building, body)
    for entity in model.by_type("IfcRoot"):
        if entity.id() > boundary:
            entity.GlobalId = "!guid!"
    template = [
        (entity.id(), (entity.to_string() + ";\n").encode()) for entity in model if entity.id() > boundary
    ]
    stride = max(entity_id for entity_id, _ in template) - boundary
    refs = bytearray()
    floor = 0
    with path.open("wb") as stream:
        stream.write(shared.encode())
        while True:
            offset = floor * stride
            source = _floor_chunk(template, boundary, offset, floor, prefix)
            ref = ("," if floor else "") + f"#{storey.id() + offset}"
            relation = _building_relation(boundary + offset + stride + 1, prefix, building.id())
            if (
                stream.tell() + len(source) + len(relation) + len(refs) + len(ref) + len(footer)
                > target_bytes
            ):
                break
            stream.write(source)
            refs.extend(ref.encode())
            floor += 1
        if not floor:
            raise ValueError("target size is too small for one storey")
        stream.write(_building_relation(boundary + floor * stride + 1, prefix, building.id()))
        stream.write(refs)
        stream.write(footer)
    return floor


def _save_step(directory: Path, name: str, data: dict[str, Any]) -> None:
    path = directory / f"{name}.json"
    scratch = path.with_suffix(".part")
    scratch.write_text(json.dumps(data), encoding="utf-8")
    scratch.replace(path)


@contextmanager
def _measure(directory: Path, name: str) -> Iterator[dict[str, Any]]:
    started = time.perf_counter()
    _save_step(directory, name, {"status": "running", "started": started})
    details: dict[str, Any] = {}
    completed = False
    try:
        yield details
        completed = True
    finally:
        _save_step(
            directory,
            name,
            {
                "status": "completed" if completed else "error",
                "wall_seconds": round(time.perf_counter() - started, 6),
                "peak_rss_mb": _peak_mb(),
                **details,
            },
        )


def _pipeline(payload: dict[str, Any], settings: Settings) -> dict[str, int]:
    engine = get_engine(settings.db_url)
    sha, model_id = payload["sha"], payload["model_id"]
    directory = settings.data_dir
    with _measure(directory, "ingest") as details:
        details["address_space_limit_applied"] = (
            resource.getrlimit(resource.RLIMIT_AS)[0] == settings.job_mem_mb * MIB
        )
        ingested = _ingest(engine, model_id, settings.files_dir / f"{sha}.ifc", settings.files_dir)

    # Time the real schema call inside run_audit so MHI uses the production schema result.
    check_schema = audits.run_schema_check

    def measured_schema(*args: Any, **kwargs: Any) -> tuple[Any, dict[str, Any]]:
        with _measure(directory, "schema") as schema:
            schema["peak_rss_mb"] = None
            findings, record = check_schema(*args, **kwargs)
            schema.update(
                status=record["status"],
                assertions_total=record["assertions_total"],
                peak_rss_mb=record["resources"].get("peak_rss_mb"),
                error=record["error"],
            )
        return findings, record

    with _measure(directory, "audit") as details, patch.object(audits, "run_schema_check", measured_schema):
        audit = audits.run_audit(engine, ingested.revision_id, files_dir=settings.files_dir)
        details.update(mhi_score=audit.mhi.score, finding_count=len(audit.findings))
    return {"revision_id": ingested.revision_id}


def _quantities(payload: dict[str, int], settings: Settings) -> dict[str, int]:
    with _measure(settings.data_dir, "quantities") as details:
        engine = get_engine(settings.db_url)
        rows = quantities.report(engine, payload["revision_id"], files_dir=settings.files_dir)
        details["row_count"] = len(rows)
    return {}


def _read_step(directory: Path, name: str, error: str | None) -> dict[str, Any]:
    path = directory / f"{name}.json"
    if not path.exists():
        return {"status": "skipped", "wall_seconds": None, "peak_rss_mb": None}
    step = json.loads(path.read_text(encoding="utf-8"))
    if step["status"] == "running":
        return {
            "status": "error",
            "wall_seconds": round(time.perf_counter() - step["started"], 6),
            "peak_rss_mb": None,
            "error": error,
        }
    if step["status"] == "error" and not step.get("error"):
        step["error"] = error
    return step


def _run_worker(
    worker: str,
    payload: dict[str, Any],
    settings: Settings,
    first_step: str,
) -> tuple[dict | None, str | None]:
    started = time.perf_counter()
    value, error = _execute(f"{WORKER_MODULE}:{worker}", payload, settings)
    if error and not (settings.data_dir / f"{first_step}.json").exists():
        _save_step(
            settings.data_dir,
            first_step,
            {
                "status": "error",
                "wall_seconds": round(time.perf_counter() - started, 6),
                "peak_rss_mb": None,
                "error": error,
            },
        )
    return value, error


def _benchmark(directory: Path, target_mb: int, seed: int) -> dict[str, Any]:
    settings = replace(load_settings(), data_dir=directory, db_url=f"sqlite:///{directory / 'benchmark.db'}")
    settings.files_dir.mkdir()
    source = directory / "model.ifc"
    storeys = build_model(source, target_mb * MIB, seed)
    size, sha = source.stat().st_size, file_sha256(source)
    source.rename(settings.files_dir / f"{sha}.ifc")
    engine = get_engine(settings.db_url)
    migrate(engine)
    model_id = projects.ensure_model(engine, "Benchmark", "Synthetic building")
    engine.dispose()
    log.info("Benchmarking %s bytes across %s storeys", size, storeys)
    revision, pipeline_error = _run_worker(
        "_pipeline", {"model_id": model_id, "sha": sha}, settings, "ingest"
    )
    quantities_error = None
    if revision is not None and pipeline_error is None:
        _, quantities_error = _run_worker("_quantities", revision, settings, "quantities")
    steps = {
        name: _read_step(directory, name, quantities_error if name == "quantities" else pipeline_error)
        for name in STEPS
    }
    audit, schema = steps["audit"], steps["schema"]
    if audit["wall_seconds"] is not None and schema["wall_seconds"] is not None:
        audit["wall_seconds"] = round(max(0.0, audit["wall_seconds"] - schema["wall_seconds"]), 6)
    error = pipeline_error or quantities_error
    return {
        "status": "error"
        if error or any(step["status"] != "completed" for step in steps.values())
        else "completed",
        "error": error,
        "target_mb": target_mb,
        "actual_bytes": size,
        "storeys": storeys,
        "seed": seed,
        "ifc_sha256": sha,
        "platform": f"{platform.system()} {platform.machine()}",
        "python": platform.python_version(),
        "ifcopenshell": ifcopenshell.version,
        "job_mem_mb": settings.job_mem_mb,
        "job_timeout_s": settings.job_timeout_s,
        "steps": steps,
    }


def _append_row(path: Path, result: dict[str, Any]) -> None:
    cells = [str(result[key]) for key in ("target_mb", "actual_bytes", "seed", "storeys", "platform")]
    cap = result["steps"]["ingest"].get("address_space_limit_applied")
    cells.append(
        f"{result['job_mem_mb']} MiB ({'applied' if cap else 'unavailable' if cap is False else 'unknown'})"
    )
    for step in result["steps"].values():
        seconds, rss = step["wall_seconds"], step["peak_rss_mb"]
        timing = f"{seconds:.3f} s" if seconds is not None else "—"
        memory = f"{rss:.1f} MB" if rss is not None else "—"
        cells.append(f"{timing} / {memory} ({step['status']})")
    errors = dict.fromkeys(
        str(e) for e in (result["error"], *(s.get("error") for s in result["steps"].values())) if e
    )
    status = ": ".join((result["status"], "; ".join(errors))) if errors else result["status"]
    cells.append(" ".join(status.split()).replace("|", r"\|"))
    with path.open("a", encoding="utf-8") as document:
        document.write("| " + " | ".join(cells) + " |\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-mb", type=int, choices=(1, 50, 200, 500), required=True, help="IFC size in MiB"
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=Path("large-models.json"))
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    args = parser.parse_args()
    if args.output.resolve() == args.markdown.resolve():
        parser.error("JSON output and markdown results must use different paths")
    logging.basicConfig(level=logging.INFO)
    with tempfile.TemporaryDirectory(prefix="axiom-bench-large-") as temp:
        result = _benchmark(Path(temp), args.target_mb, args.seed)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    _append_row(args.markdown, result)
    log.info("Benchmark %s. JSON written to %s", result["status"], args.output)
    return int(result["status"] != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
