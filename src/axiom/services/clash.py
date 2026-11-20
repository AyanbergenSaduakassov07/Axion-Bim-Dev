"""Clash runs across the latest revision of every model in a project (P18 §5 and P18b C1).

Pairs are cross-model only: clashes inside one discipline model are its author's business and mostly
intended joins. A project needs at least two models with a revision, and their georeferencing must not
disagree (the coordination check), or the run is stored as `not_evaluated` with the reason.
"""

from __future__ import annotations

import logging
import time
from itertools import combinations
from pathlib import Path
from typing import Literal

import ifcopenshell
from sqlalchemy import Engine

from axiom.clash import Clearance, check_clearance, clash_clearance, clash_tree
from axiom.jobs.runner import GENERIC_ERROR
from axiom.repo import browse as browse_repo
from axiom.repo import clash as repo
from axiom.report.bcf import clash_to_bcf
from axiom.services.coordination import project_coordination

log = logging.getLogger(__name__)
ENGINE = "ifcopenshell-tree"
CLEARANCE_ENGINE = "ifcopenshell-tree-clearance"
DEFAULT_TOLERANCE_M = 0.010
MAX_TOLERANCE_M = 0.5


def project_of_model(engine: Engine, model_id: int) -> int:
    with engine.connect() as conn:
        model = browse_repo.get_model(conn, model_id)
    if model is None:
        raise LookupError(f"model {model_id} not found")
    return model.project_id


def check_tolerance(tolerance_m: float) -> None:
    if not 0 <= tolerance_m <= MAX_TOLERANCE_M:
        raise ValueError(f"clash tolerance must be between 0 and {MAX_TOLERANCE_M} m")


def run(
    engine: Engine,
    project_id: int,
    files_dir: Path,
    tolerance_m: float = DEFAULT_TOLERANCE_M,
    *,
    mode: Literal["hard", "clearance"] = "hard",
    clearance_m: float | None = None,
) -> int:
    """Run the check and store it. Returns the clash run id."""
    check_tolerance(tolerance_m)
    clearance_m = check_clearance(clearance_m) if mode == "clearance" else None
    started = time.perf_counter()
    coordination = project_coordination(engine, project_id)
    latest = [(m["revision_id"], m["name"]) for m in coordination["models"] if m["revision_id"]]
    georef = next(c for c in coordination["checks"] if c["check"] == "georeferencing")
    status, reason, results = "done", None, []
    if len(latest) < 2:
        status, reason = "not_evaluated", "needs the latest revision of at least two models"
    elif georef["status"] == "fail":
        status, reason = "not_evaluated", "the models' georeferencing differs"
    else:
        try:
            results = _clash(engine, [rev for rev, _ in latest], files_dir, tolerance_m, clearance_m)
        except Exception:
            log.exception("clash run failed for project %s", project_id)
            status, reason = "error", GENERIC_ERROR
    values = {
        "project_id": project_id,
        "tolerance_m": tolerance_m,
        "mode": mode,
        "clearance_m": clearance_m,
        "status": status,
        "reason": reason,
        "revision_ids": [rev for rev, _ in latest],
        "engine": CLEARANCE_ENGINE if mode == "clearance" else ENGINE,
        "duration_s": time.perf_counter() - started,
    }
    with engine.begin() as conn:
        return repo.insert_run(conn, values, results)


def _clash(
    engine: Engine, revision_ids: list[int], files_dir: Path, tolerance_m: float, clearance_m: float | None
) -> list[dict]:
    with engine.connect() as conn:
        shas = [browse_repo.get_revision(conn, rev).file_sha256 for rev in revision_ids]
    files = [ifcopenshell.open(str(files_dir / f"{sha}.ifc")) for sha in shas]
    classes = [{e.GlobalId: e.is_a() for e in f.by_type("IfcElement")} for f in files]
    check, threshold_m = (clash_tree, tolerance_m) if clearance_m is None else (clash_clearance, clearance_m)
    results = []
    for i, j in combinations(range(len(files)), 2):
        for hit in check(files[i], files[j], threshold_m):
            a, b = (hit.a, hit.b) if hit.a in classes[i] and hit.b in classes[j] else (hit.b, hit.a)
            x, y, z = hit.point
            results.append(
                {
                    "a_revision_id": revision_ids[i],
                    "a_global_id": a,
                    "a_ifc_class": classes[i][a],
                    "b_revision_id": revision_ids[j],
                    "b_global_id": b,
                    "b_ifc_class": classes[j][b],
                    "depth_m": 0.0 if isinstance(hit, Clearance) else hit.depth_m,
                    "distance_m": hit.distance_m if isinstance(hit, Clearance) else None,
                    "x": x,
                    "y": y,
                    "z": z,
                }
            )
    return results


def list_runs(engine: Engine, project_id: int) -> list[dict]:
    with engine.connect() as conn:
        return [r._asdict() for r in repo.list_runs(conn, project_id)]


def get_run(engine: Engine, run_id: int) -> dict:
    with engine.connect() as conn:
        row = repo.get_run(conn, run_id)
    if row is None:
        raise LookupError(f"clash run {run_id} not found")
    return row._asdict()


def results(engine: Engine, run_id: int, *, offset: int, limit: int) -> dict:
    get_run(engine, run_id)
    with engine.connect() as conn:
        items = [r._asdict() for r in repo.list_results(conn, run_id, offset, limit)]
        total = repo.count_results(conn, run_id)
    return {"total": total, "offset": offset, "limit": limit, "items": items}


def bcf(engine: Engine, run_id: int) -> bytes:
    run_row = get_run(engine, run_id)
    with engine.connect() as conn:
        items = [r._asdict() for r in repo.list_results(conn, run_id, 0, None)]
        project = browse_repo.get_project(conn, run_row["project_id"])
    return clash_to_bcf(project.name, run_row, items)
