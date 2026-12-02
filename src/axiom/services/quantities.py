"""Quantity reports and revision deltas for stored revisions (P07, D-17)."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import Engine

from axiom.quantities import QuantityDelta, QuantityRow, aggregate, geometry_volumes, quantity_delta
from axiom.quantities.geometry import GeometryVolumes
from axiom.quantities.rebar import REBAR_CLASSES, load_rebar_details
from axiom.services.revisions import load_snapshot


def report(
    engine: Engine,
    revision_id: int,
    by: str = "class",
    *,
    geometry: bool = False,
    files_dir: Path | None = None,
    include_suspect: bool = False,
    pset: str | None = None,
    prop: str | None = None,
) -> tuple[QuantityRow, ...]:
    """Qto totals and any geometry measurements available from this run or a previous audit."""
    snap = load_snapshot(engine, revision_id)
    sha = snap.meta.file_sha256
    volumes = volumes_for(sha, files_dir) if geometry else cached_volumes(sha, files_dir)
    ifc = files_dir / f"{sha}.ifc" if files_dir else None
    rebar = (
        load_rebar_details(ifc, snap.meta.length_scale)
        if ifc and any(e.ifc_class in REBAR_CLASSES for e in snap.elements) and ifc.is_file()
        else None
    )
    return aggregate(snap, by, volumes, include_suspect=include_suspect, rebar=rebar, pset=pset, prop=prop)


def delta(
    engine: Engine,
    base: int,
    head: int,
    by: str = "class",
    *,
    geometry: bool = False,
    files_dir: Path | None = None,
    include_suspect: bool = False,
    pset: str | None = None,
    prop: str | None = None,
) -> tuple[QuantityDelta, ...]:
    options = {"geometry": geometry, "files_dir": files_dir, "include_suspect": include_suspect}
    return quantity_delta(
        report(engine, base, by, **options, pset=pset, prop=prop),
        report(engine, head, by, **options, pset=pset, prop=prop),
    )


def volumes_for(file_sha256: str, files_dir: Path | None) -> GeometryVolumes:
    if files_dir is None:
        raise ValueError("files_dir is required for geometry quantities")
    volumes = geometry_volumes(files_dir / f"{file_sha256}.ifc")
    with NamedTemporaryFile(mode="w", dir=files_dir, delete_on_close=False) as tmp:
        json.dump({"volumes": volumes, "surface_areas": volumes.surface_areas}, tmp)
        tmp.close()
        Path(tmp.name).replace(_cache_path(file_sha256, files_dir))
    return volumes


def cached_volumes(file_sha256: str, files_dir: Path | None) -> GeometryVolumes | None:
    path = _cache_path(file_sha256, files_dir) if files_dir else None
    if path is None or not path.exists():
        return None
    data = json.loads(path.read_text())
    return GeometryVolumes(
        {int(k): v for k, v in data.get("volumes", data).items()},
        {int(k): v for k, v in data.get("surface_areas", {}).items()},
    )


def _cache_path(file_sha256: str, files_dir: Path) -> Path:
    return files_dir / f"{file_sha256}.volumes.json"  # content-addressed like the IFC, so never stale
