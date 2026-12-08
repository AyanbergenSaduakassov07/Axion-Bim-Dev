"""Known answers for the IFC4X3 rules ported from buildingSMART."""

from collections.abc import Callable
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score import load_config
from axiom.services import audits, projects, revisions
from tests.test_missing_inputs import audit_env  # noqa: F401 - fixture


def _root(model: file, cls: str, **attrs: object) -> entity_instance:
    return model.create_entity(f"Ifc{cls}", GlobalId=ifcopenshell.guid.new(), **attrs)


def _rel(model: file, kind: str, parent: entity_instance, *children: entity_instance) -> None:
    _root(model, f"Rel{kind}", RelatingObject=parent, RelatedObjects=children)


def _run(tmp_path: Path, model: file) -> AuditOutput:
    path = tmp_path / "alignment.ifc"
    model.write(str(path))
    return run_bsi(path, 1)


def _line(model: file) -> entity_instance:
    point = model.createIfcCartesianPoint((0.0, 0.0))
    direction = model.createIfcDirection((1.0, 0.0))
    return model.createIfcLine(point, model.createIfcVector(direction, 1.0))


def _curve_segment(
    model: file, length: float = 0.0, transition: str = "DISCONTINUOUS", measure: str = "IfcLengthMeasure"
) -> entity_instance:
    line = _line(model)
    return model.createIfcCurveSegment(
        transition,
        model.createIfcAxis2Placement2D(line.Pnt),
        model.create_entity(measure, 0.0),
        model.create_entity(measure, length),
        line,
    )


def _rep(
    model: file, owner: entity_instance, identifier: str, rep_type: str, *items: entity_instance
) -> None:
    context = model.create_entity("IfcGeometricRepresentationContext", CoordinateSpaceDimension=3)
    shape = model.createIfcShapeRepresentation(context, identifier, rep_type, items)
    owner.Representation = model.createIfcProductDefinitionShape(Representations=[shape])


def _alb002(model: file, valid: bool) -> None:
    alignment = _root(model, "Alignment")
    _rel(model, "Aggregates", alignment, _root(model, "Alignment" if valid else "Wall"))
    horizontal = _root(model, "AlignmentHorizontal")
    params = _vertical_params(model) if not valid else _horizontal_params(model)
    _rel(model, "Nests", horizontal, _root(model, "AlignmentSegment", DesignParameters=params))
    if not valid:
        _rel(model, "Nests", horizontal, _root(model, "Referent"))


def _alb003(model: file, valid: bool) -> None:
    _rel(model, "Nests", _root(model, "Alignment"), _root(model, "Referent" if valid else "Wall"))


def _alb004(model: file, valid: bool) -> None:
    parent, child = _root(model, "Alignment"), _root(model, "Alignment")
    _rel(model, "Aggregates", _root(model, "Project" if valid else "Site"), parent)
    _rel(model, "Aggregates", parent, child)


def _alb010(model: file, valid: bool) -> None:
    parent = _root(model, "Alignment")
    _rel(model, "Nests", parent, _root(model, "AlignmentHorizontal"))
    if valid:
        _rel(model, "Nests", parent, _root(model, "Referent"))


def _vertical_params(
    model: file, *, kind: str = "CONSTANTGRADIENT", radius: float | None = None, length: float = 0.0
) -> entity_instance:
    return model.createIfcAlignmentVerticalSegment(
        StartDistAlong=0.0,
        HorizontalLength=length,
        StartHeight=0.0,
        StartGradient=0.01,
        EndGradient=0.03,
        RadiusOfCurvature=radius,
        PredefinedType=kind,
    )


def _horizontal_params(model: file, length: float = 0.0) -> entity_instance:
    return model.createIfcAlignmentHorizontalSegment(
        StartPoint=model.createIfcCartesianPoint((0.0, 0.0)),
        StartDirection=0.0,
        StartRadiusOfCurvature=0.0,
        EndRadiusOfCurvature=0.0,
        SegmentLength=length,
        PredefinedType="LINE",
    )


