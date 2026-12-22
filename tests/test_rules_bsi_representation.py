"""Known-answer IFC models for the buildingSMART representation and MVD checks."""

from collections.abc import Callable
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score.mhi import load_config


def _root(model: file, cls: str, **attrs: object) -> entity_instance:
    return model.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **attrs)


def _context(model: file, *, precision: float = 0.125) -> entity_instance:
    origin = model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    return model.createIfcGeometricRepresentationContext(
        None, "Model", 3, precision, model.createIfcAxis2Placement3D(origin), None
    )


def _shape(
    model: file,
    context: entity_instance,
    identifier: str,
    kind: str,
    item: entity_instance | None = None,
) -> entity_instance:
    item = item if item is not None else model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    return model.createIfcShapeRepresentation(context, identifier, kind, [item])


def _product(model: file, cls: str, *shapes: entity_instance) -> entity_instance:
    return _root(model, cls, Representation=model.createIfcProductDefinitionShape(Representations=shapes))


def _gem002(model: file, valid: bool) -> None:
    ctx = _context(model)
    body = _shape(model, ctx, "Body", "Brep")
    other = _shape(model, ctx, "FootPrint" if valid else "Axis", "Curve2D")
    _product(model, "IfcSpace", body, other)


def _gem003(model: file, valid: bool) -> None:
    ctx = _context(model)
    body = _shape(model, ctx, "Body", "SweptSolid")
    other = _shape(model, ctx, "Axis" if valid else "Body", "Curve3D")
    _product(model, "IfcWall", body, other)
    _product(model, "IfcWall", body)


def _gem004(model: file, valid: bool) -> None:
    _product(
        model, "IfcWall", _shape(model, _context(model), "Body" if valid else "Wrong_Value", "SweptSolid")
    )


def _gem052(model: file, valid: bool) -> None:
    ctx = _context(model)
    model.createIfcGeometricRepresentationSubContext(
        "Body" if valid else "Wrong_Value", "Model", ParentContext=ctx, TargetView="MODEL_VIEW"
    )


def _gem011(model: file, valid: bool) -> None:
    point = model.createIfcCartesianPoint((0.0, 0.0))
    line = model.createIfcLine(point, model.createIfcVector(model.createIfcDirection((1.0, 0.0)), 1.0))
    old = model.createIfcCompositeCurveSegment("DISCONTINUOUS", True, line)
    zero = model.createIfcLengthMeasure(0.0)
    new = model.createIfcCurveSegment(
        "DISCONTINUOUS", model.createIfcAxis2Placement2D(point), zero, zero, line
    )
    curve = model.createIfcCompositeCurve([old, old if valid else new], False)
    shape = _shape(model, _context(model), "Axis", "Curve2D", curve)
    _product(model, "IfcWall", shape)


def _gem051(model: file, valid: bool) -> None:
    context = _context(model)
    _root(model, "IfcProject", RepresentationContexts=[context] if valid else None)


def _gem111(model: file, valid: bool) -> None:
    first = model.createIfcCartesianPoint((0.0, 0.0))
    mid = model.createIfcCartesianPoint((1.0, 1.0))
    last = first if valid else model.createIfcCartesianPoint((0.0625, 0.0))
    curve = model.createIfcPolyline([first, mid, last])
    _shape(model, _context(model), "Axis", "Curve2D", curve)


def _gem112(model: file, valid: bool) -> None:
    points = model.createIfcCartesianPointList2D([(0.0, 0.0), (1.0, 0.0), (0.0625, 0.0), (0.25, 0.0)])
    indices = model.createIfcLineIndex((1, 4 if valid else 3, 2))
    curve = model.createIfcIndexedPolyCurve(points, [indices])
    _shape(model, _context(model), "Axis", "Curve2D", curve)


def _gem113(model: file, valid: bool) -> None:
    points = model.createIfcCartesianPointList2D([(0.0, 0.0), (0.5, 0.125 if valid else 0.0625), (1.0, 0.0)])
    curve = model.createIfcIndexedPolyCurve(points, [model.createIfcArcIndex((1, 2, 3))])
    _shape(model, _context(model), "Axis", "Curve2D", curve)


