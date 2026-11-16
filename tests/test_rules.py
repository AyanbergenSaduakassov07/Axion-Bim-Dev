from collections import defaultdict

import pytest

from axiom.extract import extract
from axiom.findings import CheckStatus, identity_key
from axiom.rules import CheckResult, RuleMeta, Scope, builtin_rules, run_rules
from axiom.rules.engine import is_subclass
from axiom.score import load_config
from tests.conftest import load_expected
from tests.test_fixtures import FIXTURES

# Hand-authored defect lists in expected/*.yaml -> the rule that must report them.
DEFECT_RULE = {"missing_material": "MAT-001", "no_geometry": "GEO-001", "uncontained": "SPA-001"}


def findings_by_rule(output) -> dict[str, list]:
    got: dict[str, list] = defaultdict(list)
    for f in output.findings:
        if f.status == "insufficient_data":  # explanations, not defects
            continue
        got[f.rule_id].append(f.evidence["names"] if f.rule_id == "GEO-002" else f.element_name)
    return {k: sorted(v) for k, v in got.items()}


@pytest.mark.parametrize("name", FIXTURES)
def test_fixture_produces_exactly_its_expected_findings(name, ifc_path):
    defects = load_expected(name)["defects"]
    want = {rule: sorted(defects[key]) for key, rule in DEFECT_RULE.items() if defects[key]}
    if defects["duplicate_guid"]:
        want["GEO-002"] = sorted(sorted(g) for g in defects["duplicate_guid"])
    assert findings_by_rule(run_rules(extract(ifc_path(name)), model_id=1)) == want


def test_findings_carry_evidence_and_stable_identity(ifc_path):
    out = run_rules(extract(ifc_path("missing_material")), model_id=7)
    c2 = next(f for f in out.findings if f.element_name == "C2")
    assert (c2.rule_id, c2.status, c2.severity, c2.issue_key) == (
        "MAT-001",
        "fail",
        "high",
        "material:missing",
    )
    assert c2.identity_key == identity_key(7, "MAT-001", c2.global_id, "material:missing")
    assert c2.expected and c2.actual is not None and c2.rule_version


def test_counts_cover_every_rule_and_status(ifc_path):
    out = run_rules(extract(ifc_path("missing_material")), model_id=1)
    assert out.counts["MAT-001"] == {"pass": 8, "fail": 2}  # 4 columns + 4 beams + 2 slabs
    assert set(out.counts) == {r.meta.id for r in builtin_rules()}


def test_rule_exception_becomes_error_not_crash(ifc_path):
    def boom(element, ctx):
        raise ValueError("bad rule")

    broken = RuleMeta("TST-001", "1", "boom", "metadata", "low", "naming", Scope.ELEMENT, ("IfcColumn",), "x")
    out = run_rules(extract(ifc_path("clean")), model_id=1, rules=[(broken, boom)])
    assert out.counts["TST-001"] == {"error": 4}
    assert all(f.status == CheckStatus.ERROR and "bad rule" in f.message for f in out.findings)


def test_containment_is_insufficient_data_when_model_has_no_storeys(ifc_path):
    snap = extract(ifc_path("clean"))
    no_storeys = snap.model_copy(
        update={"spatial": tuple(n for n in snap.spatial if n.ifc_class != "IfcBuildingStorey")}
    )
    assert run_rules(no_storeys, model_id=1).counts["SPA-001"] == {"insufficient_data": 16}


def test_aggregate_parent_with_geometric_children_passes_geometry(ifc_path):
    snap = extract(ifc_path("no_geometry"))
    b3 = next(e for e in snap.elements if e.name == "B3")
    els = tuple(
        e.model_copy(update={"parent_global_id": b3.global_id}) if e.name == "C1" else e
        for e in snap.elements
    )
    out = run_rules(snap.model_copy(update={"elements": els}), model_id=1)
    assert findings_by_rule(out)["GEO-001"] == ["B4"]


