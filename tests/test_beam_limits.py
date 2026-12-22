"""P23 T11 (Q8, EX-16): beam stresses, axis-aware I, L/250 ratio, SLS factors, assumptions.

Units SI. Hand calculations are in each docstring; the code must reproduce them.
"""

import math

import pytest

from axiom.beam_analysis import LIMIT_LABEL, PENDING_SOURCE, BeamResult, check_beam
from axiom.services.analysis import AXIS_UNKNOWN, _evaluate
from tests.test_beam_inputs import _beam_model, _swept_solid

LOADS = [{"udl_n_per_m": 10e3, "factor": 1.0}]
BASE = {
    "e_pa": 30e9,
    "support_start": "pin",
    "support_end": "roller",
    "idealization_confirmed": True,
    "loads": LOADS,
}


def _run(model, beam, **overrides) -> dict:
    return _evaluate(model, beam.GlobalId, {**BASE, **overrides})


def test_rectangular_300x600_known_answer() -> None:
    """b=0.3 m, h=0.6 m, L=6 m, w=10 kN/m, E=30 GPa (profile Y is vertical in the fixture).

    I = bh^3/12 = 0.3*0.216/12 = 5.4e-3 m^4;  W = bh^2/6 = 0.3*0.36/6 = 0.018 m^3;  A = 0.18 m^2
    M = wL^2/8 = 10e3*36/8 = 45 kN.m;  V = wL/2 = 30 kN
    sigma = M/W = 45e3/0.018 = 2.5 MPa;  tau = 1.5V/A = 1.5*30e3/0.18 = 250 kPa
    delta = 5wL^4/(384EI) = 5*10e3*1296/(384*30e9*5.4e-3) = 1.04167 mm;  limit L/250 = 24 mm; ratio 0.043403
    """
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea.YDim = 600.0

    run = _run(model, beam)

    assert run["outcome"] == "done"
    r = run["result_json"]
    assert run["inputs_json"]["i_m4"] == pytest.approx(5.4e-3)
    assert r["max_moment_nm"] == pytest.approx(45e3)
    assert r["max_shear_n"] == pytest.approx(30e3)
    assert r["bending_stress_pa"] == pytest.approx(2.5e6)
    assert r["shear_stress_pa"] == pytest.approx(250e3)
    assert r["max_deflection_m"] == pytest.approx(1.0416667e-3, rel=1e-6)
    assert r["deflection_limit_m"] == pytest.approx(0.024)
    assert r["deflection_ratio"] == pytest.approx(0.0434028, rel=1e-5)
    assert r["bending_utilisation"] is None  # f_y unknown: no ratio is invented


def test_i_section_known_answer() -> None:
    """IPE-like 200 x 300, tw=10, tf=20 mm, L=6 m, w=20 kN/m, E=200 GPa, f_y=355 MPa (user).

    Ix = [200*300^3 - 190*260^3]/12 mm^4 = 1.717133e-4 m^4;  W = Ix/0.15 = 1.144756e-3 m^3
    M = 20e3*36/8 = 90 kN.m;  V = 60 kN;  A_web = tw*(d-2tf) = 0.01*0.26 = 2.6e-3 m^2
    sigma = 90e3/1.144756e-3 = 78.619 MPa;  tau = V/A_web = 60e3/2.6e-3 = 23.0769 MPa
    delta = 5*20e3*1296/(384*200e9*1.717133e-4) = 9.8274 mm;  ratio 9.8274/24 = 0.40948;  sigma/f_y = 0.22146
    """
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcIShapeProfileDef",
        ProfileType="AREA",
        OverallWidth=200.0,
        OverallDepth=300.0,
        WebThickness=10.0,
        FlangeThickness=20.0,
    )

    run = _run(
        model,
        beam,
        e_pa=200e9,
        fy_pa=355e6,
        material_class="steel",
        loads=[{"udl_n_per_m": 20e3, "factor": 1.0}],
    )

    r = run["result_json"]
    assert run["outcome"] == "done"
    assert r["bending_stress_pa"] == pytest.approx(78.6194e6, rel=1e-5)
    assert r["shear_stress_pa"] == pytest.approx(60e3 / 2.6e-3, rel=1e-9)
    assert r["max_deflection_m"] == pytest.approx(9.827426e-3, rel=1e-6)
    assert r["deflection_ratio"] == pytest.approx(0.409476, rel=1e-5)
    assert r["bending_utilisation"] == pytest.approx(0.221463, rel=1e-5)