def _alb012(model: file, valid: bool) -> None:
    params = [
        _vertical_params(model, kind="PARABOLICARC", length=10.0, radius=500.0005 if valid else 500.002),
        _vertical_params(model, radius=None if valid else 25.0),
        _vertical_params(model, kind="CIRCULARARC", radius=12.0),
    ]
    _rel(
        model,
        "Nests",
        _root(model, "AlignmentVertical"),
        *[_root(model, "AlignmentSegment", DesignParameters=p) for p in params],
    )


def _alb015(model: file, valid: bool) -> None:
    for layout, params in (
        ("Horizontal", (_horizontal_params(model, 4.0), _horizontal_params(model, 0.0 if valid else 0.5))),
        (
            "Vertical",
            (_vertical_params(model, length=4.0), _vertical_params(model, length=0.0 if valid else 0.5)),
        ),
        (
            "Cant",
            tuple(
                model.createIfcAlignmentCantSegment(
                    StartDistAlong=0.0,
                    HorizontalLength=length,
                    StartCantLeft=0.0,
                    StartCantRight=0.0,
                    PredefinedType="CONSTANTCANT",
                )
                for length in (4.0, 0.0 if valid else 0.5)
            ),
        ),
    ):
        _rel(
            model,
            "Nests",
            _root(model, f"Alignment{layout}"),
            *[_root(model, "AlignmentSegment", DesignParameters=p) for p in params],
        )


def _alb030(model: file, valid: bool) -> None:
    placement = (
        model.createIfcLocalPlacement(RelativePlacement=model.createIfcAxis2Placement2D(_line(model).Pnt))
        if valid
        else model.createIfcGridPlacement()
    )
    _root(model, "Alignment", ObjectPlacement=placement)


def _alb031(model: file, valid: bool) -> None:
    alignment = _root(model, "Alignment")
    _rel(model, "Nests", alignment, _root(model, "AlignmentHorizontal"), _root(model, "AlignmentVertical"))
    if not valid:
        _rel(model, "Nests", _root(model, "Alignment"), _root(model, "AlignmentVertical"))


def _alb032(model: file, valid: bool) -> None:
    parent, child = _root(model, "Alignment"), _root(model, "Alignment")
    _rel(model, "Aggregates", parent, child)
    _rel(model, "Nests", parent, _root(model, "AlignmentHorizontal" if valid else "AlignmentVertical"))
    _rel(model, "Nests", child, _root(model, "AlignmentVertical" if valid else "AlignmentHorizontal"))
    if not valid:
        _rel(model, "Aggregates", child, _root(model, "Alignment"))


def _als004(model: file, valid: bool) -> None:
    _rep(
        model,
        _root(model, "AlignmentSegment"),
        "Axis" if valid else "Body",
        "Segment" if valid else "Curve2D",
        _curve_segment(model) if valid else _line(model),
    )


def _als005(model: file, valid: bool) -> None:
    alignment = _root(model, "Alignment")
    curve = model.createIfcCompositeCurve([_curve_segment(model)], False)
    _rep(model, alignment, "Axis", "Curve2D" if valid else "Curve3D", curve)
    if not valid:
        _rep(model, _root(model, "Alignment"), "Body", "Curve2D", curve)
        _rep(model, _root(model, "Alignment"), "FootPrint", "Curve3D", _line(model))


def _layout_rep(model: file, kind: str, valid: bool) -> None:
    base = model.createIfcCompositeCurve([_curve_segment(model)], False)
    gradient = model.createIfcGradientCurve([_curve_segment(model)], False, base)
    axis, rep_type = (
        ("Axis", "Curve2D" if kind == "Horizontal" else "Curve3D") if valid else ("Body", "Point")
    )
    item = {
        "Horizontal": base,
        "Vertical": gradient,
        "Cant": model.createIfcSegmentedReferenceCurve([_curve_segment(model)], False, gradient),
    }[kind]
    _rep(model, _root(model, f"Alignment{kind}"), axis, rep_type, item if valid else _line(model))


