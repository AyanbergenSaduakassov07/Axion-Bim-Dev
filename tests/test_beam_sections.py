"""P23 T14: section properties of IfcArbitraryClosedProfileDef beams (polygon formulas), mm in, SI out.

Profile Y is vertical in the fixture, so I is the second moment about the centroidal horizontal X axis.
"""

import pytest

from axiom.beam_inputs import CURVED_REASON, SHEAR_REASON, _polygon_moments, derive_beam_inputs
from axiom.services.analysis import _evaluate
from tests.test_beam_inputs import _beam_model, _swept_solid
from tests.test_beam_limits import BASE

Pts = list[tuple[float, float]]


def _polyline(model, pts: Pts):
    closed = [*pts, pts[0]]
    return model.create_entity(
        "IfcPolyline", Points=[model.create_entity("IfcCartesianPoint", Coordinates=p) for p in closed]
    )


def _set_profile(model, beam, outer: Pts, voids: tuple[Pts, ...] = ()):
    kw = {"ProfileType": "AREA", "OuterCurve": _polyline(model, outer)}
    if voids:
        profile = model.create_entity(
            "IfcArbitraryProfileDefWithVoids", InnerCurves=[_polyline(model, v) for v in voids], **kw
        )
    else:
        profile = model.create_entity("IfcArbitraryClosedProfileDef", **kw)
    _swept_solid(beam).SweptArea = profile
    return profile


def _rect(x0: float, y0: float, x1: float, y1: float) -> Pts:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_rectangle_polyline_equals_rectangular_formulas() -> None:
    """300 x 600 mm: I = bh^3/12 = 0.3*0.216/12 = 5.4e-3 m^4; W = bh^2/6 = 0.018 m^3; A = 0.18 m^2."""
    model, beam = _beam_model()
    _set_profile(model, beam, _rect(-150, -300, 150, 300))

    d = derive_beam_inputs(model, beam)

    assert d["a_m2"].value == pytest.approx(0.18)
    assert d["i_m4"].value == pytest.approx(5.4e-3)
    assert d["w_m3"].value == pytest.approx(0.018)
    assert d["shear_area_m2"].value == pytest.approx(0.18 / 1.5)  # G-17: tau_max = 1.5 V / A
    assert "shear_reason" not in d


def test_non_rectangular_outline_has_no_shear_and_says_why() -> None:
    model, beam = _beam_model()
    _set_profile(model, beam, [(-150, -300), (150, -300), (100, 300), (-100, 300)])  # symmetric trapezoid

    d = derive_beam_inputs(model, beam)

    assert "shear_area_m2" not in d
    assert d["shear_reason"].evidence == SHEAR_REASON


def test_offset_and_clockwise_outline_give_the_same_section() -> None:
    model, beam = _beam_model()
    _set_profile(model, beam, _rect(1000, 5000, 1300, 5600)[::-1])  # CW, far from the origin

    d = derive_beam_inputs(model, beam)

    assert d["i_m4"].value == pytest.approx(5.4e-3, rel=1e-9)
    assert d["w_m3"].value == pytest.approx(0.018, rel=1e-9)


def test_polyline_i_section_equals_parameterised_i_section() -> None:
    """200 x 300, tw=10, tf=20: Ix = [200*300^3 - 190*260^3]/12 = 1.717133e-4 m^4; W = Ix/0.15."""
    model, beam = _beam_model()
    i_pts = [
        (-100, -150), (100, -150), (100, -130), (5, -130), (5, 130), (100, 130),
        (100, 150), (-100, 150), (-100, 130), (-5, 130), (-5, -130), (-100, -130),
    ]  # fmt: skip
    _set_profile(model, beam, i_pts)
    arbitrary = derive_beam_inputs(model, beam)
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcIShapeProfileDef",
        ProfileType="AREA",
        OverallWidth=200.0,
        OverallDepth=300.0,
        WebThickness=10.0,
        FlangeThickness=20.0,
    )
    param = derive_beam_inputs(model, beam)

    assert arbitrary["i_m4"].value == pytest.approx(1.717133e-4, rel=1e-6)
    assert arbitrary["i_m4"].value == pytest.approx(param["i_m4"].value, rel=1e-9)
    assert arbitrary["w_m3"].value == pytest.approx(param["w_m3"].value, rel=1e-9)
    assert arbitrary["a_m2"].value == pytest.approx(param["a_m2"].value, rel=1e-9)


def test_t_section_uses_the_centroid_and_the_far_fibre() -> None:
    """Flange 200 x 50 on a web 50 x 150 (y = 0 at the web foot), mm.

    A = 7500 + 10000 = 17500;  y_c = (7500*75 + 10000*175)/17500 = 132.1429
    I = [50*150^3/12 + 7500*(132.1429-75)^2] + [200*50^3/12 + 10000*(175-132.1429)^2]
      = 38.5523e6 + 20.4507e6 = 59.0030e6 mm^4 = 5.90030e-5 m^4
    c_max = max(132.1429, 200 - 132.1429) = 132.1429 mm;  W = I / c_max = 4.46509e-4 m^3
    """
    model, beam = _beam_model()
    t_pts = [(-25, 0), (25, 0), (25, 150), (100, 150), (100, 200), (-100, 200), (-100, 150), (-25, 150)]
    _set_profile(model, beam, t_pts)

    d = derive_beam_inputs(model, beam)

    assert d["a_m2"].value == pytest.approx(0.0175)
    assert d["i_m4"].value == pytest.approx(5.90030e-5, rel=1e-5)
    assert d["w_m3"].value == pytest.approx(4.46509e-4, rel=1e-5)


