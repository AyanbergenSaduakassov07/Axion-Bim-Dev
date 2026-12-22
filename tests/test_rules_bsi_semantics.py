"""Known answers for the buildingSMART semantics checks."""

from collections.abc import Callable
from pathlib import Path

import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.findings import Severity
from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score import load_config


def _root(model: file, kind: str, **attrs: object) -> entity_instance:
    return model.create_entity(f"Ifc{kind}", GlobalId=ifcopenshell.guid.new(), **attrs)


def _run(tmp_path: Path, model: file) -> AuditOutput:
    path = tmp_path / "semantics.ifc"
    model.write(str(path))
    return run_bsi(path, 1)


def test_ifc101_accepts_official_schema_identifier(tmp_path: Path) -> None:
    out = _run(tmp_path, file(schema="IFC4X3_ADD2"))
    assert out.counts["bSI-IFC101"] == {"pass": 1}
    assert load_config().dimension_of("bSI-IFC101") == "model_consistency"


def test_ifc101_rejects_unofficial_schema_identifier(tmp_path: Path) -> None:
    model = file(schema="IFC4X3_ADD2")
    model.header.file_schema.schema_identifiers = ("IFC4X3_ADD1",)

    out = _run(tmp_path, model)

    assert out.counts["bSI-IFC101"] == {"fail": 1}
    (finding,) = out.findings
    assert finding.rule_id == "bSI-IFC101"
    assert finding.severity == Severity.HIGH
    assert finding.actual == "IFC4X3_ADD1"
    assert finding.step_id is None


def _deprecated(model: file, valid: bool) -> None:
    _root(model, "BuildingStorey", Elevation=None if valid else 3.0)


def _placement(model: file, parent: entity_instance | None = None) -> entity_instance:
    point = model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    return model.createIfcLocalPlacement(parent, model.createIfcAxis2Placement3D(point))


def _resource_reference(model: file, valid: bool) -> None:
    placement = _placement(model)
    _root(model, "Wall", ObjectPlacement=placement if valid else None)


def _predefined_type(model: file, valid: bool) -> None:
    _root(model, "Wall", PredefinedType="USERDEFINED", ObjectType="Custom" if valid else None)


def _aggregate(model: file, parent: entity_instance, child: entity_instance) -> None:
    _root(model, "RelAggregates", RelatingObject=parent, RelatedObjects=[child])


def _relative_placement(model: file, valid: bool) -> None:
    parent_placement = _placement(model)
    parent = _root(model, "Wall", ObjectPlacement=parent_placement)
    child = _root(model, "Plate", ObjectPlacement=_placement(model, parent_placement if valid else None))
    _aggregate(model, parent, child)


def _door(model: file, valid: bool) -> None:
    _root(
        model,
        "Door",
        UserDefinedOperationType="Custom",
        OperationType="USERDEFINED" if valid else "SINGLE_SWING_LEFT",
    )


def _typed_window(model: file, valid: bool) -> None:
    window = _root(model, "Window", PartitioningType=None if valid else "SINGLE_PANEL")
    window_type = _root(model, "WindowType", PartitioningType="SINGLE_PANEL")
    _root(model, "RelDefinesByType", RelatedObjects=[window], RelatingType=window_type)


def _stair(model: file, valid: bool) -> None:
    _aggregate(model, _root(model, "Stair"), _root(model, "StairFlight" if valid else "Wall"))


def _groups(model: file, valid: bool) -> None:
    a, b, upstream = (_root(model, "System") for _ in range(3))
    _root(model, "RelAssignsToGroup", RelatingGroup=a, RelatedObjects=[b])
    _root(model, "RelAssignsToGroup", RelatingGroup=b, RelatedObjects=[upstream] if valid else [a, upstream])


def _profile(model: file, valid: bool) -> None:
    origin = model.createIfcCartesianPoint((0.0, 0.0))
    axis1 = model.createIfcDirection((1.0 if valid else -1.0, 0.0))
    axis2 = model.createIfcDirection((0.0, 1.0))
    operator = model.createIfcCartesianTransformationOperator2D(axis1, axis2, origin, 1.0)
    model.create_entity("IfcDerivedProfileDef", Operator=operator)


def _mapped_shape(model: file, *, same_type: bool = True, same_identifier: bool = True) -> None:
    point = model.createIfcCartesianPoint((0.0, 0.0, 0.0))
    origin = model.createIfcAxis2Placement3D(point)
    target = model.create_entity("IfcCartesianTransformationOperator3D", LocalOrigin=point)
    first = model.createIfcShapeRepresentation(None, "Body", "GeometricSet", [point])
    second = model.createIfcShapeRepresentation(
        None, "Body" if same_identifier else "Axis", "GeometricSet" if same_type else "Point", [point]
    )
    items = [
        model.createIfcMappedItem(model.createIfcRepresentationMap(origin, rep), target)
        for rep in (first, second)
    ]
    model.createIfcShapeRepresentation(None, "Body", "MappedRepresentation", items)


def _mapped_type(model: file, valid: bool) -> None:
    _mapped_shape(model, same_type=valid)


def _mapped_identifier(model: file, valid: bool) -> None:
    _mapped_shape(model, same_identifier=valid)