def _als011(model: file, valid: bool) -> None:
    segment = _curve_segment(model)
    composite_seg = model.createIfcCompositeCurveSegment("DISCONTINUOUS", True, _line(model))
    base = model.createIfcCompositeCurve([segment, segment if valid else composite_seg], False)
    gradient = model.createIfcGradientCurve([segment if valid else composite_seg], False, base)
    _rep(model, _root(model, "Alignment"), "Axis", "Curve3D", gradient)


def _als012(model: file, valid: bool) -> None:
    base = model.createIfcCompositeCurve(
        [_curve_segment(model, measure="IfcLengthMeasure" if valid else "IfcParameterValue")], False
    )
    _rep(
        model,
        _root(model, "Alignment"),
        "Axis",
        "Curve3D",
        model.createIfcGradientCurve([_curve_segment(model)], False, base),
    )


def _als015(model: file, valid: bool) -> None:
    segments = [
        _curve_segment(model, 8.0),
        _curve_segment(model, 0.0 if valid else 2.0, "DISCONTINUOUS" if valid else "CONTINUOUS"),
    ]
    _rep(model, _root(model, "Alignment"), "Axis", "Curve2D", model.createIfcCompositeCurve(segments, False))


def _lip002(model: file, valid: bool) -> None:
    curve = model.createIfcPolyline(
        [model.createIfcCartesianPoint(p) for p in ((0.0, 0.0, 0.0), (100.0, 0.0, 0.0))]
    )
    for x in (5.0,) if valid else (6.0, None):  # 5 m along the curve; wrong and missing fallbacks
        distance = model.createIfcPointByDistanceExpression(
            model.createIfcLengthMeasure(5.0), 0.0, 0.0, 0.0, curve
        )
        fallback = (
            None
            if x is None
            else model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((x, 0.0, 0.0)))
        )
        model.createIfcLinearPlacement(None, model.createIfcAxis2PlacementLinear(distance), fallback)


def _horizontal_alignment(model: file, segments: int = 1) -> tuple[entity_instance, list[entity_instance]]:
    alignment, horizontal = _root(model, "Alignment"), _root(model, "AlignmentHorizontal")
    _rel(model, "Nests", alignment, horizontal)
    segs = [
        _root(model, "AlignmentSegment", DesignParameters=_horizontal_params(model)) for _ in range(segments)
    ]
    _rel(model, "Nests", horizontal, *segs)
    return alignment, segs


def _circle_segment(model: file) -> entity_instance:
    circle = model.createIfcCircle(
        model.createIfcAxis2Placement2D(model.createIfcCartesianPoint((0.0, 0.0))), 50.0
    )
    return model.createIfcCurveSegment(
        "DISCONTINUOUS",
        circle.Position,
        model.createIfcLengthMeasure(0.0),
        model.createIfcLengthMeasure(1.0),
        circle,
    )


def _als010(model: file, valid: bool) -> None:
    _, (segment,) = _horizontal_alignment(model)
    items = (_curve_segment(model),) if valid else (_curve_segment(model), _curve_segment(model))
    _rep(model, segment, "Axis", "Segment", *items)


def _alb021(model: file, valid: bool) -> None:
    alignment, _ = _horizontal_alignment(model)
    base = model.createIfcCompositeCurve([_curve_segment(model)], False)
    item = base if valid else model.createIfcGradientCurve([_curve_segment(model)], False, base, None)
    _rep(model, alignment, "Axis", "Curve2D" if valid else "Curve3D", item)


def _alb022(model: file, valid: bool) -> None:
    alignment, _ = _horizontal_alignment(model, segments=2)
    segments = [_curve_segment(model, 10.0), _curve_segment(model)][: 2 if valid else 1]
    _rep(model, alignment, "Axis", "Curve2D", model.createIfcCompositeCurve(segments, False))


