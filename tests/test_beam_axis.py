"""P23 T16: sections rolled about the beam axis; I is about the true horizontal axis, never the stronger."""

from math import cos, radians, sin, sqrt

import pytest

from axiom.beam_inputs import _polygon_moments, derive_beam_inputs
from tests.test_beam_inputs import _beam_model, _swept_solid
from tests.test_beam_sections import _rect, _set_profile

Pts = list[tuple[float, float]]


def _roll(model, beam, degrees: float) -> None:
    """Rotate the solid frame about the beam axis (profile x' = (cos, sin) in the section plane)."""
    ref = _swept_solid(beam).Position.RefDirection
    ref.DirectionRatios = (cos(radians(degrees)), sin(radians(degrees)), 0.0)


def test_rectangle_rolled_30_degrees_uses_mohr_transform() -> None:
    """300 x 600 mm (b x h), profile rolled 30 deg: up in profile axes u = (sin30, cos30) = (0.5, 0.866).

    Ix = bh^3/12 = 5.4e-3, Iy = hb^3/12 = 1.35e-3 m^4, Ixy = 0
    I = Ix cos^2(30) + Iy sin^2(30) = 5.4e-3 * 0.75 + 1.35e-3 * 0.25 = 4.3875e-3 m^4
    c = 150 sin30 + 300 cos30 = 75 + 150 sqrt3 = 334.81 mm;  W = I / c = 0.0131041 m^3
    """
    model, beam = _beam_model()
    _set_profile(model, beam, _rect(-150, -300, 150, 300))
    _roll(model, beam, 30)

    d = derive_beam_inputs(model, beam)

    assert d["i_m4"].value == pytest.approx(4.3875e-3, rel=1e-6)
    assert d["w_m3"].value == pytest.approx(4.3875e-3 / ((75 + 150 * sqrt(3)) / 1000), rel=1e-6)
    assert "shear_area_m2" not in d


def test_l_section_rolled_matches_rotating_the_polygon() -> None:
    """L 100 x 100 x 20 (Ixy = -1.777778e6 mm^4) rolled 25 deg: I equals Ix of the polygon rotated.

    The roll maps profile point (x, y) to height y_w = x sin(25) + y cos(25); I = integral y_w^2 dA is the
    Ix of the rotated polygon, computed with the unrotated formulas about its own centroid.
    """
    l_pts: Pts = [(0, 0), (100, 0), (100, 20), (20, 20), (20, 100), (0, 100)]
    theta = radians(25)
    rotated = [(x * cos(theta) - y * sin(theta), x * sin(theta) + y * cos(theta)) for x, y in l_pts]
    area, sx, _, ixx, _, _ = _polygon_moments(rotated)
    expected_i = (ixx - sx**2 / area) * 1e-12
    expected_c = (max(y for _, y in rotated) - sx / area) * 1e-3
    model, beam = _beam_model()
    _set_profile(model, beam, l_pts)
    _roll(model, beam, 25)

    d = derive_beam_inputs(model, beam)

    assert d["i_m4"].value == pytest.approx(expected_i, rel=1e-6)
    assert d["w_m3"].value == pytest.approx(expected_i / expected_c, rel=1e-6)


@pytest.mark.parametrize(
    ("degrees", "i_expected"), [(0, 5.4e-3), (90, 1.35e-3), (180, 5.4e-3), (270, 1.35e-3)]
)
def test_exact_quarter_rolls_swap_or_keep_the_profile_axis(degrees: int, i_expected: float) -> None:
    model, beam = _beam_model()
    _set_profile(model, beam, _rect(-150, -300, 150, 300))
    _roll(model, beam, degrees)

    assert derive_beam_inputs(model, beam)["i_m4"].value == pytest.approx(i_expected, rel=1e-9)


def test_rolled_rectangle_profile_def_stays_unknown() -> None:
    """Parametric profiles have no outline here: an off-axis roll gives no I, never the stronger axis."""
    model, beam = _beam_model()
    _roll(model, beam, 45)

    d = derive_beam_inputs(model, beam)

    assert "a_m2" in d
    assert "i_m4" not in d
    assert "w_m3" not in d
