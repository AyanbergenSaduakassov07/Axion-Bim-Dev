"""Known answers for the pinned buildingSMART property and quantity set rules."""

from pathlib import Path

import ifcopenshell.guid
import pytest
from ifcopenshell import entity_instance, file

from axiom.rules.bsi import PINNED_SHA, run_bsi
from axiom.rules.engine import AuditOutput
from axiom.score import load_config


def _root(model: file, cls: str, **attrs: object) -> entity_instance:
    return model.create_entity(f"Ifc{cls}", GlobalId=ifcopenshell.guid.new(), **attrs)


def _run(tmp_path: Path, model: file) -> AuditOutput:
    path = tmp_path / "sets.ifc"
    model.write(str(path))
    return run_bsi(path, 1)


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3"])
@pytest.mark.parametrize(
    ("name", "member_name", "measure", "owner_cls", "expected"),
    [
        ("Pset_WallCommon", "IsExternal", "IfcBoolean", "Wall", "pass"),
        ("Pset_Unknown", "IsExternal", "IfcBoolean", "Wall", "fail"),
        ("Pset_WallCommon", "Unknown", "IfcBoolean", "Wall", "fail"),
        ("Pset_WallCommon", "IsExternal", "IfcLabel", "Wall", "fail"),
        ("Pset_WallCommon", "IsExternal", "IfcBoolean", "Slab", "fail"),
    ],
)
def test_standard_property_sets(
    tmp_path: Path, *, schema: str, name: str, member_name: str, measure: str, owner_cls: str, expected: str
) -> None:
    model = file(schema=schema)
    value = model.create_entity(measure, True if measure == "IfcBoolean" else "yes")
    member = model.create_entity("IfcPropertySingleValue", Name=member_name, NominalValue=value)
    pset = _root(model, "PropertySet", Name=name, HasProperties=[member])
    owner = _root(model, owner_cls)
    _root(model, "RelDefinesByProperties", RelatedObjects=[owner], RelatingPropertyDefinition=pset)

    output = _run(tmp_path, model)

    assert output.counts["bSI-PSE001"] == {expected: 1}


@pytest.mark.parametrize(
    ("value", "expected"),
    [("NEW", "pass"), ("CustomStatus", "fail"), (None, "pass")],
)
def test_property_enumeration_values(tmp_path: Path, value: str | None, expected: str) -> None:
    model = file(schema="IFC4")
    values = [model.create_entity("IfcLabel", value)] if value else None
    member = model.create_entity("IfcPropertyEnumeratedValue", Name="Status", EnumerationValues=values)
    _root(model, "PropertySet", Name="Pset_WallCommon", HasProperties=[member])

    assert _run(tmp_path, model).counts["bSI-PSE001"] == {expected: 1}


@pytest.mark.parametrize(
    ("predefined_type", "expected"), [("ELECTRICACTUATOR", "pass"), ("HANDOPERATEDACTUATOR", "fail")]
)
def test_occurrence_uses_assigned_type_when_unset(
    tmp_path: Path, predefined_type: str, expected: str
) -> None:
    model = file(schema="IFC4")
    occurrence = _root(model, "Actuator")
    type_object = _root(model, "ActuatorType", PredefinedType=predefined_type)
    _root(model, "RelDefinesByType", RelatedObjects=[occurrence], RelatingType=type_object)
    member = model.create_entity("IfcPropertySingleValue", Name="ActuatorInputPower")
    pset = _root(model, "PropertySet", Name="Pset_ActuatorTypeElectricActuator", HasProperties=[member])
    _root(model, "RelDefinesByProperties", RelatedObjects=[occurrence], RelatingPropertyDefinition=pset)

    assert _run(tmp_path, model).counts["bSI-PSE001"] == {expected: 1}


def test_malformed_source_row_preserves_other_set_results(tmp_path: Path, monkeypatch) -> None:
    import axiom.rules.bsi_psets as psets  # noqa: PLC0415

    real = psets._definitions("IFC2X3", "pset")
    broken = {**real["Pset_ElementShading"], "property_definitions": "[{'instance': Unquoted'}]"}
    monkeypatch.setattr(
        psets,
        "_definitions",
        lambda schema, table: {**real, "Pset_ElementShading": broken} if table == "pset" else {},
    )
    model = file(schema="IFC2X3")
    _root(model, "PropertySet", Name="Pset_ElementShading")
    member = model.create_entity("IfcPropertySingleValue", Name="IsExternal")
    _root(model, "PropertySet", Name="Pset_WallCommon", HasProperties=[member])
    _root(model, "PropertySet", Name="pset_vendor")

    output = _run(tmp_path, model)

    assert output.counts["bSI-PSE001"] == {"error": 1, "pass": 1}
    assert output.counts["bSI-PSE002"] == {"warning": 1}
    assert [f.issue_key for f in output.findings if f.rule_id == "bSI-PSE001"] == ["set:definition"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Vendor_Wall", "pass"),
        ("psET_WallCommon", "warning"),
        ("Psettlement", "warning"),
        ("Pset_WallCommon", "not_applicable"),
        (None, "not_applicable"),
    ],
)
def test_custom_property_set_prefix(tmp_path: Path, name: str | None, expected: str) -> None:
    model = file(schema="IFC4")
    _root(model, "PropertySet", Name=name)

    output = _run(tmp_path, model)

    assert output.counts["bSI-PSE002"] == {expected: 1}
    findings = [f for f in output.findings if f.rule_id == "bSI-PSE002"]
    assert [f.severity for f in findings] == (["medium"] if expected == "warning" else [])