def _alb023(model: file, valid: bool) -> None:
    alignment, (segment,) = _horizontal_alignment(model)
    make = _curve_segment if valid else _circle_segment  # a LINE segment drawn as an IfcCircle fails
    _rep(model, alignment, "Axis", "Curve2D", model.createIfcCompositeCurve([make(model)], False))
    _rep(model, segment, "Axis", "Segment", make(model))


def _als016(model: file, valid: bool) -> None:
    # two 10 m straights along x; the second starts where the first ends, or 1 m further on
    line = model.createIfcLine(
        model.createIfcCartesianPoint((0.0, 0.0)),
        model.createIfcVector(model.createIfcDirection((1.0, 0.0)), 1.0),
    )
    segments = [
        model.createIfcCurveSegment(
            "CONTSAMEGRADIENT",
            model.createIfcAxis2Placement2D(model.createIfcCartesianPoint((x, 0.0))),
            model.createIfcLengthMeasure(0.0),
            model.createIfcLengthMeasure(10.0),
            line,
        )
        for x in (0.0, 10.0 if valid else 11.0)
    ]
    alignment, _ = _horizontal_alignment(model, 2)
    _rep(model, alignment, "Axis", "Curve2D", model.createIfcCompositeCurve(segments, False))


@pytest.mark.parametrize(
    ("rule", "build", "failures"),
    [
        ("ALB002", _alb002, 3),
        ("ALB003", _alb003, 1),
        ("ALB004", _alb004, 2),
        ("ALB010", _alb010, 1),
        ("ALB012", _alb012, 2),
        ("ALB015", _alb015, 3),
        ("ALB021", _alb021, 1),
        ("ALB022", _alb022, 1),
        ("ALB023", _alb023, 2),
        ("ALB030", _alb030, 1),
        ("ALB031", _alb031, 1),
        ("ALB032", _alb032, 3),
        ("ALS004", _als004, 3),
        ("ALS005", _als005, 4),
        ("ALS006", lambda model, valid: _layout_rep(model, "Horizontal", valid), 3),
        ("ALS007", lambda model, valid: _layout_rep(model, "Vertical", valid), 3),
        ("ALS008", lambda model, valid: _layout_rep(model, "Cant", valid), 3),
        ("ALS010", _als010, 1),
        ("ALS011", _als011, 2),
        ("ALS012", _als012, 2),
        ("ALS015", _als015, 2),
        ("ALS016", _als016, 1),
        ("LIP002", _lip002, 2),
    ],
)
@pytest.mark.parametrize("valid", [True, False], ids=["passing-model", "failing-model"])
def test_ifc4x3_known_answers(
    tmp_path: Path, rule: str, build: Callable[[file, bool], None], failures: int, valid: bool
) -> None:
    model = ifcopenshell.file(schema="IFC4X3")
    build(model, valid)
    rule_id = f"bSI-{rule}"
    out = _run(tmp_path, model)
    counts = out.counts[rule_id]
    found = [f for f in out.findings if f.rule_id == rule_id]
    status, severity = ("warning", "medium") if rule in {"ALB010", "ALS016", "LIP002"} else ("fail", "high")
    assert set(counts) <= {"pass", status}
    assert counts.get(status, 0) == (0 if valid else failures)
    assert len(found) == counts.get(status, 0)
    assert all((f.status, f.severity) == (status, severity) for f in found)
    assert len({f.identity_key for f in found}) == len(found)
    if valid:
        assert counts["pass"] > 0