def test_l_section_product_of_inertia_and_refusal() -> None:
    """L 100 x 100, legs 20 thick: vertical leg x 0..20, y 0..100; horizontal leg x 20..100, y 0..20 (mm).

    A = 2000 + 1600 = 3600;  x_c = y_c = (2000*10 + 1600*60)/3600 = 32.2222
    Ix = [20*100^3/12 + 2000*(50-32.2222)^2] + [80*20^3/12 + 1600*(10-32.2222)^2] = 3.14222e6 mm^4
    Ixy = (2000*10*50 + 1600*60*10) - 3600*32.2222^2 = 1.96e6 - 3.737778e6 = -1.777778e6 mm^4
    c_max (y) = 100 - 32.2222 = 67.7778 mm;  W = Ix / c_max
    """
    l_pts = [(0, 0), (100, 0), (100, 20), (20, 20), (20, 100), (0, 100)]
    area, sx, sy, ixx, iyy, ixy = _polygon_moments(l_pts)
    xc, yc = sy / area, sx / area
    assert area == pytest.approx(3600)
    assert ixy - area * xc * yc == pytest.approx(-1.777778e6, rel=1e-6)
    assert _polygon_moments(l_pts[::-1])[5] == pytest.approx(ixy)  # orientation does not matter

    model, beam = _beam_model()
    _set_profile(model, beam, l_pts)
    d = derive_beam_inputs(model, beam)

    assert d["a_m2"].value == pytest.approx(3.6e-3)
    # Ixy is nonzero, so Ix about the geometric axis would overstate the stiffness (audit HIGH-1)
    assert (
        d["section_reason"].evidence
        == "unsymmetric section: bending about a non-principal axis is not supported"
    )
    assert "i_m4" not in d and "w_m3" not in d


@pytest.mark.parametrize("void_reversed", [False, True])
def test_hollow_rectangle_subtracts_the_void(void_reversed: bool) -> None:
    """300 x 600 outer, 200 x 500 void: A = 0.18 - 0.10 = 0.08 m^2;
    I = (0.3*0.6^3 - 0.2*0.5^3)/12 = 3.316667e-3 m^4;  W = I/0.3 = 11.05556e-3 m^3
    """
    model, beam = _beam_model()
    void = _rect(-100, -250, 100, 250)
    _set_profile(model, beam, _rect(-150, -300, 150, 300), (void[::-1] if void_reversed else void,))

    d = derive_beam_inputs(model, beam)

    assert d["a_m2"].value == pytest.approx(0.08)
    assert d["i_m4"].value == pytest.approx(3.316667e-3, rel=1e-6)
    assert d["w_m3"].value == pytest.approx(11.05556e-3, rel=1e-6)


def test_arc_segment_is_insufficient_data_with_reason() -> None:
    model, beam = _beam_model()
    points = model.create_entity(
        "IfcCartesianPointList2D", CoordList=[(-150.0, -300.0), (150.0, -300.0), (0.0, 0.0), (-150.0, 300.0)]
    )
    curve = model.create_entity(
        "IfcIndexedPolyCurve",
        Points=points,
        Segments=[
            model.create_entity("IfcArcIndex", (1, 3, 2)),
            model.create_entity("IfcLineIndex", (2, 4, 1)),
        ],
    )
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=curve
    )

    run = _evaluate(model, beam.GlobalId, BASE)

    assert run["outcome"] == "insufficient_data"
    assert run["reason"] == CURVED_REASON
    assert "i_m4" in run["missing_json"]


def test_indexed_polycurve_without_segments_is_straight() -> None:
    model, beam = _beam_model()
    points = model.create_entity(
        "IfcCartesianPointList2D",
        CoordList=[(-150.0, -300.0), (150.0, -300.0), (150.0, 300.0), (-150.0, 300.0)],
    )
    _swept_solid(beam).SweptArea = model.create_entity(
        "IfcArbitraryClosedProfileDef",
        ProfileType="AREA",
        OuterCurve=model.create_entity("IfcIndexedPolyCurve", Points=points),
    )

    assert derive_beam_inputs(model, beam)["i_m4"].value == pytest.approx(5.4e-3)


def test_arbitrary_rectangle_beam_reaches_done_with_bending_and_shear() -> None:
    """300 x 600, L=6 m, w=10 kN/m: sigma = 45e3/0.018 = 2.5 MPa; tau = 1.5 * 30e3 / 0.18 = 0.25 MPa."""
    model, beam = _beam_model()
    _set_profile(model, beam, _rect(-150, -300, 150, 300))

    run = _evaluate(model, beam.GlobalId, BASE)

    assert run["outcome"] == "done"
    r = run["result_json"]
    assert r["bending_stress_pa"] == pytest.approx(2.5e6)
    assert r["shear_stress_pa"] == pytest.approx(2.5e5)
