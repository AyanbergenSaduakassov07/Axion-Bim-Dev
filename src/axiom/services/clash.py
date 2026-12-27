"""Clash runs across the latest revision of every model in a project (P18 §5 and P18b C1).

By default pairs are cross-model. A pair (m, m) in `model_pairs` runs inside one model, between two class
selections (`a_classes`, `b_classes`); an element never pairs with itself, and two parts of one aggregate
never pair. The default run needs at least two models with a revision, and their georeferencing must not
disagree (the coordination check), or the run is stored as `not_evaluated` with the reason.
"""

from __future__ import annotations

import hashlib
import logging
import os
import pickle  # noqa: S403 - only for our own clash worker's stdout
import subprocess  # noqa: S404
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from functools import partial
from itertools import chain, combinations
from pathlib import Path
from tempfile import TemporaryFile
from threading import Lock
from typing import Literal, NotRequired, TypedDict

import ifcopenshell
import ifcopenshell.util.system
from ifcopenshell.util.element import get_aggregate, get_container
from ifcopenshell.util.representation import get_representations_iter
from sqlalchemy import Engine

from axiom.clash import Clash, Clearance, OnSkip, check_clearance, clash_clearance, clash_tree, mesh_cache
from axiom.clash.insulation import clash_insulated
from axiom.clash.openings import clash_openings
from axiom.clash.zones import clash_zones
from axiom.coordination import ModelFacts, check
from axiom.jobs.runner import GENERIC_ERROR
from axiom.repo import browse as browse_repo
from axiom.repo import clash as repo
from axiom.repo import issues as issues_repo
from axiom.report.bcf import clash_to_bcf
from axiom.services import issues
from axiom.services.coordination import project_coordination

log = logging.getLogger(__name__)
ENGINE = "ifcopenshell-tree"
CLEARANCE_ENGINE = "ifcopenshell-tree-clearance"
ZONES_ENGINE = "ifcopenshell-tree-zones"
OPENINGS_ENGINE = "openings-v1"
DEFAULT_TOLERANCE_M = 0.010
SITE_GAP_WARN_M = 1000.0  # sites of one building further apart than this are a placement error
MAX_TOLERANCE_M = 0.5
MAX_SKIPPED = 200
MAX_RESOLVED = 500
MAX_ISSUES = 500  # clashes turned into issues per request
NO_ELEMENT_PAIRS = "no_element_pairs"  # reason codes; the web translates them
UNSUPPORTED_CLASSES = "unsupported_classes"
DEFAULT_IGNORE_RULES = (
    {"a_class": "IfcCovering", "b_class": "*"},
    {"a_class": "IfcFurnishingElement", "b_class": "*"},
)
GroupBy = Literal["element", "storey", "class_pair", "system"]
ClashStatus = Literal["new", "active", "approved"]
ClashMode = Literal["hard", "clearance", "zones", "openings"]
_DIRECTED_MODES = ("zones", "openings")
# shortcut: on-disk size as a memory proxy. In-process runs peak near 9 MiB RSS per IFC MiB
# (benchmarks/RESULTS-clash-scale.md), so 700 MiB stays under the 8 GiB job cap.
# Isolated workers use the same budget when deciding how many models to retain.
# AXIOM_CLASH_ISOLATE_MB overrides it (0 isolates every run).
ISOLATE_ABOVE_MB = 700


class PairSetting(TypedDict):
    a_model_id: int
    b_model_id: int
    tolerance_m: float
    clearance_m: NotRequired[float | None]
    responsible: NotRequired[str | None]
    insulation: NotRequired[bool | None]
    zone_names: NotRequired[list[str] | None]


def project_of_model(engine: Engine, model_id: int) -> int:
    with engine.connect() as conn:
        model = browse_repo.get_model(conn, model_id)
    if model is None:
        raise LookupError(f"model {model_id} not found")
    return model.project_id


def check_tolerance(tolerance_m: float) -> None:
    if not 0 <= tolerance_m <= MAX_TOLERANCE_M:
        raise ValueError(f"clash tolerance must be between 0 and {MAX_TOLERANCE_M} m")


def _resolve_pairs(
    model_ids: Iterable[int], pairs: list[tuple[int, int]] | None, *, preserve_sides: bool = False
) -> list[tuple[int, int]]:
    ids = set(model_ids)
    if pairs is None:
        return list(combinations(sorted(ids), 2))
    if not pairs:  # an empty run would become the "previous" run and reset every status to new
        raise ValueError("model_pairs must name at least one pair; omit it to check every pair")
    resolved = set()
    for a, b in pairs:
        if a not in ids or b not in ids:
            raise ValueError("each pair must name two distinct project models with revisions")
        resolved.add((a, b) if preserve_sides else (min(a, b), max(a, b)))
    return sorted(resolved)


