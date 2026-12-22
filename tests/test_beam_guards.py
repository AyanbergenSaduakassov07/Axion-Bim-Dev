"""Beam audit fixes: unsymmetric sections, material gate, caveats, unit plausibility, zero load."""

import pytest

from axiom.beam_analysis import (
    LIMIT_LABEL,
    BeamInputError,
    BeamResult,
    assumptions,
    check_beam,
    check_material_range,
)
from axiom.beam_inputs import derive_beam_inputs
from axiom.report.analysis import ratio_text
from tests.test_beam_inputs import _beam_model, _swept_solid
from tests.test_beam_limits import _run
from tests.test_beam_sections import _set_profile

L_PTS = [(0, 0), (100, 0), (100, 20), (20, 20), (20, 100), (0, 100)]
UNSYMMETRIC = "unsymmetric section: bending about a non-principal axis is not supported"


def test_unsymmetric_angle_is_refused_not_computed_on_the_geometric_axis() -> None:
    model, beam = _beam_model()
    _set_profile(model, beam, L_PTS)

    d = derive_beam_inputs(model, beam)
    run = _run(model, beam)

    assert d["section_reason"].evidence == UNSYMMETRIC
    assert "i_m4" not in d and "w_m3" not in d
    assert run["outcome"] == "insufficient_data"
    assert run["reason"] == UNSYMMETRIC


def test_symmetric_section_is_not_refused() -> None:
    model, beam = _beam_model()
    _set_profile(
        model,
        beam,
        [(-25, 0), (25, 0), (25, 150), (100, 150), (100, 200), (-100, 200), (-100, 150), (-25, 150)],
    )

    assert "i_m4" in derive_beam_inputs(model, beam)


def _steel_run(**kw):
    model, beam = _beam_model()
    _swept_solid(beam).SweptArea.YDim = 600.0
    return _run(model, beam, e_pa=200e9, fy_pa=355e6, **kw)


def test_strength_ratio_only_for_declared_steel() -> None:
    steel = _steel_run(material_class="steel")["result_json"]
    other = _steel_run(material_class="other")["result_json"]
    unknown = _steel_run()["result_json"]

    assert steel["bending_utilisation"] is not None
    for r in (other, unknown):
        assert r["bending_utilisation"] is None
        assert r["deflection_ratio"] > 0  # deflection still runs
        text = " | ".join(r["assumptions"])
        assert "strength ratio not computed: only steel is in scope" in text
        assert "gross section is used without cracking or creep" in text
    assert "strength ratio not computed" not in " | ".join(steel["assumptions"])


def test_every_result_states_the_missing_buckling_and_gamma_m_checks() -> None:
    text = " | ".join(_steel_run(material_class="steel")["result_json"]["assumptions"])
    assert "no lateral-torsional, local or shear buckling check; no partial safety factor gamma_M" in text
    assert "no lateral-torsional" in " | ".join(assumptions({}, sls_separate=False, steel=True))


def test_limit_label_does_not_claim_a_project_setting() -> None:
    assert "set by the project" not in LIMIT_LABEL
    assert "placeholder" in LIMIT_LABEL and "pending_source" in LIMIT_LABEL


@pytest.mark.parametrize(
    ("e", "fy"), [(2.1e5, None), (210.0, None), (2.1e14, None), (200e9, 355.0), (200e9, 3e9)]
)
def test_implausible_material_values_name_the_unit(e: float, fy: float | None) -> None:
    with pytest.raises(BeamInputError, match="unit"):
        check_material_range(e, fy)


def test_plausible_material_values_pass() -> None:
    check_material_range(200e9, 355e6)
    check_material_range(30e9, None)


def test_pa_vs_mpa_slip_is_rejected_by_the_run() -> None:
    model, beam = _beam_model()
    run = _run(model, beam, e_pa=2.1e5)
    assert run["outcome"] == "rejected" and "unit" in run["reason"]


def test_zero_total_load_is_insufficient_not_calculated() -> None:
    model, beam = _beam_model()
    run = _run(model, beam, loads=[{"udl_n_per_m": 0.0, "factor": 1.0}])
    assert run["outcome"] == "insufficient_data"
    assert "no load" in run["reason"]


def test_ratio_text_never_rounds_an_exceedance_down_to_1() -> None:
    assert ratio_text(1.0004) == "1.001"
    assert ratio_text(0.9996) == "0.999"
    assert ratio_text(0.043403) == "0.043"
    assert ratio_text(1.0) == "1.000"
    result = BeamResult(10e3, 30e3, 30e3, 45e3, 1e-3, 6.0)
    assert check_beam(result, None, None, None).deflection_ratio > 0