def _bbx001(model: file, valid: bool) -> None:
    ctx = _context(model)
    _product(model, "IfcWall", _shape(model, ctx, "Box" if valid else "Body", "BoundingBox"))


def _ifc430(model: file, valid: bool) -> None:
    model.header.file_description.description = ("ViewDefinition [referenceview]",)
    if valid:
        model.createIfcCartesianPoint((0.0, 0.0))
    else:
        model.createIfcAlignmentHorizontal()


def _ifc431(model: file, valid: bool) -> None:
    model.header.file_description.description = ("ViewDefinition [Alignment-basedView]",)
    model.createIfcAlignmentHorizontal()  # explicitly excluded only in ReferenceView
    if not valid:
        model.createIfcIShapeProfileDef()


def _run(tmp_path: Path, model: file) -> AuditOutput:
    path = tmp_path / "representation.ifc"
    model.write(str(path))
    return run_bsi(path, 1)


_TETRA = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _gem001(model: file, valid: bool) -> None:
    faces = [(1, 3, 2), (1, 2, 4), (2, 3, 4), (1, 4, 3) if valid else (1, 3, 4)]  # one flipped face
    points = model.createIfcCartesianPointList3D(_TETRA)
    model.createIfcTriangulatedFaceSet(points, None, True, faces)


def _brp002(model: file, valid: bool) -> None:
    shift = 0.0 if valid else 5.0  # the second triangle shares an edge, or floats apart
    second = tuple((x + shift, y, z) for x, y, z in (_TETRA[0], _TETRA[3], _TETRA[1]))
    loops = (_TETRA[:3], second)
    faces = [
        model.createIfcFace(
            [
                model.createIfcFaceOuterBound(
                    model.createIfcPolyLoop([model.createIfcCartesianPoint(c) for c in loop]), True
                )
            ]
        )
        for loop in loops
    ]
    model.createIfcOpenShell(faces)


def _brp003(model: file, valid: bool) -> None:
    lift = 0.0 if valid else 0.01  # one corner of the quad off the plane, far beyond 1e-5
    quad = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, lift), (0.0, 1.0, 0.0))
    loop = model.createIfcPolyLoop([model.createIfcCartesianPoint(c) for c in quad])
    model.createIfcOpenShell([model.createIfcFace([model.createIfcFaceOuterBound(loop, True)])])


def _swe001(model: file, valid: bool) -> None:
    # a square, or the same corners as a bow tie whose diagonals cross
    corners = (
        ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        if valid
        else ((0.0, 0.0), (1.0, 1.0), (1.0, 0.0), (0.0, 1.0))
    )
    points = [model.createIfcCartesianPoint(c) for c in corners]
    model.createIfcArbitraryClosedProfileDef("AREA", None, model.createIfcPolyline([*points, points[0]]))


@pytest.mark.parametrize(
    ("rule", "build", "bad_status"),
    [
        ("GEM001", _gem001, "fail"),
        ("SWE001", _swe001, "fail"),
        ("BRP003", _brp003, "fail"),
        ("BRP002", _brp002, "fail"),
        ("GEM002", _gem002, "fail"),
        ("GEM003", _gem003, "fail"),
        ("GEM004", _gem004, "fail"),
        ("GEM011", _gem011, "fail"),
        ("GEM051", _gem051, "warning"),
        ("GEM052", _gem052, "warning"),
        ("GEM111", _gem111, "fail"),
        ("GEM112", _gem112, "fail"),
        ("GEM113", _gem113, "fail"),
        ("BBX001", _bbx001, "fail"),
        ("IFC430", _ifc430, "warning"),
        ("IFC431", _ifc431, "warning"),
    ],
)
@pytest.mark.parametrize("valid", [True, False], ids=["passing-model", "failing-model"])
def test_representation_known_answers(
    tmp_path: Path, rule: str, build: Callable[[file, bool], None], bad_status: str, valid: bool
) -> None:
    # GEM002 is IFC2X3-only since bSI 981a206
    model = ifcopenshell.file(schema="IFC2X3" if rule == "GEM002" else "IFC4X3")
    build(model, valid)
    output = _run(tmp_path, model)
    rule_id = f"bSI-{rule}"
    assert rule_id in output.counts
    counts = output.counts[rule_id]
    findings = [finding for finding in output.findings if finding.rule_id == rule_id]
    assert set(counts) <= {"pass", bad_status}
    if valid:
        assert counts["pass"] > 0
        assert not findings
    else:
        severity = "medium" if bad_status == "warning" else "high"
        assert [(finding.status, finding.severity) for finding in findings] == [(bad_status, severity)]
        assert counts[bad_status] == 1


