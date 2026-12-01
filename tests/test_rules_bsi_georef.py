"""Known answers for the pinned buildingSMART georeferencing rules."""

from pathlib import Path

import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score import load_config

RULES = ("GRF001", "GRF003", "GRF006", "GRF008")


def _run(tmp_path: Path, model: file) -> AuditOutput:
    path = tmp_path / "georef.ifc"
    model.write(str(path))
    return run_bsi(path, 1)


def _context(model: file) -> entity_instance:
    point = model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    return model.createIfcGeometricRepresentationContext(
        CoordinateSpaceDimension=3, WorldCoordinateSystem=model.createIfcAxis2Placement3D(point)
    )


@pytest.mark.parametrize(
    ("eastings", "status"),
    [
        ((10.0, 10.0), "pass"),
        ((10.0, 20.0), "fail"),
        ((10.0, None), "fail"),
        ((None, 10.0), "fail"),
        ((None, None), "not_applicable"),
        ((None,), "not_applicable"),
    ],
)
def test_compare_coordinate_operations_excluding_source(
    tmp_path: Path, eastings: tuple[float | None, ...], status: str
) -> None:
    model = file(schema="IFC4X3")
    crs = model.createIfcProjectedCRS("EPSG:3857")
    contexts = []
    for easting in eastings:
        context = _context(model)
        contexts.append(context)
        if easting is not None:
            model.createIfcMapConversion(context, crs, easting, 20.0, 30.0)
    model.createIfcGeometricRepresentationSubContext(ParentContext=contexts[0], TargetView="MODEL_VIEW")
    assert _run(tmp_path, model).counts["bSI-GRF001"] == {status: 1}


@pytest.mark.parametrize(
    ("schema", "facility_type", "crs_type"),
    [("IFC4", "IfcBuilding", "IfcProjectedCRS"), ("IFC4X3", "IfcRailway", "IfcGeographicCRS")],
)
@pytest.mark.parametrize("has_crs", [True, False], ids=["with-crs", "without-crs"])
def test_require_crs_when_facilities_exist(
    tmp_path: Path, schema: str, facility_type: str, crs_type: str, has_crs: bool
) -> None:
    model = file(schema=schema)
    model.create_entity(facility_type, GlobalId=ifcopenshell.guid.new())
    if has_crs:
        model.create_entity(crs_type, Name="Test CRS")
    out = _run(tmp_path, model)
    status = "pass" if has_crs else "warning"
    assert out.counts["bSI-GRF003"] == {status: 1}
    assert [f.severity for f in out.findings if f.rule_id == "bSI-GRF003"] == ([] if has_crs else ["medium"])


@pytest.mark.parametrize(
    ("name", "linked_wkt", "status"),
    [
        ("WKT", True, "pass"),
        ("WKT", False, "fail"),
        ("local CRS", True, "fail"),
        ("local CRS", False, "fail"),
        ("EPSG:3857", True, "fail"),
        ("EPSG:3857", False, "not_applicable"),
    ],
)
def test_wkt_name_and_reference_must_agree(tmp_path: Path, name: str, linked_wkt: bool, status: str) -> None:
    model = file(schema="IFC4X3")
    crs = model.createIfcProjectedCRS(name)
    if linked_wkt:
        model.createIfcWellKnownText('LOCAL_CS["Test CRS",UNIT["metre",1]]', crs)
    out = _run(tmp_path, model)
    assert set(out.counts["bSI-GRF006"]) == {status}


@pytest.mark.parametrize(
    ("first", "second", "failing_attribute"),
    [
        ("IfcLengthMeasure", "IfcLengthMeasure", None),
        ("IfcPositiveLengthMeasure", "IfcLengthMeasure", "FirstCoordinate"),
        ("IfcLengthMeasure", "IfcPositiveLengthMeasure", "SecondCoordinate"),
        ("IfcLengthMeasure", "IfcPlaneAngleMeasure", "SecondCoordinate"),
        (None, "IfcLengthMeasure", None),
    ],
)
def test_rigid_operation_uses_exact_measure_types(
    tmp_path: Path, first: str | None, second: str, failing_attribute: str | None
) -> None:
    model = file(schema="IFC4X3")
    operation = model.createIfcRigidOperation(
        SourceCRS=_context(model), TargetCRS=model.createIfcProjectedCRS("EPSG:3857")
    )
    if first:
        operation.FirstCoordinate = model.create_entity(first, 10.0)
    operation.SecondCoordinate = model.create_entity(second, 20.0)
    out = _run(tmp_path, model)
    counts = out.counts["bSI-GRF008"]
    assert counts == ({"pass": 1, "fail": 1} if failing_attribute else {"pass": 2 if first else 1})
    findings = [f for f in out.findings if f.rule_id == "bSI-GRF008"]
    if failing_attribute:
        assert len(findings) == 1
        assert failing_attribute in findings[0].issue_key
        assert findings[0].severity == "high"
    else:
        assert findings == []


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3"])
def test_georef_registry_provenance_scoring_and_empty_population(tmp_path: Path, schema: str) -> None:
    out = _run(tmp_path, file(schema=schema))
    config = load_config()
    rules = {meta.id: meta for meta in out.rules}
    for rule in RULES:
        rule_id = f"bSI-{rule}"
        meta = rules[rule_id]
        assert out.counts[rule_id] == {"not_applicable": 1}
        assert meta.source.edition == PINNED_SHA
        assert meta.source.clause == rule
        assert "MIT" in meta.source.reference
        assert f"/{PINNED_SHA}/features/rules/GRF/{rule}_" in meta.source.uri
        assert meta.source.uri.endswith(".feature")
        assert config.dimension_of(rule_id) == "spatial_integrity"