@pytest.mark.parametrize(
    ("rid", "schema", "build", "bad_status"),
    [
        ("IFC102", "IFC4X3", _deprecated, "fail"),
        ("IFC106", "IFC4", _resource_reference, "warning"),
        ("OJT001", "IFC4", _predefined_type, "fail"),
        ("OJP001", "IFC4", _relative_placement, "fail"),
        ("BLT001", "IFC4", _door, "fail"),
        ("BLT002", "IFC4X3", _typed_window, "fail"),
        ("BLT003", "IFC4X3", _stair, "warning"),
        ("GRP001", "IFC4X3", _groups, "fail"),
        ("SWE002", "IFC4", _profile, "fail"),
        ("MPD001", "IFC4", _mapped_type, "fail"),
        ("MPD001", "IFC2X3", _mapped_identifier, "fail"),
    ],
)
@pytest.mark.parametrize("valid", [True, False], ids=["pass", "violation"])
def test_known_answers(
    tmp_path: Path,
    rid: str,
    schema: str,
    build: Callable[[file, bool], None],
    bad_status: str,
    *,
    valid: bool,
) -> None:
    model = file(schema=schema)
    build(model, valid)
    out = _run(tmp_path, model)
    rule_id = f"bSI-{rid}"
    counts = out.counts[rule_id]
    findings = [finding for finding in out.findings if finding.rule_id == rule_id]
    if valid:
        assert set(counts) == {"pass"}
        assert not findings
    else:
        assert counts[bad_status] > 0
        assert {finding.status for finding in findings} == {bad_status}
        if rid == "GRP001":
            assert len(findings) == 2  # The third group reaches the cycle but is outside it.


def test_empty_population_provenance_and_scoring(tmp_path: Path) -> None:
    out = _run(tmp_path, file(schema="IFC2X3"))
    expected = {
        "IFC102",
        "IFC106",
        "OJT001",
        "OJP001",
        "BLT001",
        "BLT002",
        "BLT003",
        "GRP001",
        "SWE002",
        "MPD001",
    }
    rules = [meta for meta in out.rules if meta.id.removeprefix("bSI-") in expected]
    assert {meta.id.removeprefix("bSI-") for meta in rules} == expected
    config = load_config()
    for meta in rules:
        assert out.counts[meta.id] == {"not_applicable": 1}
        assert meta.source.edition == PINNED_SHA
        assert "MIT" in meta.source.reference
        assert meta.source.uri.endswith(".feature")
        assert meta.severity == (
            Severity.MEDIUM if meta.id in {"bSI-IFC106", "bSI-BLT003"} else Severity.HIGH
        )
        assert meta.id in config.rules


def test_unset_aggregate_placements_are_reported(tmp_path: Path) -> None:
    model = file(schema="IFC4")
    _aggregate(model, _root(model, "Wall"), _root(model, "Plate"))
    assert _run(tmp_path, model).counts["bSI-OJP001"] == {"fail": 1}


def test_deprecated_inherited_attribute_is_reported_once_with_stable_identity(tmp_path: Path) -> None:
    guid = ifcopenshell.guid.new()
    findings = []
    for offset in (0, 1):
        model = file(schema="IFC4")
        if offset:
            _root(model, "Wall")
        model.create_entity("IfcRelAssignsToGroupByFactor", GlobalId=guid, RelatedObjectsType="PRODUCT")
        (finding,) = (
            finding for finding in _run(tmp_path, model).findings if finding.rule_id == "bSI-IFC102"
        )
        findings.append(finding)
    assert findings[0].step_id != findings[1].step_id
    assert findings[0].identity_key == findings[1].identity_key


@pytest.mark.parametrize(("value", "status"), [(None, "pass"), (0.0, "fail")], ids=["unset", "zero"])
def test_deprecated_attribute_set_to_any_value_fails(tmp_path: Path, value: object, status: str) -> None:
    # bSI 981a206 tests `is ^null^`, not `is empty`: 0. is a value.
    model = file(schema="IFC4X3")
    _root(model, "BuildingStorey", Elevation=value)
    assert _run(tmp_path, model).counts["bSI-IFC102"] == {status: 1}


@pytest.mark.parametrize(
    ("rid", "schema", "cls", "attrs", "present"),
    [
        ("RFT000", "IFC4X3", "Referent", {"PredefinedType": "KILOPOINT"}, True),
        ("RFT000", "IFC4X3", "Wall", {}, False),
        ("RFT000", "IFC4", "Wall", {}, False),
        ("TAS000", "IFC4", "TriangulatedFaceSet", {}, True),
        ("TAS000", "IFC4X3", "Wall", {}, False),
        ("TAS000", "IFC2X3", "Wall", {}, False),
    ],
)
def test_functional_part_activation_rules(  # noqa: PLR0917
    tmp_path: Path, rid: str, schema: str, cls: str, attrs: dict, present: bool
) -> None:
    model = file(schema=schema)
    if cls == "TriangulatedFaceSet":
        model.create_entity(
            "IfcTriangulatedFaceSet",
            Coordinates=model.createIfcCartesianPointList3D([(0.0, 0.0, 0.0)]),
            CoordIndex=[(1, 1, 1)],
        )
    else:
        _root(model, cls, **attrs)
    assert _run(tmp_path, model).counts[f"bSI-{rid}"] == {("pass" if present else "not_applicable"): 1}