def test_empty_older_model_has_rule_provenance_and_no_applicable_population(tmp_path: Path) -> None:
    output = _run(tmp_path, ifcopenshell.file(schema="IFC2X3"))
    config = load_config()
    rules = [
        meta
        for meta in output.rules
        if meta.id.startswith(("bSI-GEM", "bSI-BBX", "bSI-BRP", "bSI-SWE", "bSI-IFC43"))
    ]
    assert len(rules) == 17
    for meta in rules:
        assert output.counts[meta.id] == {"not_applicable": 1}
        assert meta.source.edition == PINNED_SHA
        assert "MIT" in meta.source.reference
        assert meta.source.uri.endswith(".feature")
        dimension = "model_consistency" if meta.id.startswith("bSI-IFC") else "geometry_integrity"
        assert config.dimension_of(meta.id) == dimension


def test_polyloop_uses_largest_referencing_context_precision(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4")
    points = [model.createIfcCartesianPoint(xy) for xy in ((0.0, 0.0), (1.0, 0.0), (0.05, 0.0))]
    loop = model.createIfcPolyLoop(points)
    bound = model.createIfcFaceOuterBound(loop, True)
    face = model.createIfcFace([bound])
    shell = model.createIfcOpenShell([face])
    item = model.createIfcShellBasedSurfaceModel([shell])
    _shape(model, _context(model, precision=0.01), "Body", "SurfaceModel", item)
    _shape(model, _context(model, precision=0.1), "Body", "SurfaceModel", item)
    assert _run(tmp_path, model).counts["bSI-GEM111"] == {"fail": 1}


@pytest.mark.parametrize(("schema", "view"), [("IFC4", "ReferenceView"), ("IFC4X3", "DesignTransferView")])
def test_mvd_scope_requires_both_matching_schema_and_view(tmp_path: Path, schema: str, view: str) -> None:
    model = ifcopenshell.file(schema=schema)
    model.header.file_description.description = (f"ViewDefinition [{view}]",)
    model.createIfcIShapeProfileDef()
    output = _run(tmp_path, model)
    assert output.counts["bSI-IFC430"] == {"not_applicable": 1}
    assert output.counts["bSI-IFC431"] == {"not_applicable": 1}


def test_gem004_ifc2x3_checks_types_only_as_bsi_has_no_identifier_list(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC2X3")
    ctx = model.createIfcGeometricRepresentationContext(
        None,
        "Model",
        3,
        1e-5,
        model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0))),
        None,
    )
    _product(model, "IfcWall", _shape(model, ctx, "Wrong_Value", "SweptSolid"))
    _product(model, "IfcWall", _shape(model, ctx, "Body", "Wrong_Type"))
    findings = [f for f in _run(tmp_path, model).findings if f.rule_id == "bSI-GEM004"]
    assert [f.actual for f in findings] == ["Wrong_Type"]


def test_gem052_context_without_subcontext_and_empty_identifier_warn(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC4")
    _context(model)
    model.createIfcGeometricRepresentationSubContext(
        None, "Model", ParentContext=_context(model), TargetView="MODEL_VIEW"
    )
    findings = [f for f in _run(tmp_path, model).findings if f.rule_id == "bSI-GEM052"]
    assert sorted(f.status for f in findings) == ["warning", "warning"]
