"""Closed-form simply supported beam under uniform load (P19/R6 C1, L21). Pure; SI units in and out.

Euler-Bernoulli, prismatic, pin at start and roller at end, downward uniform loads over the full span:
R = wL/2 at each end, M_max = wL²/8 and δ_max = 5wL⁴/(384EI), both at midspan.
Not for design: the result is unverified until an engineer qualifies the method.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

METHOD_VERSION = "ss-udl-v1"
GENERATOR = METHOD_VERSION
LABEL = "Engineering aid, not a code check"
LIMIT_LABEL = "assumed L/250 (placeholder constant, pending_source; not a project setting)"
LIMIT_RATIO = 250.0
PENDING_SOURCE = "pending_source"
BUCKLING_CAVEAT = "no lateral-torsional, local or shear buckling check; no partial safety factor gamma_M"


class BeamInputError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Load:
    udl_n_per_m: float
    factor: float


@dataclass(frozen=True)
class BeamResult:
    w_n_per_m: float
    reaction_start_n: float
    reaction_end_n: float
    max_moment_nm: float
    max_deflection_m: float
    span_m: float


def _number(field: str, value: object, *, positive: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise BeamInputError(field, f"{field} must be a finite number")
    if value < 0 or (positive and value == 0):
        raise BeamInputError(field, f"{field} must be {'positive' if positive else 'non-negative'}")
    return float(value)


def solve_beam(  # noqa: PLR0917 - signature fixed by the R6 contract
    span_m: float, e_pa: float, i_m4: float, support_start: str, support_end: str, loads: Sequence[Load]
) -> BeamResult:
    span = _number("span_m", span_m, positive=True)
    e = _number("e_pa", e_pa, positive=True)
    i = _number("i_m4", i_m4, positive=True)
    if support_start != "pin":
        raise BeamInputError("support_start", "support_start must be 'pin'")
    if support_end != "roller":
        raise BeamInputError("support_end", "support_end must be 'roller'")
    if not loads:
        raise BeamInputError("loads", "at least one load is required")
    w = 0.0
    for n, load in enumerate(loads):
        q = _number(f"loads[{n}].udl_n_per_m", load.udl_n_per_m, positive=False)
        w += q * _number(f"loads[{n}].factor", load.factor, positive=False)
    if not math.isfinite(w):
        raise BeamInputError("loads", "the factored load overflows")
    reaction = w * span / 2
    # grouped so huge-but-finite inputs do not overflow in an intermediate product
    deflection = 5 * w / 384 * (span * span / e) * (span * span / i)
    result = BeamResult(w, reaction, reaction, w * span * span / 8, deflection, span)
    if not all(math.isfinite(v) for v in (reaction, result.max_moment_nm, deflection)):
        raise BeamInputError("result", "the result is not a finite number")
    return result


@dataclass(frozen=True)
class BeamChecks:
    """Stresses and the deflection ratio for a solved beam. None means the input was not available."""

    max_shear_n: float
    bending_stress_pa: float | None
    shear_stress_pa: float | None
    bending_utilisation: float | None  # sigma / f_y, no partial factors
    deflection_limit_m: float
    deflection_ratio: float  # delta / (L/250)
    deflection_limit_label: str = LIMIT_LABEL
    deflection_limit_source: str = PENDING_SOURCE
    label: str = LABEL


E_RANGE_PA = (1e9, 1e12)  # plausibility only, not a material property table
FY_RANGE_PA = (1e7, 2e9)


def check_material_range(e_pa: float, fy_pa: float | None) -> None:
    """Refuse E or f_y that a unit slip (Pa, MPa, GPa) would produce, rather than compute with them."""
    for field, value, (lo, hi) in (("e_pa", e_pa, E_RANGE_PA), ("fy_pa", fy_pa, FY_RANGE_PA)):
        if value is not None and not lo <= value <= hi:
            raise BeamInputError(
                field, f"{value:g} Pa is outside {lo:.0e}..{hi:.0e} Pa; check the unit (Pa, MPa or GPa)"
            )


def check_beam(
    result: BeamResult,
    w_m3: float | None,
    shear_area_m2: float | None,
    fy_pa: float | None,
    *,
    steel: bool = False,
) -> BeamChecks:
    """sigma = M/W and tau = V/A_shear (A_shear = A/1.5 rectangle, tw*(d-2tf) clear web of an I section)."""
    sigma = None if w_m3 is None else result.max_moment_nm / _number("w_m3", w_m3, positive=True)
    tau = None
    if shear_area_m2 is not None:
        tau = result.reaction_start_n / _number("shear_area_m2", shear_area_m2, positive=True)
    utilisation = None
    if steel and sigma is not None and fy_pa is not None:  # the ratio is meaningful for steel only
        utilisation = sigma / _number("fy_pa", fy_pa, positive=True)
    limit = result.span_m / LIMIT_RATIO
    return BeamChecks(
        result.reaction_start_n, sigma, tau, utilisation, limit, result.max_deflection_m / limit
    )


def assumptions(sources: dict[str, dict], *, sls_separate: bool, steel: bool = False) -> list[str]:
    """Plain statements the result depends on. E and f_y carry their source, else pending_source."""
    return [
        "simply supported (pin and roller), prismatic, uniform load over the full span",
        "linear elastic, Euler-Bernoulli, no shear deformation",
        "bending about the horizontal axis; gravity acts along world Z",
        "loads and factors are stated by the user; no code load combinations are applied",
        "deflection uses separate SLS factors"
        if sls_separate
        else "deflection uses the same factors as strength",
        _material_line("E", sources.get("e_pa")),
        _material_line("f_y", sources.get("fy_pa")),
        LIMIT_LABEL,
        BUCKLING_CAVEAT,
        *(
            []
            if steel
            else [
                "strength ratio not computed: only steel is in scope",
                "gross section is used without cracking or creep",
            ]
        ),
    ]


def _material_line(name: str, source: dict | None) -> str:
    if source is None:
        return f"{name}: not provided, source {PENDING_SOURCE}"
    if source["source"] == "ifc":
        return f"{name}: from IFC, {source.get('evidence')}"
    return f"{name}: entered by the user, source {PENDING_SOURCE}"
