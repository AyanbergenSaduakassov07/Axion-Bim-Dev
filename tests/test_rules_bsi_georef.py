"""Known answers for the pinned buildingSMART georeferencing rules."""

from pathlib import Path

import ifcopenshell.api
import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score import load_config

RULES = ("GRF001", "GRF003", "GRF004", "GRF005", "GRF006", "GRF007", "GRF008")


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


@pytest.mark.parametrize(
    ("name", "datum", "vertical", "status"),
    [
        ("EPSG:32642", "EPSG:4326", "EPSG:5705", {"pass": 2}),  # UTM 42N, WGS 84; vertical datum is GRF007 only
        (
            "EPSG:32642",
            "EPSG:6326",
            None,
            {"pass": 2},
        ),  # a datum code identifies a geodetic datum (bSI 981a206)
        ("EPSG:32642", "EPSG:32642", None, {"pass": 1, "fail": 1}),  # a projected CRS is not a datum
        ("EPSG:32642", "EPSG:5705", None, {"pass": 1, "fail": 1}),  # a vertical code is the wrong kind
        ("EPSG:999999", None, None, {"fail": 1}),
        ("Local grid", "WGS84", None, {"pass": 1}),  # a known datum name; the Name needs no EPSG prefix
        ("Local grid", "Euref89", None, {"pass": 1}),  # documented example name
        ("Local grid", "Nowhere datum", None, {"not_applicable": 1}),  # unknown name: no verdict
        (
            "Local grid",
            "North American Vertical Datum 1988",
            None,
            {"fail": 1},
        ),  # a vertical datum name in the geodetic field
    ],
)
def test_epsg_codes_exist_in_the_dataset(
    tmp_path: Path, name: str, datum: str | None, vertical: str | None, status: dict
) -> None:
    model = file(schema="IFC4")
    model.createIfcProjectedCRS(name, None, datum, vertical)
    assert _run(tmp_path, model).counts["bSI-GRF004"] == status


@pytest.mark.parametrize(
    ("vertical", "status"),
    [
        ("EPSG:5705", "pass"),
        ("5941: NN2000", "pass"),
        ("EPSG:9705", "fail"),
        ("EPSG:32642", "fail"),
        ("EPSG:999999", "fail"),
        ("EPSG 5705", "pass"),
        ("EPSG-5705", "fail"),
        ("WGS84", "fail"),
        ("Nowhere datum", "not_applicable"),
    ],
    ids=[
        "vertical",
        "code-first",
        "compound",
        "projected",
        "unknown-code",
        "spaced",
        "malformed",
        "geodetic-name",
        "unknown",
    ],
)
def test_vertical_datum_identifies_a_vertical_datum(tmp_path: Path, vertical: str, status: str) -> None:
    model = file(schema="IFC4")
    model.createIfcProjectedCRS("EPSG:32642", None, None, vertical)
    assert _run(tmp_path, model).counts["bSI-GRF007"] == {status: 1}


@pytest.mark.parametrize(
    ("prefix", "crs_name", "scale", "status"),
    [
        (None, "EPSG:32642", None, "pass"),  # metre project on a metre CRS
        ("MILLI", "EPSG:32642", None, "warning"),
        ("MILLI", "EPSG:32642", 0.001, "pass"),  # bSI 981a206 quotient: project unit / CRS unit
        ("MILLI", "EPSG:32642", 1000.0, "warning"),
        (None, "EPSG:2227", None, "warning"),  # California zone 3 in US survey feet
        (None, "WKT", None, "warning"),  # no unique horizontal unit can be read
    ],
)
def test_map_conversion_scale_reflects_units(
    tmp_path: Path, prefix: str | None, crs_name: str, scale: float | None, status: str
) -> None:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject")
    length = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix=prefix)
    ifcopenshell.api.unit.assign_unit(model, units=[length])
    crs = model.createIfcProjectedCRS(crs_name)
    model.createIfcMapConversion(_context(model), crs, 0.0, 0.0, 0.0, None, None, scale)
    assert _run(tmp_path, model).counts["bSI-GRF005"] == {status: 1}


def test_bad_vertical_datum_is_one_finding(tmp_path: Path) -> None:
    model = file(schema="IFC4")
    model.createIfcProjectedCRS("EPSG:32642", None, "EPSG:4326", "EPSG:32642")
    out = _run(tmp_path, model)
    assert [f.rule_id for f in out.findings if f.rule_id.startswith("bSI-GRF")] == ["bSI-GRF007"]