def test_subclasses_match_parent_applicability(ifc_path):
    snap = extract(ifc_path("missing_material"))
    els = tuple(
        e.model_copy(update={"ifc_class": "IfcColumnStandardCase"}) if e.name == "C2" else e
        for e in snap.elements
    )
    assert (
        "C2" in findings_by_rule(run_rules(snap.model_copy(update={"elements": els}), model_id=1))["MAT-001"]
    )


def test_check_result_defaults():
    assert CheckResult(CheckStatus.PASS).evidence == {}


def test_containment_uses_facility_structure_when_model_has_no_storeys(ifc_path):
    """IFC 4.3 infrastructure: elements sit in IfcFacility / IfcFacilityPart, never in a storey."""
    snap = extract(ifc_path("clean"))
    storey = next(n for n in snap.spatial if n.ifc_class == "IfcBuildingStorey")
    infra = snap.model_copy(
        update={
            "spatial": tuple(
                n.model_copy(update={"ifc_class": "IfcBridgePart"})
                if n.ifc_class == "IfcBuildingStorey"
                else n
                for n in snap.spatial
            ),
            "elements": tuple(
                e.model_copy(
                    update={
                        "storey_global_id": None,
                        "container_global_id": None if e.name == "C1" else storey.global_id,
                    }
                )
                for e in snap.elements
            ),
        }
    )
    counts = run_rules(infra, model_id=1).counts["SPA-001"]
    assert counts == {"pass": 15, "fail": 1}


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3", "IFC4X3_ADD2"])
def test_subclass_check_resolves_every_supported_schema_name(schema):
    """IFC 4.3 files declare FILE_SCHEMA('IFC4X3'); ifcopenshell registers it as IFC4X3_ADD2."""
    assert is_subclass(schema, "IfcColumn", "IfcElement")


def test_aggregated_parts_take_name_and_classification_from_their_parent(ifc_path):
    """ArchiCAD layer parts (IfcBuildingElementPart in an IfcRelAggregates) are unnamed by design."""
    snap = extract(ifc_path("clean"))
    parent = next(e for e in snap.elements if e.name == "W1")
    part = parent.model_copy(
        update={"global_id": "0PartOfW1xxxxxxxxxxxxx", "step_id": 999999,
                "ifc_class": "IfcBuildingElementPart", "name": None, "classifications": (),
                "parent_global_id": parent.global_id}
    )  # fmt: skip
    counts = run_rules(snap.model_copy(update={"elements": (*snap.elements, part)}), model_id=1).counts
    assert counts["MET-001"].get("not_applicable") == 1 and "fail" not in counts["MET-001"]
    assert counts["CLS-001"].get("not_applicable") == 1


def test_virtual_elements_are_not_extracted(tmp_path):
    import ifcopenshell.api  # noqa: PLC0415

    f = ifcopenshell.api.run("project.create_file", version="IFC4")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcVirtualElement")
    ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcWall", name="W")
    f.write(str(tmp_path / "v.ifc"))
    assert [e.ifc_class for e in extract(tmp_path / "v.ifc").elements] == ["IfcWall"]


def test_an_element_far_from_the_rest_of_the_model_is_flagged(ifc_path):
    snap = extract(ifc_path("clean"))
    stray = next(e for e in snap.elements if e.name == "C2")
    moved = stray.model_copy(update={"origin_m": (5000.0, 0.0, 0.0)})
    snap = snap.model_copy(update={"elements": tuple(moved if e is stray else e for e in snap.elements)})
    out = run_rules(snap, model_id=1)
    [f] = [f for f in out.findings if f.rule_id == "GEO-003"]
    assert (f.element_name, f.status, f.issue_key) == ("C2", CheckStatus.WARNING, "placement:far")
    assert f.evidence["distance_m"] > 4990 and f.evidence["limit_m"] == 1000
    assert "fail" not in out.counts["GEO-003"]


def test_far_element_rule_is_insufficient_data_without_enough_placements(ifc_path):
    snap = extract(ifc_path("clean"))
    snap = snap.model_copy(
        update={"elements": tuple(e.model_copy(update={"origin_m": None}) for e in snap.elements)}
    )
    assert set(run_rules(snap, model_id=1).counts["GEO-003"]) == {"insufficient_data"}


