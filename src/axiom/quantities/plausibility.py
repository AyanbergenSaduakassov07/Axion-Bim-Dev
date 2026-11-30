"""Plausibility checks shared by quantity totals and the QTO-002 audit rule."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace

from axiom.extract.snapshot import Element, Quantity, Snapshot
from axiom.findings import CheckStatus
from axiom.quantities.geometry import GeometryVolumes
from axiom.rules.engine import (
    AuditOutput,
    CheckResult,
    ModelContext,
    Rule,
    RuleMeta,
    Scope,
    is_subclass,
    run_rules,
)
from axiom.rules.provenance import RuleSource

GROSS_MIN_NET_RATIO = 1.0  # Deductions can only reduce the same gross measure.
VOLUME_MIN_RATIO = 0.5  # Allow for differences between exporter and tessellated measurements.
VOLUME_MAX_RATIO = 2.0  # Allow for openings and exporter differences while catching scale errors.
GROSS_VOLUME_MAX_RATIO = 10.0  # Gross ignores openings: a holed ArchiCAD slab reached x4.5 legitimately.
AREA_MAX_RATIO = 10.0  # Declared areas and tessellated surfaces can use different measurement bases.
MEMBER_AREA_MAX_M2 = 10_000.0  # Screen implausible individual member areas even without geometry.
MIN_GEOMETRY_M3 = 1e-9  # Open shells tessellate to about zero volume.
MEMBER_CLASSES = ("IfcBeam", "IfcColumn", "IfcMember")
UNIT_SCALES = (1e3, 1e6, 1e9)  # mm->m on a length, area, volume
VOLUME_NAMES = ("NetVolume", "GrossVolume")

META = RuleMeta(
    id="QTO-002",
    version="4",
    name="Declared quantities are plausible",
    category="quantity",
    severity="medium",
    dimension="quantity",
    scope=Scope.ELEMENT,
    applies_to=("IfcElement",),
    description="Checks gross/net pairs, declared volumes and declared areas against plausibility limits.",
    source=RuleSource(kind="heuristic", reference="Axiom QTO-002 quantity plausibility thresholds"),
    required_inputs=("declared quantities",),
)


def run_qto_002(snap: Snapshot, volumes: Mapping[int, float], model_id: int) -> AuditOutput:
    def check(el: Element, ctx: ModelContext) -> CheckResult:
        return _check(el, volumes, ctx.snapshot.meta.schema_name)

    out = run_rules(snap, model_id, [Rule(META, check)])
    return AuditOutput(out.findings, out.counts, META.version, out.rules)


def _is_volume(q: Quantity) -> bool:
    raw_unit = q.unit or ""
    return q.name.casefold().endswith("volume") or "CUBIC_" in raw_unit or "CUBIC " in raw_unit


def _is_area(q: Quantity) -> bool:
    raw_unit = q.unit or ""
    return q.name.casefold().endswith("area") or "SQUARE_" in raw_unit or "SQUARE " in raw_unit


def quantity_issues(
    el: Element, volumes: Mapping[int, float] | None, schema: str
) -> dict[Quantity, tuple[CheckResult, ...]]:
    qtos = {(q.qto, q.name.casefold()): q for q in el.quantities if q.method == "qto"}
    geo = volumes.get(el.step_id) if volumes is not None else None
    surface = volumes.surface_areas.get(el.step_id) if isinstance(volumes, GeometryVolumes) else None
    issues = {}
    for (_, name), q in qtos.items():
        net = qtos.get((q.qto, "net" + name.removeprefix("gross"))) if name.startswith("gross") else None
        failures = []
        if net is not None and q.si_value < net.si_value * GROSS_MIN_NET_RATIO:
            failures.append(CheckResult(CheckStatus.FAIL, "gross:below_net", message=f"Below {net.name}"))
        if (
            _is_volume(q)
            and geo is not None
            and geo >= MIN_GEOMETRY_M3
            and (failure := _volume_issue(q, geo))
        ):
            failures.append(failure)
        if _is_area(q):
            failures.extend(_area_issues(q, surface, el.ifc_class, schema))
        if failures:
            issues[q] = tuple(failures)
    return issues


def _volume_issue(q: Quantity, geo: float) -> CheckResult | None:
    ratio = q.si_value / geo
    high = GROSS_VOLUME_MAX_RATIO if q.name.startswith("Gross") else VOLUME_MAX_RATIO
    if VOLUME_MIN_RATIO <= ratio <= high:
        return None
    scale = max(ratio, 1 / ratio) if ratio > 0 else 0
    hint = next((s for s in UNIT_SCALES if math.isclose(scale, s, rel_tol=0.05)), None)
    return CheckResult(
        CheckStatus.FAIL,
        "volume:implausible",
        expected=f"{q.qto}.{q.name} within ×{VOLUME_MIN_RATIO:g}–{high:g} of geometry volume",
        actual=f"{q.name} {q.si_value:.6g} m3 vs geometry {geo:.6g} m3 (x{ratio:.4g})",
        message=f"Outside ×{VOLUME_MIN_RATIO:g}–{high:g} of geometry volume"
        + (f" (likely unit-scale error ×{hint:g})" if hint else ""),
        evidence={
            "qto": q.qto,
            "quantity": q.name,
            "qto_m3": q.si_value,
            "geometry_m3": geo,
            "ratio": ratio,
            "unit_scale_hint": hint,
        },  # fmt: skip
    )


def _area_issues(q: Quantity, surface: float | None, ifc_class: str, schema: str) -> list[CheckResult]:
    issues = []
    if surface is not None and surface > 0 and q.si_value > AREA_MAX_RATIO * surface:
        issues.append(
            CheckResult(
                CheckStatus.FAIL,
                "area:implausible",
                message=f"Above ×{AREA_MAX_RATIO:g} of geometry surface area",
            )
        )
    if q.si_value > MEMBER_AREA_MAX_M2 and any(is_subclass(schema, ifc_class, c) for c in MEMBER_CLASSES):
        issues.append(
            CheckResult(
                CheckStatus.FAIL,
                "area:member_limit",
                message=f"Above {MEMBER_AREA_MAX_M2:,.0f} m² per beam, column or member",
            )
        )
    return issues


def _check(el: Element, volumes: Mapping[int, float], schema: str) -> CheckResult:
    issues = quantity_issues(el, volumes, schema)
    if issues:
        failures = [(q, issue) for q, results in issues.items() for issue in results]
        first = next(
            (issue for _, issue in failures if issue.issue_key == "volume:implausible"), failures[0][1]
        )
        return replace(
            first,
            message=". ".join(f"{q.qto}.{q.name}: {issue.message}" for q, issue in failures),
            evidence={
                **first.evidence,
                "suspect_quantities": [
                    {"qto": q.qto, "quantity": q.name, "value": q.si_value, "reason": issue.message}
                    for q, issue in failures
                ],
            },
        )
    if any(_is_volume(q) and q.method == "qto" for q in el.quantities):
        geo = volumes.get(el.step_id)
        if geo is None or geo < MIN_GEOMETRY_M3:
            return CheckResult(
                CheckStatus.INSUFFICIENT_DATA,
                "volume:no_geometry",
                message="A measurable geometry volume is required to compare declared volume.",
                evidence={"missing_inputs": ["geometry volume"], "geometry_m3": geo},
            )
        return CheckResult(CheckStatus.PASS)
    if any(_is_area(q) and q.method == "qto" for q in el.quantities):
        if isinstance(volumes, GeometryVolumes) and volumes.surface_areas.get(el.step_id, 0) > 0:
            return CheckResult(CheckStatus.PASS)
        return CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "area:no_geometry",
            message="A measurable geometry surface area is required to compare declared area.",
            evidence={"missing_inputs": ["geometry surface area"]},
        )
    return CheckResult(CheckStatus.NOT_APPLICABLE)
