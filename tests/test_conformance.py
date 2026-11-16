"""Bounded local IFC validation (P15 Task 4): known answers for each adapter outcome."""

import ifcopenshell
import pytest

from axiom.conformance import EXPRESS_LAYER, SCHEMA_LAYER, validate_file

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


def test_inside_a_daemonic_job_worker_it_validates_in_process(ifc_path, monkeypatch):
    from types import SimpleNamespace  # noqa: PLC0415

    monkeypatch.setattr(
        "axiom.conformance.multiprocessing.current_process", lambda: SimpleNamespace(daemon=True)
    )
    assert validate_file(ifc_path("clean"), timeout_s=TIMEOUT).status == "completed"

    def boom(*_a):
        raise RuntimeError("validator broke")

    monkeypatch.setattr("axiom.conformance._worker", boom)
    r = validate_file(ifc_path("clean"), timeout_s=TIMEOUT)
    assert (r.status, r.error, r.layers_checked) == ("error", "validator broke", ())