def test_alignment_registry_provenance_mhi_and_applicability(tmp_path: Path) -> None:
    empty = _run(tmp_path, ifcopenshell.file(schema="IFC4X3"))
    older = _run(tmp_path, ifcopenshell.file(schema="IFC4"))
    config = load_config()
    expected = {
        "ALB002",
        "ALB003",
        "ALB004",
        "ALB010",
        "ALB012",
        "ALB015",
        "ALB021",
        "ALB022",
        "ALB023",
        "ALB030",
        "ALB031",
        "ALB032",
        "ALS004",
        "ALS005",
        "ALS006",
        "ALS007",
        "ALS008",
        "ALS010",
        "ALS011",
        "ALS012",
        "ALS015",
        "ALS016",
        "ALS017",
        "LIP002",
    }
    rules = [m for m in empty.rules if m.id.removeprefix("bSI-") in expected]
    assert len(rules) == len(expected)
    assert set(empty.counts) - set(older.counts) == {m.id for m in rules}
    for meta in rules:
        rule = meta.id.removeprefix("bSI-")
        assert empty.counts[meta.id] == {"not_applicable": 1}
        assert meta.source.kind == "ifc_spec"
        assert meta.source.edition == PINNED_SHA and meta.source.clause == rule
        assert "MIT" in meta.source.reference
        assert f"/{PINNED_SHA}/features/rules/{rule[:3]}/{rule}_" in meta.source.uri
        assert meta.source.uri.endswith(".feature")
        dim = "spatial_integrity" if rule.startswith("ALB") else "geometry_integrity"
        assert config.dimension_of(meta.id) == dim


def test_bad_aggregate_does_not_hide_other_alignments(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4X3")
    a, b, c = (_root(model, "Alignment") for _ in range(3))
    _root(model, "RelAggregates", RelatedObjects=[a])  # missing RelatingObject
    _rel(model, "Aggregates", b, a)
    _rel(model, "Aggregates", a, b)  # cycle with no IfcProject
    _rel(model, "Aggregates", _root(model, "Project"), c)
    out = _run(tmp_path, model)
    assert out.counts["bSI-ALB004"] == {"pass": 1, "fail": 2}
    assert {f.global_id for f in out.findings if f.rule_id == "bSI-ALB004"} == {a.GlobalId, b.GlobalId}


def test_alb004_accepts_a_project_aggregate_path_through_a_facility(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4X3")
    project, bridge, alignment = (_root(model, cls) for cls in ("Project", "Bridge", "Alignment"))
    _rel(model, "Aggregates", project, bridge)
    _rel(model, "Aggregates", bridge, alignment)
    assert _run(tmp_path, model).counts["bSI-ALB004"] == {"pass": 1}


def test_alb012_fails_a_parabolic_segment_with_equal_gradients(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4X3")
    params = _vertical_params(model, kind="PARABOLICARC", length=10.0, radius=500.0)
    params.EndGradient = params.StartGradient
    segment = _root(model, "AlignmentSegment", DesignParameters=params)
    _rel(model, "Nests", _root(model, "AlignmentVertical"), segment)
    out = _run(tmp_path, model)
    assert out.counts["bSI-ALB012"] == {"fail": 1}
    assert [f.issue_key for f in out.findings if f.rule_id == "bSI-ALB012"] == ["radius:parabolic"]


def test_audit_persists_and_scores_alignment_checks(audit_env, tmp_path: Path) -> None:  # noqa: F811
    engine, _, files = audit_env
    model = ifcopenshell.file(schema="IFC4X3")
    alignment = _root(model, "Alignment")
    _rel(model, "Aggregates", _root(model, "Project"), alignment)
    _rel(model, "Nests", alignment, _root(model, "AlignmentHorizontal"))
    path = tmp_path / "infrastructure.ifc"
    model.write(str(path))
    model_id = projects.ensure_model(engine, "Demo", "Alignment")
    rev = revisions.ingest(engine, model_id, path, files_dir=files).revision_id
    run = audits.run_audit(engine, rev, files_dir=files)
    stored = [f for f in audits.load_findings(engine, run.audit_run_id) if f.rule_id == "bSI-ALB010"]
    assert [(f.global_id, f.severity) for f in stored] == [(alignment.GlobalId, "medium")]
    assert run.counts["bSI-ALB010"] == {"warning": 1}
    assert "bSI-ALB010" in run.completeness["required_rule_ids"]
    assert run.mhi.dimensions["spatial_integrity"].warnings >= 1