@pytest.mark.parametrize(
    ("schema", "owner_cls", "name", "member_cls", "method", "expected"),
    [
        ("IFC4X3", "WallType", "Qto_WallBaseQuantities", "Length", "BaseQuantities", "pass"),
        ("IFC4", "Wall", "Qto_WallBaseQuantities", "Length", "BaseQuantities", "pass"),
        ("IFC4", "WallType", "Qto_WallBaseQuantities", "Length", "BaseQuantities", "fail"),
        ("IFC4X3", "SlabType", "Qto_WallBaseQuantities", "Length", "BaseQuantities", "fail"),
        ("IFC4X3", "WallType", "Qto_WallBaseQuantities", "Area", "BaseQuantities", "fail"),
        ("IFC4X3", "WallType", "Qto_WallBaseQuantities", "Length", None, "fail"),
        ("IFC4X3", "WallType", "Vendor_Wall", "Length", None, "not_applicable"),
        ("IFC2X3", "WallType", "Qto_WallBaseQuantities", "Length", None, "not_applicable"),
    ],
)
def test_standard_quantity_sets(
    tmp_path: Path,
    *,
    schema: str,
    owner_cls: str,
    name: str,
    member_cls: str,
    method: str | None,
    expected: str,
) -> None:
    model = file(schema=schema)
    member = model.create_entity(f"IfcQuantity{member_cls}", "Length", None, None, 1.0)
    qto = _root(model, "ElementQuantity", Name=name, MethodOfMeasurement=method, Quantities=[member])
    owner = _root(model, owner_cls)
    if owner.is_a("IfcTypeObject"):
        owner.HasPropertySets = [qto]
    else:
        _root(model, "RelDefinesByProperties", RelatedObjects=[owner], RelatingPropertyDefinition=qto)

    assert _run(tmp_path, model).counts["bSI-QTY001"] == {expected: 1}


def test_pset_and_qto_metadata_and_empty_population(tmp_path: Path) -> None:
    output = _run(tmp_path, file(schema="IFC4"))
    rules = {meta.id: meta for meta in output.rules}
    config = load_config()

    for rule, severity in [("PSE001", "high"), ("PSE002", "medium"), ("QTY001", "high")]:
        rule_id = f"bSI-{rule}"
        meta = rules[rule_id]
        assert output.counts[rule_id] == {"not_applicable": 1}
        assert meta.severity == severity
        assert meta.source.edition == PINNED_SHA
        assert f"features/rules/{rule[:3]}/{rule}_" in meta.source.reference
        assert "(MIT)" in meta.source.reference
        assert config.dimension_of(rule_id) == "property_completeness"


def test_definition_without_data_type_is_not_applicable_not_a_crash():
    from axiom.rules.bsi_psets import _value_checks  # noqa: PLC0415

    f = ifcopenshell.file(schema="IFC4")
    member = f.create_entity(
        "IfcPropertySingleValue", Name="X", NominalValue=f.create_entity("IfcLabel", "a")
    )
    (res,) = _value_checks(member, "member:X", {"instance": None})
    assert res.status.value == "not_applicable"  # resolved: it must not leave the gate undecided


def test_every_pinned_definition_parses():
    """Upstream quoting typos (see data/bsi/README.md) must not turn whole sets into execution errors."""
    from axiom.rules.bsi_psets import _definitions, _members  # noqa: PLC0415

    tables = [(s, "pset") for s in ("IFC2X3", "IFC4", "IFC4X3")] + [(s, "qto") for s in ("IFC4", "IFC4X3")]
    bad = [
        (schema, name)
        for schema, table in tables
        for name, row in _definitions(schema, table).items()
        if _members(schema, name, row["property_definitions"]) is None
    ]
    assert bad == []


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_door_style_accepts_element_property_sets(tmp_path: Path, schema: str) -> None:
    # bSI 981a206: IfcElement applicability also covers IfcDoorStyle / IfcWindowStyle.
    model = file(schema=schema)
    style = _root(
        model,
        "DoorStyle" if schema == "IFC2X3" else "DoorType",
        **(
            {
                "OperationType": "SINGLE_SWING_LEFT",
                "ConstructionType": "ALUMINIUM",
                "ParameterTakesPrecedence": False,
                "Sizeable": False,
            }
            if schema == "IFC2X3"
            else {"PredefinedType": "DOOR"}
        ),
    )
    member = model.create_entity("IfcPropertySingleValue", Name="ArticleNumber")
    pset = _root(model, "PropertySet", Name="Pset_ManufacturerTypeInformation", HasProperties=[member])
    _root(model, "RelDefinesByProperties", RelatedObjects=[style], RelatingPropertyDefinition=pset)
    assert _run(tmp_path, model).counts["bSI-PSE001"] == {"pass": 1}
