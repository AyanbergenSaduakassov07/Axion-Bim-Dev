"""Known-answer IFC pairs and an audit through the project standards selection."""

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
import pytest
import yaml

from axiom.repo.db import get_engine, migrate
from axiom.services import audits, gate, projects, revisions, standards
from axiom.standards import resolver

HOSTED = "hosted_opening_filling"
AGGREGATES = "IfcRelAggregates"
CONTAINED = "IfcRelContainedInSpatialStructure"
RULE_ID = "PROP-CONSISTENCY:customer:match"


def _spec(
    relation: str = HOSTED,
    left: str = "IfcDoor",
    right: str = "IfcWall",
    comparator: str = "equal",
) -> dict:
    return {
        "relation": relation,
        "left": {"ifc_class": left, "property": "TestLeft.Value"},
        "right": {"ifc_class": right, "property": "TestRight.Value"},
        "comparator": comparator,
        "source": "Customer design assignment §4",
    }


def _pack(root: Path, rules: dict, *, json_config: bool = False) -> resolver.Pack:
    folder = root / "customer"
    folder.mkdir(exist_ok=True)
    filename = "pairs.json" if json_config else "pairs.yaml"
    body = json.dumps(rules) if json_config else yaml.safe_dump(rules)
    (folder / filename).write_text(body, encoding="utf-8")
    (folder / "sources.yaml").write_text("{}\n", encoding="utf-8")
    (root / "index.yaml").write_text(yaml.safe_dump({"packs": [{
        "id": "customer", "version": "1", "jurisdiction": "KZ", "object_types": ["building"],
        "stages": ["design"], "status": "draft", "path": "customer", "ids": [],
        "property_consistency": filename,
    }]}), encoding="utf-8")  # fmt: skip
    return resolver.resolve("KZ", "building", "design", root=root)[0]


def _entity(model, ifc_class, **attrs):
    return model.create_entity(ifc_class, GlobalId=ifcopenshell.guid.new(), **attrs)


def _property(model, obj, pset_name, value):
    value_type = {str: "IfcLabel", int: "IfcInteger", bool: "IfcBoolean"}[type(value)]
    prop = model.create_entity(
        "IfcPropertySingleValue", Name="Value", NominalValue=model.create_entity(value_type, value)
    )
    pset = _entity(model, "IfcPropertySet", Name=pset_name, HasProperties=[prop])
    _entity(model, "IfcRelDefinesByProperties", RelatedObjects=[obj], RelatingPropertyDefinition=pset)


def _pair(model, relation):
    if relation == HOSTED:
        left = _entity(model, "IfcDoor")
        opening = _entity(model, "IfcOpeningElement")
        right = _entity(model, "IfcWall")
        _entity(model, "IfcRelFillsElement", RelatingOpeningElement=opening, RelatedBuildingElement=left)
        _entity(model, "IfcRelVoidsElement", RelatedOpeningElement=opening, RelatingBuildingElement=right)
    elif relation == AGGREGATES:
        left, right = _entity(model, "IfcWall"), _entity(model, "IfcBuildingElementPart")
        _entity(model, relation, RelatingObject=left, RelatedObjects=[right])
    else:
        left, right = _entity(model, "IfcBuildingStorey"), _entity(model, "IfcWall")
        _entity(model, relation, RelatingStructure=left, RelatedElements=[right])
    return left, right


