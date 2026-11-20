import pytest

from axiom.beam_analysis import GENERATOR, METHOD_VERSION, BeamInputError, BeamResult, Load, solve_beam


def test_simply_supported_beam_known_answer() -> None:
    result = solve_beam(6.0, 200e9, 8e-5, "pin", "roller", [Load(12e3, 1.0)])

    assert GENERATOR == METHOD_VERSION == "ss-udl-v1"
    assert isinstance(result, BeamResult)
    assert result.span_m == 6.0
    assert result.w_n_per_m == 12e3
    assert result.reaction_start_n == pytest.approx(36e3, abs=1)
    assert result.reaction_end_n == pytest.approx(36e3, abs=1)
    assert result.max_moment_nm == pytest.approx(54e3, abs=1)
    assert result.max_deflection_m * 1000 == pytest.approx(12.65625, abs=0.001)


def test_uniform_loads_are_combined_with_explicit_factors() -> None:
    result = solve_beam(6.0, 200e9, 8e-5, "pin", "roller", [Load(5000.0, 1.2), Load(4000.0, 1.5)])

    assert result == solve_beam(6.0, 200e9, 8e-5, "pin", "roller", [Load(12e3, 1.0)])


@pytest.mark.parametrize("load", [Load(0.0, 1.0), Load(12e3, 0.0)])
def test_zero_load_or_factor_produces_zero_response(load: Load) -> None:
    assert solve_beam(6.0, 200e9, 8e-5, "pin", "roller", [load]) == BeamResult(0, 0, 0, 0, 0, 6.0)


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"span_m": 0}, "span_m"),
        ({"span_m": float("inf")}, "span_m"),
        ({"e_pa": -1.0}, "e_pa"),
        ({"e_pa": float("nan")}, "e_pa"),
        ({"i_m4": 0.0}, "i_m4"),
        ({"i_m4": True}, "i_m4"),
        ({"support_start": "roller"}, "support_start"),
        ({"support_end": "pin"}, "support_end"),
        ({"loads": []}, "loads"),
        ({"loads": [Load(-1.0, 1.0)]}, "loads[0].udl_n_per_m"),
        ({"loads": [Load(float("nan"), 1.0)]}, "loads[0].udl_n_per_m"),
        ({"loads": [Load(1.0, 1.0), Load(12000.0, -1.0)]}, "loads[1].factor"),
        ({"loads": [Load(12000.0, float("inf"))]}, "loads[0].factor"),
        ({"loads": [Load(1e308, 2.0)]}, "loads"),
        ({"loads": [Load(1e308, 1.0), Load(1e308, 1.0)]}, "loads"),
    ],
)
def test_invalid_input_names_the_field(overrides: dict[str, object], field: str) -> None:
    inputs = dict(span_m=6.0, e_pa=200e9, i_m4=8e-5, support_start="pin", support_end="roller")
    inputs["loads"] = [Load(12e3, 1.0)]

    with pytest.raises(BeamInputError) as exc:
        solve_beam(**(inputs | overrides))

    assert exc.value.field == field


def test_non_finite_result_is_rejected() -> None:
    with pytest.raises(BeamInputError):
        solve_beam(1e100, 200e9, 8e-5, "pin", "roller", [Load(12e3, 1.0)])


def test_finite_deflection_survives_intermediate_overflow() -> None:
    result = solve_beam(1e100, 1e200, 1e200, "pin", "roller", [Load(1.0, 1.0)])

    assert result.max_deflection_m == pytest.approx(5 / 384)