def _edit(snap, name: str, **update):
    return snap.model_copy(
        update={
            "elements": tuple(e.model_copy(update=update) if e.name == name else e for e in snap.elements)
        }
    )


def test_an_axis_only_element_fails_the_body_representation_check(ifc_path):
    snap = _edit(
        extract(ifc_path("clean")),
        "W1",
        representation_types=("Curve2D",),
        representation_identifiers=("Axis",),
    )
    [f] = [f for f in run_rules(snap, model_id=1).findings if f.rule_id == "GEO-001"]
    assert (f.element_name, f.status, f.issue_key) == ("W1", CheckStatus.FAIL, "geometry:no_body")
    assert f.actual == "Axis"


def test_an_element_whose_base_quantities_are_all_zero_fails(ifc_path):
    snap = extract(ifc_path("clean"))
    c1 = next(e for e in snap.elements if e.name == "C1")
    zeros = tuple(q.model_copy(update={"value": 0.0, "si_value": 0.0}) for q in c1.quantities)
    [f] = [
        f
        for f in run_rules(_edit(snap, "C1", quantities=zeros), model_id=1).findings
        if f.rule_id == "QTO-001"
    ]
    assert (f.element_name, f.status, f.issue_key) == ("C1", CheckStatus.FAIL, "qto:base_zero")


def test_an_element_sharing_a_globalid_with_a_storey_is_a_duplicate(ifc_path):
    snap = extract(ifc_path("clean"))
    storey = next(n for n in snap.spatial if n.ifc_class == "IfcBuildingStorey")
    [f] = [
        f
        for f in run_rules(_edit(snap, "W1", global_id=storey.global_id), model_id=1).findings
        if f.rule_id == "GEO-002"
    ]
    assert (f.status, f.issue_key, f.global_id) == (CheckStatus.FAIL, "guid:duplicate", storey.global_id)
    assert f.evidence["ifc_classes"] == ["IfcBuildingStorey", "IfcWall"]


def test_all_zero_base_quantities_also_warn_as_a_separate_heuristic(ifc_path):
    snap = extract(ifc_path("clean"))
    c1 = next(e for e in snap.elements if e.name == "C1")
    zeros = tuple(q.model_copy(update={"value": 0.0, "si_value": 0.0}) for q in c1.quantities)
    out = run_rules(_edit(snap, "C1", quantities=zeros), model_id=1)
    [old] = [f for f in out.findings if f.rule_id == "QTO-001"]
    [warning] = [f for f in out.findings if f.rule_id == "QTO-003"]
    assert (old.status, old.issue_key, old.rule_version) == (CheckStatus.FAIL, "qto:base_zero", "2")
    assert (warning.status, warning.issue_key, warning.severity) == (
        CheckStatus.WARNING,
        "quantity:all_zero",
        "medium",
    )
    assert warning.evidence["quantities"] == [
        {"qto": q.qto, "name": q.name, "value": q.value, "unit": q.unit} for q in zeros
    ]
    for q in zeros:
        assert f"{q.value} {q.unit}" in warning.actual
        assert f"{q.value} {q.unit}" in warning.expected
    [meta] = [r for r in out.rules if r.id == "QTO-003"]
    assert (meta.version, meta.category, meta.dimension, meta.source.kind) == (
        "1",
        "quantity",
        "quantity",
        "heuristic",
    )
    assert meta.applies_to == next(r for r in out.rules if r.id == "QTO-001").applies_to
    assert load_config().dimension_of(meta.id) == "property_completeness"


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ([(0.0, "METRE"), (-1.23456789012345, "SQUARE_METRE")], "warning"),
        ([(0.0, "METRE"), (0.0, "CUBIC_METRE")], "warning"),
        ([(1e-12, "MILLIMETRE"), (0.0, "CUBIC_METRE")], "pass"),
        ([(-1.0, "METRE"), (2.0, "SQUARE_METRE")], "pass"),
        ([(0.0, "METRE"), (1.0, None), (1.0, "KILOGRAM")], "warning"),
        ([], "not_applicable"),
    ],
)
def test_quantity_heuristic_uses_only_dimensional_values(ifc_path, values, status):
    snap = extract(ifc_path("clean"))
    el = snap.elements[0]
    quantities = tuple(
        el.quantities[0].model_copy(update={"value": v, "si_value": v, "unit": unit}) for v, unit in values
    )
    snap = snap.model_copy(update={"elements": (el.model_copy(update={"quantities": quantities}),)})
    out = run_rules(snap, model_id=1)
    assert out.counts["QTO-003"] == {status: 1}
    if status == "warning":
        [finding] = [f for f in out.findings if f.rule_id == "QTO-003"]
        dimensional = [q for q in quantities if q.unit not in (None, "KILOGRAM")]
        assert finding.evidence["quantities"] == [
            {"qto": q.qto, "name": q.name, "value": q.value, "unit": q.unit} for q in dimensional
        ]
        for q in dimensional:
            assert f"{q.value} {q.unit}" in finding.actual


