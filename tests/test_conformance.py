"""Bounded local IFC validation (P15 Task 4): known answers for each adapter outcome."""

import ifcopenshell
import ifcopenshell.guid
import ifcopenshell.validate
import pytest

from axiom.conformance import EXPRESS_LAYER, SCHEMA_LAYER, _assertion, validate_file

TIMEOUT = 120.0


def _save(f, tmp_path, name="m.ifc"):
    path = tmp_path / name
    f.write(str(path))
    return path


def test_clean_file_completes_with_no_assertions_and_names_its_layers(ifc_path):
    r = validate_file(ifc_path("clean"), timeout_s=TIMEOUT)
    assert (r.status, r.schema, r.assertions) == ("completed", "IFC4", ())
    assert r.layers_checked == (SCHEMA_LAYER, EXPRESS_LAYER)
    assert "buildingsmart_normative_rules" in r.layers_not_checked
    assert r.source_sha256 and r.resources["seconds"] >= 0 and r.resources["peak_rss_mb"] > 0


def test_schema_only_run_declares_express_rules_not_checked(ifc_path):
    r = validate_file(ifc_path("clean"), timeout_s=TIMEOUT, express_rules=False)
    assert r.layers_checked == (SCHEMA_LAYER,)
    assert EXPRESS_LAYER in r.layers_not_checked


def test_duplicate_globalid_is_an_assertion_with_step_id_and_globalid(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    storey, wall = f.by_type("IfcBuildingStorey")[0], f.by_type("IfcWall")[0]
    wall.GlobalId = storey.GlobalId
    r = validate_file(_save(f, tmp_path), timeout_s=TIMEOUT)
    [a] = [a for a in r.assertions if a.rule == "IfcRoot.UR1"]
    assert (a.layer, a.global_id) == (SCHEMA_LAYER, storey.GlobalId)
    assert a.step_id in (storey.id(), wall.id())


def test_express_where_rule_violation_is_reported_in_the_express_layer(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    qset = next(q for q in f.by_type("IfcElementQuantity") if q.Quantities)
    qset.Quantities = (*qset.Quantities, qset.Quantities[0])  # same name twice
    path = _save(f, tmp_path)
    assert not [a for a in validate_file(path, timeout_s=TIMEOUT, express_rules=False).assertions]
    found = validate_file(path, timeout_s=TIMEOUT).assertions
    assert any(a.layer == EXPRESS_LAYER and "UniqueQuantityNames" in a.message for a in found)


def test_malformed_step_is_not_reported_clean(ifc_path, tmp_path):
    path = tmp_path / "bad.ifc"
    path.write_text(ifc_path("clean").read_text().replace("IFCWALL(", "IFCWALL((", 1))
    r = validate_file(path, timeout_s=TIMEOUT)
    assert r.status == "completed" and r.assertions_total > 0


def test_unsupported_schema_is_unsupported_with_no_layer_checked(ifc_path, tmp_path):
    path = tmp_path / "ifc5.ifc"
    path.write_text(ifc_path("clean").read_text().replace("FILE_SCHEMA(('IFC4'))", "FILE_SCHEMA(('IFC5'))"))
    r = validate_file(path, timeout_s=TIMEOUT)
    assert (r.status, r.schema, r.layers_checked) == ("unsupported", "IFC5", ())
    assert "Unsupported schema" in (r.error or "")


@pytest.mark.parametrize(
    ("make", "timeout", "needle"),
    [(lambda p: p, 0.001, "time limit"), (lambda p: p.with_name("missing.ifc"), TIMEOUT, "not found")],
)
def test_timeout_and_missing_file_are_errors_not_passes(ifc_path, make, timeout, needle):
    r = validate_file(make(ifc_path("clean")), timeout_s=timeout)
    assert (r.status, r.assertions, r.layers_checked) == ("error", (), ())
    assert needle in (r.error or "")


def test_inside_a_daemonic_job_worker_it_uses_a_bounded_subprocess(ifc_path, monkeypatch, tmp_path):
    from types import SimpleNamespace  # noqa: PLC0415

    monkeypatch.setattr(
        "axiom.conformance.multiprocessing.current_process", lambda: SimpleNamespace(daemon=True)
    )
    assert validate_file(ifc_path("clean"), timeout_s=TIMEOUT).status == "completed"

    r = validate_file(tmp_path / "missing.ifc", timeout_s=TIMEOUT)
    assert r.status == "error" and r.layers_checked == ()
    assert "worker crashed" in r.error


def test_error_text_carries_no_machine_path_into_the_hashed_manifest(tmp_path):
    r = validate_file(tmp_path / "missing.ifc", timeout_s=TIMEOUT)
    assert "missing.ifc" in r.error and str(tmp_path) not in r.error


def test_header_violation_is_named_by_its_entity_not_by_the_for_instance_line():
    """simplebim-edited V&L export: FILE_NAME with an empty author list (real Schependomlaan file)."""
    message = (
        "For instance:\n    FILE_NAME('V_L.ifc','2015-03-02T15:09:57',(),(),'EDM','Exporter',$)\n      ^^"
    )
    assert _assertion({"message": message})["rule"] == "FILE_NAME"
    assert _assertion({"message": "For instance:\n    #12=IfcWall('x',$)"})["rule"] == "IfcWall"


def test_invalid_base64_globalid_violation_is_named_by_attribute() -> None:
    model = ifcopenshell.file(schema="IFC4")
    wall = model.create_entity("IfcWall", GlobalId="not-base64")
    logger = ifcopenshell.validate.json_logger()

    ifcopenshell.validate.validate(model, logger, express_rules=True)

    [statement] = logger.statements
    assert statement["message"].startswith("On instance:\n")
    assert "\nIfcGloballyUniqueId base64 validation:\n" in statement["message"]
    assertion = _assertion(statement)
    assert (assertion["rule"], assertion["layer"], assertion["global_id"]) == (
        "GlobalId",
        SCHEMA_LAYER,
        wall.GlobalId,
    )


def test_quantity_set_violation_is_reported_on_the_owning_element(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    qset = next(q for q in f.by_type("IfcElementQuantity") if q.Quantities and q.DefinesOccurrence)
    qset.Quantities = (*qset.Quantities, qset.Quantities[0])
    owner = qset.DefinesOccurrence[0].RelatedObjects[0]
    found = validate_file(_save(f, tmp_path), timeout_s=TIMEOUT).assertions
    [a] = [a for a in found if "UniqueQuantityNames" in a.rule]
    assert (a.global_id, a.step_id) == (owner.GlobalId, qset.id())  # re-exports regenerate the qset GUID


def test_relationship_without_objects_reports_no_volatile_global_id(ifc_path, tmp_path):
    f = ifcopenshell.open(str(ifc_path("clean")))
    pset = f.createIfcPropertySet(ifcopenshell.guid.new(), None, "Orphan", None, ())
    f.createIfcRelDefinesByProperties(ifcopenshell.guid.new(), None, None, None, (), pset)
    found = validate_file(_save(f, tmp_path), timeout_s=TIMEOUT).assertions
    rel = [a for a in found if a.rule.endswith("RelatedObjects")]
    assert rel and all(a.global_id is None for a in rel)  # re-exports regenerate the rel GUID