def test_bending_axis_follows_the_profile_orientation() -> None:
    """Profile rotated 90 deg: 300 mm side vertical, so I = 0.5*0.3^3/12 = 1.125e-3 m^4 (not 3.125e-3)."""
    model, beam = _beam_model()
    profile = _swept_solid(beam).SweptArea
    origin = model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0))
    profile.Position = model.create_entity(
        "IfcAxis2Placement2D",
        Location=origin,
        RefDirection=model.create_entity("IfcDirection", DirectionRatios=(0.0, 1.0)),
    )

    run = _run(model, beam)

    assert run["inputs_json"]["i_m4"] == pytest.approx(1.125e-3)
    assert run["result_json"]["bending_stress_pa"] == pytest.approx(45e3 / (0.5 * 0.3**2 / 6))


def test_unknown_bending_axis_is_insufficient_data_never_the_stronger_axis() -> None:
    model, beam = _beam_model()
    profile = _swept_solid(beam).SweptArea
    s = math.sqrt(0.5)  # a beam rolled 45 deg about its own axis
    profile.Position = model.create_entity(
        "IfcAxis2Placement2D",
        Location=model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0)),
        RefDirection=model.create_entity("IfcDirection", DirectionRatios=(s, s)),
    )

    run = _run(model, beam)

    assert run["outcome"] == "insufficient_data"
    assert run["missing_json"] == ["i_m4"]
    assert run["reason"] == AXIS_UNKNOWN
    assert "i_m4" not in run["inputs_json"]
    assert "w_m3" not in run["inputs_json"]


def test_user_i_skips_ifc_modulus_and_stresses_are_not_invented() -> None:
    model, beam = _beam_model()

    run = _run(model, beam, i_m4=8e-5)

    r = run["result_json"]
    assert run["outcome"] == "done"
    assert r["bending_stress_pa"] is None
    assert r["shear_stress_pa"] is None
    assert r["deflection_ratio"] == pytest.approx(r["max_deflection_m"] / (6.0 / 250))


def test_sls_factors_drive_deflection_only() -> None:
    """Strength w = 1.5*10 = 15 kN/m (M = 67.5 kN.m); deflection at 1.0*10 kN/m is the 10 kN/m value."""
    model, beam = _beam_model()
    loads = [{"udl_n_per_m": 10e3, "factor": 1.5, "sls_factor": 1.0}]

    run = _run(model, beam, i_m4=5.4e-3, loads=loads)

    r = run["result_json"]
    assert r["max_moment_nm"] == pytest.approx(67.5e3)
    assert r["max_deflection_m"] == pytest.approx(1.0416667e-3, rel=1e-6)
    assert "deflection uses separate SLS factors" in r["assumptions"]


def test_sls_factors_are_all_or_none() -> None:
    model, beam = _beam_model()
    loads = [{"udl_n_per_m": 1e3, "factor": 1.0, "sls_factor": 1.0}, {"udl_n_per_m": 1e3, "factor": 1.0}]

    run = _run(model, beam, i_m4=5.4e-3, loads=loads)

    assert run["outcome"] == "insufficient_data"
    assert run["missing_json"] == ["loads[1].sls_factor"]


def test_every_result_names_its_assumptions_and_the_pending_limit_source() -> None:
    model, beam = _beam_model()

    r = _run(model, beam, i_m4=8e-5)["result_json"]

    assert r["label"] == "Engineering aid, not a code check"
    assert (
        r["deflection_limit_label"]
        == LIMIT_LABEL
        == "assumed L/250 (placeholder constant, pending_source; not a project setting)"
    )
    assert r["deflection_limit_source"] == PENDING_SOURCE
    text = " | ".join(r["assumptions"])
    assert "simply supported" in text and "linear elastic" in text
    assert f"E: entered by the user, source {PENDING_SOURCE}" in text
    assert f"f_y: not provided, source {PENDING_SOURCE}" in text


def test_check_beam_without_section_data_returns_none_not_zero() -> None:
    result = BeamResult(10e3, 30e3, 30e3, 45e3, 1e-3, 6.0)

    checks = check_beam(result, None, None, None)

    assert (checks.bending_stress_pa, checks.shear_stress_pa, checks.bending_utilisation) == (None,) * 3
    assert checks.deflection_ratio == pytest.approx(1e-3 / 0.024)