@pytest.mark.parametrize(
    ("relation", "comparator", "values", "status"),
    [
        (HOSTED, "equal", ("EI60", "EI60"), "pass"),
        (HOSTED, "equal", ("EI60", "EI90"), "fail"),
        (HOSTED, "equal", (None, "EI90"), "insufficient_data"),
        (HOSTED, "equal", ("EI60", None), "insufficient_data"),
        (AGGREGATES, "left_ge_right", (2, 1), "pass"),
        (AGGREGATES, "left_ge_right", (1, 2), "fail"),
        (CONTAINED, "left_le_right", (1, 2), "pass"),
        (CONTAINED, "left_le_right", (2, 1), "fail"),
        (CONTAINED, "left_le_right", ("EI60", "EI90"), "insufficient_data"),
        (HOSTED, "equal", (False, False), "pass"),
    ],
)
def test_compares_only_related_elements(tmp_path, relation, comparator, values, status):
    model = ifcopenshell.file(schema="IFC4")
    left, right = _pair(model, relation)
    for element, name, value in zip((left, right), ("TestLeft", "TestRight"), values, strict=True):
        if value is not None:
            _property(model, element, name, value)
    _entity(model, right.is_a())  # same class, unrelated
    path = tmp_path / "pair.ifc"
    model.write(str(path))
    spec = _spec(relation, left.is_a(), right.is_a(), comparator)
    pack = _pack(tmp_path, {"match": spec}, json_config=relation == CONTAINED)

    (out,) = standards.run_property_consistency_packs([pack], path, 1)

    assert out.counts == {RULE_ID: {status: 1}}
    assert out.rules[0].source.clause == "Annex Б, table Б.1, item 14"
    assert spec["source"] in out.rules[0].source.reference
    if status == "pass":
        assert not out.findings
    else:
        (finding,) = out.findings
        assert (finding.status, finding.global_id) == (status, left.GlobalId)
        assert finding.evidence["right_global_id"] == right.GlobalId


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4X3"])
def test_hosted_filling_respects_class_filters_and_subclasses(tmp_path, schema):
    model = ifcopenshell.file(schema=schema)
    left, right = _pair(model, HOSTED)
    _property(model, left, "TestLeft", "EI60")
    _property(model, right, "TestRight", "EI60")
    path = tmp_path / "pair.ifc"
    model.write(str(path))
    pack = _pack(tmp_path, {"match": _spec(right="IfcElement"), "window": _spec(left="IfcWindow")})

    (out,) = standards.run_property_consistency_packs([pack], path, 1)

    assert out.counts == {RULE_ID: {"pass": 1}, "PROP-CONSISTENCY:customer:window": {"not_applicable": 1}}


def test_missing_ifc_is_not_evaluated(tmp_path):
    pack = _pack(tmp_path, {"match": _spec()})
    (out,) = standards.run_property_consistency_packs([pack], tmp_path / "absent.ifc", 1)
    assert out.counts == {RULE_ID: {"not_evaluated": 1}}


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({"relation": "anything"}, "relation"),
        ({"comparator": "!="}, "comparator"),
        ({"left": {"ifc_class": "IfcUnknown", "property": "TestLeft.Value"}}, "IFC object class"),
        ({"left": {"ifc_class": "IfcDoor", "property": "TestLeft"}}, r"pset\.property"),
        ({"source": " "}, "source"),
        ({"threshold": 5}, "threshold"),
    ],
)
def test_refuses_invalid_pack_configuration(tmp_path, override, error):
    pack = _pack(tmp_path, {"match": _spec() | override})
    with pytest.raises(ValueError, match=rf"pairs\.yaml[\s\S]*{error}"):
        standards.run_property_consistency_packs([pack], tmp_path / "unused.ifc", 1)


def test_selected_pack_preserves_gate_on_existing_fixture(tmp_path, monkeypatch, ifc_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'project.db'}")
    migrate(engine)
    project = projects.create_project(engine, "Customer")
    model = projects.create_model(engine, project, "Model")
    files = tmp_path / "files"
    path = tmp_path / "clean.ifc"
    ifc = ifcopenshell.open(str(ifc_path("clean")))
    for storey in ifc.by_type("IfcBuildingStorey"):
        _property(ifc, storey, "TestLeft", "REI90")
    ifc.write(str(path))
    rev = revisions.ingest(engine, model, path, files_dir=files).revision_id
    gate.set_stage(engine, rev, "design")
    gate.set_policy(engine, project, gate.GatePolicy(min_score=0, require_ids=False))
    baseline = audits.run_audit(engine, rev, files_dir=files)
    before = gate.audit_gate(engine, baseline.audit_run_id)
    assert before["decision"] == "accepted"

    spec = _spec(CONTAINED, "IfcBuildingStorey", "IfcWall")
    spec["right"]["property"] = "Pset_WallCommon.FireRating"
    missing = spec | {"right": {"ifc_class": "IfcWall", "property": "TestRight.Missing"}}
    pack = _pack(tmp_path, {"match": spec, "missing": missing})
    monkeypatch.setattr(resolver, "standards_root", lambda: tmp_path)
    standards.set_selection(engine, project, "KZ", "building")
    checked = audits.run_audit(engine, rev, files_dir=files)

    assert RULE_ID not in baseline.counts
    assert checked.counts[RULE_ID] == {"fail": 6}
    assert checked.counts["PROP-CONSISTENCY:customer:missing"] == {"insufficient_data": 6}
    assert checked.reproducibility["packs"][0]["sha256"] == pack.hash
    assert checked.mhi == baseline.mhi
    assert checked.completeness == baseline.completeness
    assert gate.audit_gate(engine, checked.audit_run_id) == before
