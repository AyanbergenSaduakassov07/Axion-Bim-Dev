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
