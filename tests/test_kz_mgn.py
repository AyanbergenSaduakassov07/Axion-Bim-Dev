"""Known-answer IFCs for the opt-in, advisory МГН checks."""

import math
from dataclasses import replace
from pathlib import Path

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.repo.db import get_engine, migrate
from axiom.rules.engine import AuditOutput
from axiom.rules.kz_mgn import run_mgn
from axiom.score.gate import GatePolicy
from axiom.services import audits, gate, projects, revisions, standards
from axiom.standards import resolve

DOOR = "KZ-MGN-001"
SLOPE = "KZ-MGN-002"
RAMP_WIDTH = "KZ-MGN-003"


def _model() -> ifcopenshell.file:
    model = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject")
    project.UnitsInContext = model.createIfcUnitAssignment(
        [
            model.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE"),
            model.createIfcSIUnit(None, "PLANEANGLEUNIT", None, "RADIAN"),
        ]
    )
    return model


def _element(model: ifcopenshell.file, ifc_class: str) -> ifcopenshell.entity_instance:
    return ifcopenshell.api.run("root.create_entity", model, ifc_class=ifc_class)


def _pset(product: ifcopenshell.entity_instance, set_name: str, **values: object) -> None:
    model = product.file
    pset = ifcopenshell.api.run("pset.add_pset", model, product=product, name=set_name)
    ifcopenshell.api.run("pset.edit_pset", model, pset=pset, properties=values)


def _door(
    model: ifcopenshell.file, overall: float, clear: float | None = None, *, accessible: bool | None = True
) -> ifcopenshell.entity_instance:
    door = _element(model, "IfcDoor")
    door.OverallWidth = overall
    values = {} if accessible is None else {"HandicapAccessible": accessible, "IsExternal": True}
    if clear is not None:
        values["ClearWidth"] = model.createIfcPositiveLengthMeasure(clear)
    if values:
        _pset(door, "Pset_DoorCommon", **values)
    return door


def _qto(product: ifcopenshell.entity_instance, set_name: str, value: float) -> None:
    model = product.file
    qto = ifcopenshell.api.run("pset.add_qto", model, product=product, name=set_name)
    qto.Quantities = [model.createIfcQuantityLength("ClearWidth", None, None, value)]


def _run(tmp_path: Path, model: ifcopenshell.file) -> AuditOutput:
    path = tmp_path / "mgn.ifc"
    model.write(str(path))
    return run_mgn(path, 1)


def test_door_width_distinguishes_clear_and_overall(tmp_path):
    model = _model()
    narrow = _door(model, 850)
    wide = _door(model, 1000, 900)
    narrow_clear = _door(model, 1000, 880)
    narrow_clear.IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[-1].Unit = model.createIfcSIUnit(
        None, "LENGTHUNIT", None, "METRE"
    )
    narrow_clear.IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[
        -1
    ].NominalValue = model.createIfcPositiveLengthMeasure(0.88)
    borderline = _door(model, 900)
    qto = _door(model, 1050)
    _qto(qto, "Qto_DoorBaseQuantities", 950)
    unmarked = _door(model, 850, accessible=None)
    _door(model, 750, accessible=False)

    result = _run(tmp_path, model)
    assert result.counts[DOOR] == {"pass": 2, "fail": 2, "insufficient_data": 2, "not_applicable": 1}
    findings = {f.global_id: f for f in result.findings if f.rule_id == DOOR}
    assert set(findings) == {e.GlobalId for e in (narrow, narrow_clear, borderline, unmarked)}
    assert findings[narrow.GlobalId].status == "fail"
    assert "OverallWidth" in findings[narrow.GlobalId].message
    assert findings[narrow_clear.GlobalId].actual == "0.88 m"
    assert findings[borderline.GlobalId].status == "insufficient_data"
    assert "OverallWidth" in findings[borderline.GlobalId].message
    assert "4.3.2.4" in findings[narrow.GlobalId].message
    assert any(r.id == DOOR and "4.3.2.4" in r.source.clause for r in result.rules)
    assert wide.GlobalId not in findings and qto.GlobalId not in findings


def _axis(ramp: ifcopenshell.entity_instance, rise: float) -> None:
    model = ramp.file
    context = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    points = [model.createIfcCartesianPoint(p) for p in ((0.0, 0.0, 0.0), (1000.0, 0.0, rise))]
    axis = model.createIfcShapeRepresentation(context, "Axis", "Curve3D", [model.createIfcPolyline(points)])
    ramp.Representation = model.createIfcProductDefinitionShape(None, None, [axis])


