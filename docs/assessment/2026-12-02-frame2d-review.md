# frame2d-v1 engineering review (2026-12-02)

Scope: `src/axiom/frame_analysis.py` (METHOD_VERSION `frame2d-v1`) and the IFC load mapping in `src/axiom/services/frame.py`.
Reviewer: project lead (civil engineering), machine-assisted. **This is not a licensed engineer's sign-off.**

## Verdict

The solver is correct for what it claims: linear-elastic, small-displacement, Euler–Bernoulli plane frames with nodal loads and
full-length uniform member loads. It is fit for the pilot as an engineering aid. It is not a design check: no code combinations,
no buckling, no member resistance.

## Closed-form checks (all match to solver precision)

| Case | Quantity | Closed form | Result |
|---|---|---|---|
| Simply supported, UDL, 4 elements | mid deflection, mid moment | 5wL⁴/384EI, wL²/8 | exact |
| Fixed–fixed, UDL, 1 element | end moment, mid moment, mid deflection | wL²/12, wL²/24, wL⁴/384EI | exact |
| Cantilever inclined 30°, tip load ⟂ | tip deflection | PL³/3EI | exact |
| Fixed-base portal, h=4, L=6, k=1, P=50 kN | base / top column moment | Ph/2·(3k+1)/(6k+1) = 57.14 kNm, Ph/2·3k/(6k+1) = 42.86 kNm | 57.145 / 42.858 kNm |
| Same portal | ΣH | 0 | ~1e-9 N |

The portal case and the chord deflection are now regression tests (`tests/test_frame_analysis.py`).

## Finding fixed

`max_transverse_displacement_m` is the absolute local transverse displacement. It includes sway and support movement, so on
a swaying beam it is not the deflection an L/250 check uses. Added `max_chord_deflection_m` (deflection from the line between
the deformed member ends) and show both in the Calculations page. Commit `44a66ed`.

## Safe refusals (verified)

- IFC member loads with a component along the member axis or out of plane are refused, not projected. Gravity UDL on a pitched rafter is therefore refused.
- Non-uniform, partial or moment loads are refused. Mechanisms are refused (scaled eigenvalue check).

## Limits users must know

Plane frames only; no P-Δ or buckling; no member releases or hinges; no shear deformation; no point or partial loads on
members; no self-weight; combinations only as entered. The result banner already says it is an engineering aid, not a code check.

## Still needed before ministry use

A licensed structural engineer (KZ) runs the same five cases plus one real project frame against Lira-SAPR or SCAD and signs.
