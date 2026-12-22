"""Bounded beam analysis on one IfcBeam of an immutable revision (P19/R6, L17-L22).

The IFC can supply the span, section and material. Loads and the support idealization are explicit.
Missing inputs are stored as `insufficient_data` with their field paths. Results are kept apart from
audits, MHI and certificates and always carry NOT_FOR_DESIGN until an engineer qualifies the method.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path

import ifcopenshell
from sqlalchemy import Engine

from axiom.beam_analysis import (
    METHOD_VERSION,
    BeamInputError,
    Load,
    assumptions,
    check_beam,
    check_material_range,
    solve_beam,
)
from axiom.beam_inputs import IfcValue, derive_beam_inputs
from axiom.extract.beam_span import SpanUnavailable, extract_beam_span
from axiom.repo import analysis as repo
from axiom.repo import browse as browse_repo
from axiom.repo import revisions as rev_repo

NOT_FOR_DESIGN = "Not for design — unverified analysis"
_SCALARS = ("e_pa", "i_m4", "support_start", "support_end")
_USER_OPTIONAL = ("w_m3", "fy_pa", "material_class")
NO_LOAD_REASON = "no load: the total factored load is zero"
AXIS_UNKNOWN = "the bending axis cannot be derived from the beam placement; enter I about the bending axis"
MISSING_INPUTS_REASON = "required beam inputs are missing"


class NotABeam(Exception):
    """The GlobalId names an element that is not an IfcBeam (422)."""


def check_request(engine: Engine, revision_id: int, global_id: str) -> None:
    """Fail fast in the request: 404 unknown revision/element, 409 ambiguous, 422 not a beam."""
    with engine.connect() as conn:
        if browse_repo.get_revision(conn, revision_id) is None:
            raise LookupError(f"revision {revision_id} not found")
        element = rev_repo.load_element(conn, revision_id, global_id)
    if element is None:
        raise LookupError(f"element {global_id} not found")
    if element.ifc_class != "IfcBeam":
        raise NotABeam(f"element {global_id} is an {element.ifc_class}, not an IfcBeam")


def missing_inputs(inputs: dict) -> list[str]:
    missing = [k for k in _SCALARS if inputs.get(k) is None]
    if inputs.get("idealization_confirmed") is not True:
        missing.append("idealization_confirmed")
    loads = inputs.get("loads")
    if not loads:
        missing.append("loads")
    for i, load in enumerate(loads or ()):
        missing += [f"loads[{i}].{f}" for f in ("udl_n_per_m", "factor") if load.get(f) is None]
    if any(load.get("sls_factor") is not None for load in loads or ()):  # SLS factors are all or none
        missing += [
            f"loads[{i}].sls_factor" for i, load in enumerate(loads) if load.get("sls_factor") is None
        ]
    return missing


def _ifc_source(value: IfcValue) -> dict:
    return {"source": "ifc", "evidence": value.evidence, "note": value.note}


def _effective_inputs(
    inputs: dict, derived: dict[str, IfcValue], beam: ifcopenshell.entity_instance, span_source: str | None
) -> dict:
    sources = {
        field: {"source": "user"}
        for field in (*_SCALARS, *_USER_OPTIONAL, "idealization_confirmed")
        if inputs.get(field) is not None
    }
    sources.update(
        {
            f"loads[{index}].{field}": {"source": "user"}
            for index, load in enumerate(inputs.get("loads") or ())
            for field in ("udl_n_per_m", "factor", "sls_factor")
            if load.get(field) is not None
        }
    )
    if span_source is not None:
        representation = {"axis": "Axis", "body_extrusion": "Body/IfcExtrudedAreaSolid"}[span_source]
        sources["span_m"] = {"source": "ifc", "evidence": f"IfcBeam #{beam.id()} · {representation}"}
    values = {**inputs, "input_sources": sources}
    # A user-entered I no longer matches the IFC section, so W and the shear area are not taken from it.
    own_section = inputs.get("i_m4") is not None and inputs.get("w_m3") is None
    for field in ("a_m2", "e_pa", "i_m4", "w_m3", "shear_area_m2", "fy_pa"):
        if field in ("e_pa", "i_m4") and inputs.get("idealization_confirmed") is not True:
            continue  # Leave the existing missing-input list intact before support confirmation.
        if own_section and field in ("w_m3", "shear_area_m2"):
            continue
        if field in derived and values.get(field) is None:
            values[field] = derived[field].value
            sources[field] = _ifc_source(derived[field])
    if (weight := derived.get("self_weight")) is not None:
        values["self_weight"] = {"udl_n_per_m": weight.value, "source": _ifc_source(weight)}
    return values


def run(engine: Engine, files_dir: Path, payload: dict) -> int:
    """Evaluate one request in the job child and store its terminal outcome. Returns the run id."""
    revision_id, global_id, inputs = payload["revision_id"], payload["beam_global_id"], payload["inputs"]
    with engine.connect() as conn:
        sha = browse_repo.get_revision(conn, revision_id).file_sha256
    ifc = ifcopenshell.open(str(files_dir / f"{sha}.ifc"))
    values = {
        "revision_id": revision_id,
        "actor": payload["actor"],
        "ifc_sha256": sha,
        "beam_global_id": global_id,
        "method_version": METHOD_VERSION,
        "inputs_json": inputs,
        "missing_json": [],
        **_evaluate(ifc, global_id, inputs),
    }
    with engine.begin() as conn:
        return repo.insert_run(conn, values)


def _evaluate(ifc: ifcopenshell.file, global_id: str, inputs: dict) -> dict:
    matches = [e for e in ifc.by_type("IfcRoot") if e.GlobalId == global_id]
    if len(matches) > 1:
        return {"outcome": "rejected", "reason": "ambiguous_global_id"}
    if not matches or not matches[0].is_a("IfcBeam"):
        return {"outcome": "rejected", "reason": "beam_not_found"}
    beam = matches[0]
    span = extract_beam_span(ifc, beam)
    span_source = None if isinstance(span, SpanUnavailable) else span.source
    derived = derive_beam_inputs(ifc, beam)
    inputs = _effective_inputs(inputs, derived, beam, span_source)
    if (shear := derived.get("shear_reason")) is not None and inputs.get("shear_area_m2") is None:
        inputs = {**inputs, "shear_note": shear.evidence}
    out: dict = {"beam_step_id": beam.id(), "inputs_json": inputs}
    missing = missing_inputs(inputs)
    if inputs.get("i_m4") is None:
        if (section := derived.get("section_reason")) is not None:
            out["reason"] = section.evidence
        elif inputs.get("idealization_confirmed") is True and "a_m2" in inputs:
            out["reason"] = AXIS_UNKNOWN
    if isinstance(span, SpanUnavailable):
        missing.append("span_m")
        out["reason"] = span.reason
    else:
        out["geometry_json"] = asdict(span)
    if missing:
        out.setdefault("reason", MISSING_INPUTS_REASON)
        return {**out, "outcome": "insufficient_data", "missing_json": sorted(missing)}
    if sum(x["udl_n_per_m"] * x["factor"] for x in inputs["loads"]) == 0:
        return {**out, "outcome": "insufficient_data", "reason": NO_LOAD_REASON, "missing_json": ["loads"]}
    try:
        check_material_range(inputs["e_pa"], inputs.get("fy_pa"))
        result = _solve(span.span_m, inputs)
    except BeamInputError as e:
        return {**out, "outcome": "rejected", "reason": f"invalid input {e.field}: {e}"}
    return {**out, "outcome": "done", "result_json": result}


def _solve(span_m: float, inputs: dict) -> dict:
    loads = inputs["loads"]
    args = (inputs["support_start"], inputs["support_end"])
    result = solve_beam(
        span_m, inputs["e_pa"], inputs["i_m4"], *args, [Load(x["udl_n_per_m"], x["factor"]) for x in loads]
    )
    sls = loads[0].get("sls_factor") is not None
    if sls:  # deflection under the stated SLS factors
        sls_loads = [Load(x["udl_n_per_m"], x["sls_factor"]) for x in loads]
        result = replace(
            result,
            max_deflection_m=solve_beam(
                span_m, inputs["e_pa"], inputs["i_m4"], *args, sls_loads
            ).max_deflection_m,
        )
    steel = inputs.get("material_class") == "steel"
    checks = check_beam(
        result, inputs.get("w_m3"), inputs.get("shear_area_m2"), inputs.get("fy_pa"), steel=steel
    )
    return {
        **asdict(result),
        **asdict(checks),
        "assumptions": [
            *assumptions(inputs["input_sources"], sls_separate=sls, steel=steel),
            *([f"shear stress not computed: {inputs['shear_note']}"] if inputs.get("shear_note") else []),
        ],
    }


def _row(row) -> dict:
    return {
        **row._asdict(),
        "input_sources": row.inputs_json.get("input_sources", {}),
        "self_weight": row.inputs_json.get("self_weight"),
        "warning": NOT_FOR_DESIGN,
    }


def list_runs(engine: Engine, revision_id: int) -> list[dict]:
    with engine.connect() as conn:
        if browse_repo.get_revision(conn, revision_id) is None:
            raise LookupError(f"revision {revision_id} not found")
        return [_row(r) for r in repo.list_runs(conn, revision_id)]


def get_run(engine: Engine, run_id: int) -> dict:
    with engine.connect() as conn:
        row = repo.get_run(conn, run_id)
    if row is None:
        raise LookupError(f"analysis run {run_id} not found")
    return _row(row)