def validate_model_pairs(
    engine: Engine, project_id: int, pairs: list[tuple[int, int]], *, mode: ClashMode = "hard"
) -> None:
    with engine.connect() as conn:
        _resolve_pairs(
            repo.model_ids_with_revisions(conn, project_id), pairs, preserve_sides=mode in _DIRECTED_MODES
        )


class InvalidZoneNames(ValueError):
    """A zone filter was supplied without usable globs."""


def validate_zone_names(zone_names: list[str] | None) -> None:
    if zone_names is not None and (not zone_names or any(not glob.strip() for glob in zone_names)):
        raise InvalidZoneNames("zone_names must contain at least one glob and must not contain blank globs")


def validate_pair_settings(
    engine: Engine,
    project_id: int,
    settings: list[PairSetting] | None,
    *,
    mode: ClashMode,
    model_pairs: list[tuple[int, int]] | None = None,
) -> dict[tuple[int, int], PairSetting]:
    if settings is not None and mode == "openings":
        raise ValueError("pair_settings is not supported in openings mode")
    if not settings:
        return {}
    with engine.connect() as conn:
        model_ids = {model.id for model in browse_repo.list_models(conn, project_id)}
    directed_pairs = (
        {tuple(pair) for pair in model_pairs} if mode == "zones" and model_pairs is not None else None
    )
    indexed = {}
    for setting in settings:
        a, b = setting["a_model_id"], setting["b_model_id"]
        if a not in model_ids or b not in model_ids:
            raise ValueError("pair_settings must name models in the project")
        pair = (a, b) if mode == "zones" else (min(a, b), max(a, b))
        if directed_pairs is not None and pair not in directed_pairs:
            raise ValueError(
                "pair_settings must match a directed model_pairs entry in zones mode (zone model first)"
            )
        if pair in indexed:
            raise ValueError("pair_settings must not repeat a model pair")
        _validate_pair_options(setting, mode)
        indexed[pair] = setting
    return indexed


def _validate_pair_options(setting: PairSetting, mode: ClashMode) -> None:
    if mode == "zones":
        for field in ("clearance_m", "insulation"):
            if setting.get(field) is not None:
                raise ValueError(f"pair_settings.{field} is not supported in zones mode")
        validate_zone_names(setting.get("zone_names"))
        return
    if setting.get("zone_names") is not None:
        raise ValueError("pair_settings.zone_names is only supported in zones mode")
    if mode == "clearance" and setting.get("insulation") is False:
        raise ValueError("disabling insulation is only supported in hard mode")
    check_tolerance(setting["tolerance_m"])
    if (clearance := setting.get("clearance_m")) is not None:
        check_clearance(clearance)


class NotEvaluated(Exception):
    """The run cannot say anything about these models; `args[0]` is the stored reason."""


def _has_body(element: ifcopenshell.entity_instance) -> bool:
    return any(
        (rep.RepresentationIdentifier or rep.ContextOfItems.ContextIdentifier) == "Body"
        for rep in get_representations_iter(element)
    )


def _empty_side_reason(model: ifcopenshell.file) -> str | None:
    """Why a model offers nothing to clash (P13), or None when it has an IfcElement with a Body.
    `unsupported_classes` lists geometry-bearing products that are not IfcElement (IFC4.3 infra)."""
    if any(_has_body(e) for e in model.by_type("IfcElement") if not e.is_a("IfcOpeningElement")):
        return None
    other = sorted(
        {p.is_a() for p in model.by_type("IfcProduct") if not p.is_a("IfcElement") and p.Representation}
    )
    return f"{UNSUPPORTED_CLASSES}: {', '.join(other)}" if other else NO_ELEMENT_PAIRS


def _require_clashable(files: dict[int, ifcopenshell.file], pairs: list[tuple[int, int]]) -> None:
    """Raise NotEvaluated when every pair has a side with nothing to clash."""
    reasons = {m: _empty_side_reason(f) for m, f in files.items()}
    if all(reasons[a] or reasons[b] for a, b in pairs):
        first = next(r for a, b in pairs for r in (reasons[a], reasons[b]) if r)
        raise NotEvaluated(first)