def test_ramp_slope_and_clear_width_use_ifc_units_and_per_flight_evidence(tmp_path):
    model = _model()
    steep = _element(model, "IfcRampFlight")
    gentle = _element(model, "IfcRampFlight")
    constrained = _element(model, "IfcRampFlight")
    geometry = _element(model, "IfcRamp")
    parent = _element(model, "IfcRamp")
    model.createIfcRelAggregates(ifcopenshell.guid.new(), None, None, None, parent, [steep, gentle])
    _pset(
        steep,
        "Pset_RampFlightCommon",
        Slope=model.createIfcPlaneAngleMeasure(math.atan(0.1)),
        ClearWidth=1100,
    )
    _pset(gentle, "Pset_RampFlightCommon", Slope=model.createIfcPlaneAngleMeasure(math.atan(0.05)))
    degree = ifcopenshell.api.run("unit.add_conversion_based_unit", model, name="degree")
    slope = gentle.IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[0]
    slope.NominalValue = model.createIfcPlaneAngleMeasure(math.degrees(math.atan(0.05)))
    slope.Unit = degree
    _qto(gentle, "Qto_RampFlightBaseQuantities", 1200)
    _pset(constrained, "Pset_RampFlightCommon", Slope=model.createIfcPlaneAngleMeasure(math.atan(0.07)))
    _axis(geometry, 30.0)

    result = _run(tmp_path, model)
    assert result.counts[SLOPE] == {"pass": 2, "fail": 1, "insufficient_data": 1, "not_applicable": 1}
    assert result.counts[RAMP_WIDTH] == {"pass": 1, "fail": 1, "insufficient_data": 1}
    findings = {(f.rule_id, f.global_id): f for f in result.findings}
    assert findings[SLOPE, steep.GlobalId].actual == "10%"
    assert "4.3.2.30" in findings[SLOPE, steep.GlobalId].message
    assert "constrained" in findings[SLOPE, constrained.GlobalId].message
    assert "4.3.2.22" in findings[RAMP_WIDTH, steep.GlobalId].message


@pytest.mark.parametrize("fixture", ["clean", "rev1"])
def test_mgn_is_opt_in_and_has_no_effect_on_the_gate(tmp_path, ifc_path, fixture):
    engine = get_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    migrate(engine)
    project_id = projects.create_project(engine, "Test")
    model_id = projects.create_model(engine, project_id, "Architecture")
    gate.set_policy(engine, project_id, GatePolicy(min_score=0, block_severity="info", require_ids=False))
    model = ifcopenshell.open(str(ifc_path(fixture)))
    _door(model, 0.8)
    _door(model, 0.9)
    fire_exit = _element(model, "IfcDoor")  # G-19: a too-narrow evacuation exit is advisory too
    fire_exit.OverallWidth = 0.7
    _pset(fire_exit, "Pset_DoorCommon", FireExit=True, HandicapAccessible=False)
    path = tmp_path / "fixture_with_doors.ifc"
    model.write(str(path))
    files = tmp_path / "files"
    revision = revisions.ingest(engine, model_id, path, files_dir=files).revision_id

    default = audits.run_audit(engine, revision, files_dir=files)
    assert DOOR not in default.counts and "KZ-FIRE-001" not in default.counts
    pack = replace(resolve("KZ", "building", "design")[0], ids_files=())
    selected = audits.run_audit(engine, revision, files_dir=files, packs=[pack])
    assert selected.counts[DOOR] == {"fail": 1, "insufficient_data": 1, "not_applicable": 1}
    assert selected.counts["KZ-FIRE-001"]["fail"] == 1
    assert selected.mhi == default.mhi
    assert selected.completeness == default.completeness
    # The norm-coverage statement legitimately lists the extra pack; the verdict must not move.
    without_coverage = lambda run_id: {  # noqa: E731
        k: v for k, v in gate.audit_gate(engine, run_id).items() if k != "coverage"
    }
    assert without_coverage(selected.audit_run_id) == without_coverage(default.audit_run_id)

    standards.set_selection(engine, project_id, "KZ", "building")
    project_run = audits.run_audit(engine, revision, files_dir=files)
    assert project_run.counts[DOOR] == selected.counts[DOOR]
    disabled = audits.run_audit(engine, revision, files_dir=files, packs=[])
    assert DOOR not in disabled.counts