@pytest.mark.parametrize(
    "update",
    [
        {"name": "Count", "unit": None},
        {"name": "GrossWeight", "unit": "KILOGRAM"},
        {"name": "Time", "unit": "SECOND"},
        {"unit": None},
        {"qto": "OtherQuantities"},
        {"method": "geometry"},
    ],
)
def test_quantity_heuristic_excludes_other_quantity_kinds_and_sources(ifc_path, update):
    snap = extract(ifc_path("clean"))
    el = snap.elements[0]
    q = el.quantities[0].model_copy(update={"value": 0.0, "si_value": 0.0, **update})
    snap = snap.model_copy(update={"elements": (el.model_copy(update={"quantities": (q,)}),)})
    assert run_rules(snap, model_id=1).counts["QTO-003"] == {"not_applicable": 1}


@pytest.mark.parametrize(
    ("update", "status"),
    [
        ({"has_representation": False}, "not_applicable"),
        ({"representation_identifiers": ("Axis",)}, "not_applicable"),
        ({"representation_identifiers": None}, "insufficient_data"),
        ({"ifc_class": "IfcBuildingElementProxy"}, "not_applicable"),
    ],
)
def test_quantity_heuristic_needs_an_eligible_element_with_a_body(ifc_path, update, status):
    snap = extract(ifc_path("clean"))
    el = snap.elements[0]
    zeros = tuple(q.model_copy(update={"value": 0.0, "si_value": 0.0}) for q in el.quantities)
    el = el.model_copy(update={"quantities": zeros, **update})
    out = run_rules(snap.model_copy(update={"elements": (el,)}), model_id=1)
    assert out.counts["QTO-003"] == {status: 1}
    if status == "insufficient_data":
        [f] = [f for f in out.findings if f.rule_id == "QTO-003"]
        assert f.evidence["missing_inputs"] == ["IfcShapeRepresentation.RepresentationIdentifier"]


@pytest.mark.parametrize(
    ("field", "issue_key"),
    [("name", "storey:duplicate_name"), ("elevation_m", "storey:duplicate_elevation")],
)
def test_duplicate_storey_names_and_elevations_fail(ifc_path, field, issue_key):
    snap = extract(ifc_path("clean"))
    first, second = [s for s in snap.spatial if s.ifc_class == "IfcBuildingStorey"]
    duplicate = second.model_copy(update={field: getattr(first, field)})
    snap = snap.model_copy(update={"spatial": tuple(duplicate if s is second else s for s in snap.spatial)})
    out = run_rules(snap, model_id=1)
    findings = [f for f in out.findings if f.rule_id == "SPA-002"]
    assert out.counts["SPA-002"] == {"fail": 2}
    assert {f.issue_key for f in findings} == {issue_key}
    assert {f.status for f in findings} == {CheckStatus.FAIL}
    assert {f.evidence["global_id"] for f in findings} == {first.global_id, second.global_id}