def _georef_mismatch(coordination: dict, pairs: list[tuple[int, int]], all_pairs: bool) -> bool:
    georef = next(c for c in coordination["checks"] if c["check"] == "georeferencing")
    if georef["status"] != "fail":
        return False
    if all_pairs:
        return True
    facts = {
        m["model_id"]: ModelFacts(m["name"], None, georef["actual"].get(m["name"]), ())
        for m in coordination["models"]
    }
    return any(
        c["status"] == "fail"
        for a, b in pairs
        for c in check([facts[a], facts[b]])
        if c["check"] == "georeferencing"
    )


def _site_gap_km(coordination: dict, pairs: list[tuple[int, int]]) -> float | None:
    """Largest IfcSite distance between paired models when nothing stronger (a map conversion) aligns them.
    Site lat/long does not move geometry, so this only warns: the clashes assume a shared local origin."""
    georef = next(c for c in coordination["checks"] if c["check"] == "georeferencing")
    names = {m["model_id"]: m["name"] for m in coordination["models"]}
    gaps = []
    for a, b in pairs:
        facts = [ModelFacts(names[m], None, georef["actual"].get(names[m]), ()) for m in (a, b)]
        verdict = next(c for c in check(facts) if c["check"] == "georeferencing")
        if verdict["status"] != "warning":
            continue
        gap_m = max((o or {}).get("horizontal_m", 0.0) for o in verdict["offsets"].values())
        if gap_m > SITE_GAP_WARN_M:
            gaps.append(gap_m / 1000)
    return max(gaps, default=None)


def run(
    engine: Engine,
    project_id: int,
    files_dir: Path,
    tolerance_m: float = DEFAULT_TOLERANCE_M,
    *,
    mode: ClashMode = "hard",
    clearance_m: float | None = None,
    model_pairs: list[tuple[int, int]] | None = None,
    pair_settings: list[PairSetting] | None = None,
    ignore_rules: list[dict[str, str]] | None = None,
    a_classes: list[str] | None = None,
    b_classes: list[str] | None = None,
    zone_names: list[str] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """Run the check and store it. Returns the clash run id. `on_progress(done, total)` per model pair."""
    check_tolerance(tolerance_m)
    if mode == "openings" and not model_pairs:
        raise ValueError("openings mode needs model_pairs: [filling model, element model]")
    clearance_m = check_clearance(clearance_m) if mode == "clearance" else None
    if mode == "zones":
        validate_zone_names(zone_names)
    settings_by_pair = validate_pair_settings(
        engine, project_id, pair_settings, mode=mode, model_pairs=model_pairs
    )
    started = time.perf_counter()
    coordination = project_coordination(engine, project_id)
    latest = {m["model_id"]: m["revision_id"] for m in coordination["models"] if m["revision_id"]}
    rules = list(DEFAULT_IGNORE_RULES) if ignore_rules is None else ignore_rules
    if mode in _DIRECTED_MODES:
        rules, a_classes, b_classes = [], None, None
    status, reason, results, ignored, skipped = "done", None, [], 0, []
    revision_ids = latest if model_pairs is None else {}
    try:
        try:
            pairs = _resolve_pairs(latest, model_pairs, preserve_sides=mode in _DIRECTED_MODES)
        except ValueError as exc:
            pairs, reason = [], str(exc)
        if model_pairs is not None:
            revision_ids = {m: latest[m] for m in sorted({m for p in pairs for m in p})}
        if not pairs:
            status, reason = "not_evaluated", reason or "needs the latest revision of at least two models"
        elif _georef_mismatch(coordination, pairs, model_pairs is None):
            status, reason = "not_evaluated", "the models' georeferencing differs"
        else:
            if (gap_km := _site_gap_km(coordination, pairs)) is not None:
                reason = f"site_far_apart: {gap_km:.0f}"
            with mesh_cache():
                (results, ignored, skipped), pairs, pair_reason = _clash(
                    engine,
                    files_dir,
                    revision_ids,
                    pairs,
                    tolerance_m=tolerance_m,
                    clearance_m=clearance_m,
                    pair_settings=settings_by_pair,
                    rules=rules,
                    classes=(tuple(a_classes or ()), tuple(b_classes or ())),
                    mode=mode,
                    zone_names=zone_names,
                    on_progress=on_progress,
                )
            reason = "\n".join(filter(None, (reason, pair_reason))) or None
    except NotEvaluated as exc:
        status, reason, results, ignored, skipped = "not_evaluated", str(exc), [], 0, []
    except Exception:
        log.exception("clash run failed for project %s", project_id)
        status, reason, pairs = "error", GENERIC_ERROR, []
    values = {
        "project_id": project_id,
        "tolerance_m": tolerance_m,
        "mode": mode,
        "clearance_m": clearance_m,
        "zone_names": zone_names if mode == "zones" else None,
        "status": status,
        "reason": reason,
        "revision_ids": list(revision_ids.values()),
        "model_pairs": pairs if status == "done" else [],
        "pair_settings": pair_settings,
        "ignore_rules": rules,
        "a_classes": list(a_classes or []),
        "b_classes": list(b_classes or []),
        "ignored_count": ignored,
        "skipped_count": len(skipped),
        "skipped": skipped[:MAX_SKIPPED],
        "engine": {
            "hard": ENGINE,
            "clearance": CLEARANCE_ENGINE,
            "zones": ZONES_ENGINE,
            "openings": OPENINGS_ENGINE,
        }[mode],
        "duration_s": time.perf_counter() - started,
    }
    with engine.begin() as conn:
        return repo.insert_run(conn, values, results)


def _ignored(rules: list[dict[str, str]], a: str, b: str) -> bool:
    return any(
        rule["a_class"] in (left, "*") and rule["b_class"] in (right, "*")
        for rule in rules
        for left, right in ((a, b), (b, a))
    )


def _same_aggregate(a: ifcopenshell.entity_instance, b: ifcopenshell.entity_instance) -> bool:
    parent = get_aggregate(a)
    return parent is not None and parent == get_aggregate(b)


def _storey_name(element: ifcopenshell.entity_instance) -> str | None:
    storey = get_container(element, ifc_class="IfcBuildingStorey")
    return storey.Name if storey is not None else None


def _system_name(element: ifcopenshell.entity_instance) -> str | None:
    """IfcSystem names the element is assigned to (zones excluded); several are joined."""
    systems = ifcopenshell.util.system.get_element_systems(element)
    return ", ".join(sorted(system.Name for system in systems if system.Name)) or None


def _result_values(
    hit: Clash | Clearance,
    models: tuple[int, int],
    revision_ids: dict[int, int],
    a: ifcopenshell.entity_instance,
    b: ifcopenshell.entity_instance,
) -> dict:
    a_model, b_model = models
    x, y, z = hit.point
    return {
        "a_revision_id": revision_ids[a_model],
        "a_global_id": hit.a,
        "a_ifc_class": a.is_a(),
        "a_storey": _storey_name(a),
        "a_system": _system_name(a),
        "b_revision_id": revision_ids[b_model],
        "b_global_id": hit.b,
        "b_ifc_class": b.is_a(),
        "b_storey": _storey_name(b),
        "b_system": _system_name(b),
        "clash_key": f"{a_model}:{hit.a}|{b_model}:{hit.b}",
        "depth_m": 0.0 if isinstance(hit, Clearance) else hit.depth_m,
        "inflated_by_m": 0.0 if isinstance(hit, Clearance) else hit.inflated_by_m,
        "insulation": "none" if isinstance(hit, Clearance) else hit.insulation,
        "reason": None if isinstance(hit, Clearance) else hit.reason,
        "distance_m": hit.distance_m if isinstance(hit, Clearance) else None,
        "x": x,
        "y": y,
        "z": z,
    }


@dataclass(frozen=True)
class PairJob:
    """Everything one model pair needs besides its two files; picklable for the isolated worker."""

    a_model: int
    b_model: int
    mode: ClashMode
    threshold_m: float
    clearance: bool
    rules: tuple[dict[str, str], ...]
    classes: tuple[tuple[str, ...], tuple[str, ...]]
    zone_names: tuple[str, ...] | None
    insulation: bool = True


PairResult = tuple[list[dict], int, list[dict]]  # rows, ignored count, skipped elements
PairOutcome = PairResult | str  # an unevaluated zone pair carries its reason
PairResponse = tuple[PairOutcome, tuple[str | None, str | None]]
WorkerRequest = tuple[tuple[int, ...], list[tuple[int | None, list[PairJob]]], dict[int, str], dict[int, int]]


def _clash(
    engine: Engine,
    files_dir: Path,
    revision_ids: dict[int, int],
    pairs: list[tuple[int, int]],
    *,
    tolerance_m: float,
    clearance_m: float | None,
    pair_settings: dict[tuple[int, int], PairSetting],
    rules: list[dict[str, str]],
    classes: tuple[tuple[str, ...], tuple[str, ...]],
    mode: ClashMode,
    zone_names: list[str] | None,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[PairResult, list[tuple[int, int]], str]:
    default_threshold_m = tolerance_m if clearance_m is None else clearance_m
    jobs = []
    for a_model, b_model in pairs:
        pair = (a_model, b_model) if mode == "zones" else (min(a_model, b_model), max(a_model, b_model))
        setting = pair_settings.get(pair)
        threshold_m = None
        pair_zones = None if setting is None else setting.get("zone_names")
        if setting is not None and mode != "zones":
            threshold_m = setting["tolerance_m"] if clearance_m is None else setting.get("clearance_m")
        globs = zone_names if pair_zones is None else pair_zones
        jobs.append(
            PairJob(
                a_model,
                b_model,
                mode,
                default_threshold_m if threshold_m is None else threshold_m,
                clearance_m is not None,
                tuple(rules),
                classes,
                None if globs is None else tuple(globs),
                insulation=setting is None or setting.get("insulation") is not False,
            )
        )
    with engine.connect() as conn:
        shas = {model: browse_repo.get_revision(conn, rev).file_sha256 for model, rev in revision_ids.items()}
    paths = {model: files_dir / f"{sha}.ifc" for model, sha in shas.items()}
    isolate = (
        sum(path.stat().st_size for path in paths.values())
        > _env_int("AXIOM_CLASH_ISOLATE_MB", ISOLATE_ABOVE_MB, 0) * 1024 * 1024
    )
    run_pairs = _isolated_pairs if isolate else _shared_pairs
    return _combine_pair_outcomes(pairs, run_pairs(jobs, paths, revision_ids, on_progress))


def _combine_pair_outcomes(
    pairs: list[tuple[int, int]], outcomes: list[PairOutcome]
) -> tuple[PairResult, list[tuple[int, int]], str]:
    results, ignored, skipped = [], 0, {}
    evaluated, reasons = [], []
    for pair, outcome in zip(pairs, outcomes, strict=True):
        if isinstance(outcome, str):
            reasons.append(outcome)
            continue
        evaluated.append(pair)
        rows, pair_ignored, pair_skipped = outcome
        results.extend(rows)
        ignored += pair_ignored
        skipped.update({(s["revision_id"], s["global_id"]): s for s in pair_skipped})
    reason = "\n".join(reasons)
    if not evaluated:
        raise NotEvaluated(reason)
    return (results, ignored, list(skipped.values())), evaluated, reason


Progress = Callable[[int, int], None] | None


def _shared_pairs(
    jobs: list[PairJob], paths: dict[int, Path], revision_ids: dict[int, int], on_progress: Progress
) -> list[PairOutcome]:
    """Every model open in this process; the caller's mesh cache tessellates each model once."""
    files = {model: ifcopenshell.open(str(path)) for model, path in paths.items()}
    if jobs and jobs[0].mode not in _DIRECTED_MODES:
        _require_clashable(files, [(job.a_model, job.b_model) for job in jobs])
    outcomes = []
    for done, job in enumerate(jobs):
        if on_progress is not None:
            on_progress(done, len(jobs))
        try:
            outcomes.append(pair_rows(files[job.a_model], files[job.b_model], job, revision_ids))
        except TimeoutError:
            log.warning(
                "clash pair (%s, %s) timed out after %d/%d pairs", job.a_model, job.b_model, done, len(jobs)
            )
            if not any(not isinstance(o, str) for o in outcomes):
                raise
            outcomes.extend(
                f"partial: timed out after {done} of {len(jobs)} pairs" for _ in range(len(jobs) - done)
            )
            break
    return outcomes


def _worker_batches(
    jobs: list[PairJob], paths: dict[int, Path]
) -> list[tuple[tuple[int, ...], dict[int | None, list[tuple[int, PairJob]]]]]:
    """Keep up to two large models open and visit one partner at a time."""
    sizes = {model: path.stat().st_size for model, path in paths.items()}
    remaining = list(enumerate(jobs))
    batches = []
    while remaining:
        models = {model for _, job in remaining for model in (job.a_model, job.b_model)}
        largest = sorted(models, key=lambda m: (-sizes[m], m))[:3]
        # Fall back to one anchor when the three largest files exceed the shared mesh budget.
        anchor_count = 2 if sum(sizes[m] for m in largest) <= ISOLATE_ABOVE_MB * 1024**2 else 1
        anchors = tuple(largest[:anchor_count])
        groups: dict[int | None, list[tuple[int, PairJob]]] = {}
        deferred = []
        for index, job in remaining:
            if job.a_model not in anchors and job.b_model not in anchors:
                deferred.append((index, job))
                continue
            partner = next((m for m in (job.a_model, job.b_model) if m not in anchors), None)
            groups.setdefault(partner, []).append((index, job))
        batches.append((anchors, groups))
        remaining = deferred
    return batches


def _isolated_pairs(
    jobs: list[PairJob], paths: dict[int, Path], revision_ids: dict[int, int], on_progress: Progress
) -> list[PairOutcome]:
    """Run batches in isolated processes and return results in the original pair order."""
    batches = _worker_batches(jobs, paths)
    worker_paths = {model: str(path) for model, path in paths.items()}
    requests = [
        (
            anchors,
            [(partner, [job for _, job in group]) for partner, group in groups.items()],
            worker_paths,
            revision_ids,
        )
        for anchors, groups in batches
    ]
    done = 0
    progress_lock = Lock()

    def pair_finished() -> None:
        nonlocal done
        if on_progress is not None:
            with progress_lock:
                done += 1
                on_progress(done, len(jobs))

    indexed = {}
    with ThreadPoolExecutor(max_workers=_env_int("AXIOM_CLASH_WORKERS", 1, 1)) as pool:
        responses = pool.map(partial(_run_worker, pair_finished=pair_finished), requests)
        for (_, groups), batch in zip(batches, responses, strict=True):
            for (index, _), response in zip(chain.from_iterable(groups.values()), batch, strict=True):
                indexed[index] = response
    outcomes, reasons = [], []
    for index in range(len(jobs)):
        result, pair_reasons = indexed[index]
        outcomes.append(result)
        reasons.append(pair_reasons)
    if jobs and jobs[0].mode not in _DIRECTED_MODES and all(a or b for a, b in reasons):
        raise NotEvaluated(next(r for pair in reasons for r in pair if r))
    return outcomes


def _env_int(name: str, default: int, minimum: int) -> int:
    try:
        return max(minimum, int(os.environ.get(name, default)))
    except ValueError:
        log.warning("%s is not an integer; using %s", name, default)
        return default


def _run_worker(request: WorkerRequest, *, pair_finished: Callable[[], None]) -> list[PairResponse]:
    responses = []
    with (
        TemporaryFile() as stderr,
        subprocess.Popen(
            [sys.executable, "-X", "faulthandler", "-m", "axiom.services.clash_worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            close_fds=False,  # posix_spawn, not fork: see jobs.runner._run
        ) as proc,
    ):
        assert proc.stdin is not None and proc.stdout is not None
        pickle.dump(request, proc.stdin)
        proc.stdin.close()
        for _ in range(sum(len(jobs) for _, jobs in request[1])):
            try:
                status, value = pickle.load(proc.stdout)  # noqa: S301 - our own child process wrote it
            except (pickle.UnpicklingError, EOFError, ValueError, TypeError) as e:
                stderr.seek(max(0, stderr.seek(0, os.SEEK_END) - 2000))
                tail = stderr.read(2000).decode(errors="replace")
                raise RuntimeError(f"clash worker returned no result: {tail}") from e
            if status == "not_evaluated":
                raise NotEvaluated(value)
            if status != "ok":
                raise RuntimeError(f"clash worker failed: {value}")
            responses.append(value)
            pair_finished()
        if proc.wait() != 0:
            raise RuntimeError(f"clash worker exited with {proc.returncode}")
    return responses


def pair_rows(
    a_file: ifcopenshell.file, b_file: ifcopenshell.file, job: PairJob, revision_ids: dict[int, int]
) -> PairOutcome:
    """Rows of one model pair; shared by the in-process loop and the isolated worker."""
    skipped: dict[tuple[int, str], dict] = {}

    def record_skip(rev: int, element: ifcopenshell.entity_instance, reason: str) -> None:
        skipped[(rev, element.GlobalId)] = {
            "revision_id": rev,
            "global_id": element.GlobalId,
            "ifc_class": element.is_a(),
            "reason": reason,
        }

    models = (job.a_model, job.b_model)
    on_skip = {
        "on_skip_a": partial(record_skip, revision_ids[job.a_model]),
        "on_skip_b": partial(record_skip, revision_ids[job.b_model]),
    }
    if job.mode in _DIRECTED_MODES:
        rows = _directed_rows(a_file, b_file, job, revision_ids, on_skip)
        return rows if isinstance(rows, str) else (rows, 0, list(skipped.values()))
    insulation_off = job.mode == "hard" and not job.insulation
    detect = clash_tree if insulation_off else clash_insulated
    if job.clearance:
        detect = clash_clearance
    hits = detect(
        a_file,
        b_file,
        job.threshold_m,
        preserve_sides=job.a_model != job.b_model,
        a_classes=job.classes[0],
        b_classes=job.classes[1],
        **on_skip,
    )
    rows, ignored = [], 0
    for hit in hits:
        a, b = a_file.by_guid(hit.a), b_file.by_guid(hit.b)
        if job.a_model == job.b_model and _same_aggregate(a, b):
            continue
        if _ignored(list(job.rules), a.is_a(), b.is_a()):
            ignored += 1
            continue
        row = _result_values(hit, models, revision_ids, a, b)
        if insulation_off:
            row["insulation"] = "off"
        rows.append(row)
    return rows, ignored, list(skipped.values())


def _directed_rows(
    a_file: ifcopenshell.file,
    b_file: ifcopenshell.file,
    job: PairJob,
    revision_ids: dict[int, int],
    on_skip: dict[str, OnSkip],
) -> list[dict] | str:
    zone_names = None if job.zone_names is None else list(job.zone_names)
    if job.mode == "zones":
        pair_hits = clash_zones(a_file, b_file, zone_names, **on_skip)
    else:
        pair_hits = clash_openings(a_file, b_file, **on_skip)
    if pair_hits is None and job.mode == "openings":
        raise NotEvaluated(f"model {job.a_model} has no door or window with a Body")
    if pair_hits is None:
        names = "all spaces" if zone_names is None else repr(zone_names)
        return f"Pair ({job.a_model}, {job.b_model}) not evaluated: no matching zone with a Body for {names}"
    rows = []
    for hit, kind, reason in pair_hits:
        row = _result_values(
            hit, (job.a_model, job.b_model), revision_ids, a_file.by_guid(hit.a), b_file.by_guid(hit.b)
        )
        rows.append({**row, "kind": kind, "reason": reason})
    return rows


def list_runs(engine: Engine, project_id: int) -> list[dict]:
    with engine.connect() as conn:
        return [r._asdict() for r in repo.list_runs(conn, project_id)]


def get_run(engine: Engine, run_id: int) -> dict:
    with engine.connect() as conn:
        row = repo.get_run(conn, run_id)
    if row is None:
        raise LookupError(f"clash run {run_id} not found")
    return row._asdict()


def _grouped(items: list[dict], by: GroupBy) -> dict[str, list[dict]]:
    appearances = (
        Counter(gid for row in items for gid in {row["a_global_id"], row["b_global_id"]})
        if by == "element"
        else Counter()
    )
    buckets = defaultdict(list)
    for row in items:
        if by == "element":
            key = min((row["a_global_id"], row["b_global_id"]), key=lambda gid: (-appearances[gid], gid))
        elif by == "storey":
            key = row["a_storey"] or row["b_storey"] or "(no storey)"
        elif by == "system":
            key = row["a_system"] or row["b_system"] or "(no system)"
        else:
            key = "|".join(sorted((row["a_ifc_class"], row["b_ifc_class"])))
        buckets[key].append(row)
    return buckets


def results(
    engine: Engine,
    run_id: int,
    *,
    offset: int,
    limit: int,
    status: ClashStatus | None = None,
    group_by: GroupBy | None = None,
    group: str | None = None,
) -> dict:
    run = get_run(engine, run_id)
    if (group_by is None) != (group is None):
        raise ValueError("group_by and group must be supplied together")
    with engine.connect() as conn:
        if group_by is None:
            rows, total = repo.list_results(conn, run, offset, limit, status)
            items = [r._asdict() for r in rows]
        else:
            rows, _ = repo.list_results(conn, run)
            bucket = _grouped([r._asdict() for r in rows], group_by).get(group, [])
            filtered = [r for r in bucket if status is None or r["status"] == status]
            total = len(filtered)
            items = filtered[offset : offset + limit]
    return {"total": total, "offset": offset, "limit": limit, "items": _with_issues(engine, items)}


def issue_key(clash_key: str) -> str:
    """Identity of the issue that tracks a clash; stable across runs because the clash key is."""
    return hashlib.sha1(f"clash:{clash_key}".encode(), usedforsecurity=False).hexdigest()


def _with_issues(engine: Engine, items: list[dict]) -> list[dict]:
    """Attach the issue workflow fields (state, assignee, due date) of clashes already turned into issues."""
    by_model = defaultdict(list)
    for row in items:
        by_model[row["a_model_id"]].append(issue_key(row["clash_key"]))
    with engine.connect() as conn:
        found = {m: issues_repo.current(conn, m, keys) for m, keys in by_model.items()}
    out = []
    for row in items:
        key = issue_key(row["clash_key"])
        issue = found[row["a_model_id"]].get(key)
        out.append(
            {
                **row,
                "issue_key": key if issue else None,
                "issue_state": issue.state if issue else None,
                "issue_assignee": issue.assignee if issue else None,
                "issue_due_date": issue.due_date if issue else None,
            }
        )
    return out


def to_issues(
    engine: Engine,
    run_id: int,
    *,
    clash_keys: list[str] | None = None,
    group_by: GroupBy | None = None,
    group: str | None = None,
    assignee: str | None = None,
    due_date: date | None = None,
    author: str | None = None,
) -> int:
    """Open one issue per clash (on the A model) through the issues workflow; returns how many."""
    if (group_by is None) != (group is None) or (clash_keys is None) == (group_by is None):
        raise ValueError("name either clash_keys, or group_by with group")
    run_row = get_run(engine, run_id)
    with engine.connect() as conn:
        everything = [r._asdict() for r in repo.list_results(conn, run_row)[0]]
    if clash_keys is None:
        rows = _grouped(everything, group_by).get(group, [])
    else:
        rows = [r for r in everything if r["clash_key"] in set(clash_keys)]
        if len(rows) != len(set(clash_keys)):
            raise LookupError("a clash key is not in this run")
    if len(rows) > MAX_ISSUES:
        raise ValueError(f"at most {MAX_ISSUES} clashes can become issues in one request")
    fields = {"assignee": assignee, "due_date": due_date}
    fields = {k: v for k, v in fields.items() if v is not None}
    by_model = defaultdict(list)
    for r in rows:
        by_model[r["a_model_id"]].append(issue_key(r["clash_key"]))
    for model_id, keys in by_model.items():
        issues.update(engine, model_id, keys, fields, author)  # a new issue starts open
    return len(rows)


def groups(engine: Engine, run_id: int, by: GroupBy, *, offset: int, limit: int) -> dict:
    run = get_run(engine, run_id)
    with engine.connect() as conn:
        rows, total = repo.list_groups(conn, run, by, offset, limit)
    items = [
        {
            "key": row.key,
            "label": row.key,
            "count": row.n,
            "max_depth_m": row.max_depth_m,
            "statuses": {"new": row.new_count, "active": row.active_count, "approved": row.approved_count},
        }
        for row in rows
    ]
    return {"by": by, "total_groups": total, "items": items}


def compare(engine: Engine, run_id: int, against: int | None) -> dict:
    run = get_run(engine, run_id)
    if against is not None and get_run(engine, against)["project_id"] != run["project_id"]:
        raise ValueError("comparison run must belong to the same project")
    with engine.connect() as conn:
        against_id = repo.previous_run_id(conn, run) if against is None else against
        current = {r.clash_key for r in repo.comparison_rows(conn, run_id)}
        previous = (
            {r.clash_key: r for r in repo.comparison_rows(conn, against_id)} if against_id is not None else {}
        )
    resolved = sorted(previous.keys() - current)
    return {
        "run_id": run_id,
        "against_run_id": against_id,
        "new": len(current - previous.keys()),
        "active": len(current & previous.keys()),
        "resolved": len(resolved),
        "resolved_items": [previous[k]._asdict() for k in resolved[:MAX_RESOLVED]],
    }


def set_status(
    engine: Engine, project_id: int, clash_key: str, status: Literal["approved"] | None, user_id: int | None
) -> None:
    with engine.begin() as conn:
        repo.set_status(conn, project_id, clash_key, status, user_id)


def bcf(engine: Engine, run_id: int) -> bytes:
    run_row = get_run(engine, run_id)
    with engine.connect() as conn:
        rows, _ = repo.list_results(conn, run_row)
        items = [r._asdict() for r in rows]
        project = browse_repo.get_project(conn, run_row["project_id"])
    return clash_to_bcf(project.name, run_row, items)
