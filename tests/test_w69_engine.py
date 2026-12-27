"""W69 engine lane: regressions from the correctness audit."""

from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
from ifctester import ids

from axiom.extract import extract
from axiom.extract.snapshot import Snapshot
from axiom.ids import run_ids
from axiom.report.sources import norm_coverage
from axiom.revision import diff
from axiom.rules.engine import run_rules
from axiom.score.completeness import rule_completeness
from axiom.score.gate import GatePolicy, decide, ids_evaluated
from axiom.tep import measure_tep
from tests.test_conclusion import FIXTURE, _build, _finding, fake_register  # noqa: F401 - fixture


def _model(path: Path, *, units: bool = True, walls: int = 0, gid: bool = True) -> Path:
    f = ifcopenshell.file(schema="IFC4")
    project = f.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), Name="p")
    if units:
        metre = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")
        project.UnitsInContext = f.create_entity("IfcUnitAssignment", Units=[metre])
    for i in range(walls):
        point = f.create_entity("IfcCartesianPoint", Coordinates=(float(i * 1000), 0.0, 0.0))
        placement = f.create_entity(
            "IfcLocalPlacement",
            RelativePlacement=f.create_entity("IfcAxis2Placement3D", Location=point),
        )
        f.create_entity(
            "IfcWall",
            GlobalId=ifcopenshell.guid.new() if gid else None,
            Name=f"w{i}",
            ObjectPlacement=placement,
        )
    f.write(str(path))
    return path


def test_tep_of_a_building_without_occupied_storeys_does_not_crash(tmp_path):
    path = _model(tmp_path / "empty.ifc")
    f = ifcopenshell.open(str(path))
    f.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="b")
    storeys = [i for i in measure_tep(f) if i.key == "storeys"]
    assert storeys and storeys[0].measured is None


def test_missing_length_unit_leaves_dimensions_unknown_and_blocks_acceptance(tmp_path):
    snap = extract(_model(tmp_path / "nounit.ifc", units=False, walls=3))
    assert all(e.origin_m is None for e in snap.elements)
    out = run_rules(snap, 1)
    completeness = rule_completeness(out.counts, [m.id for m in out.rules])
    gate = decide(100.0, [], waived=set(), ids_checked=True, coverage=100.0, policy=GatePolicy(),
                  completeness=completeness)  # fmt: skip
    assert "GEO-003" in completeness["unresolved_rule_ids"]
    assert gate["decision"] == "undecided"
    assert measure_tep(ifcopenshell.open(str(tmp_path / "nounit.ifc"))) == []


def test_declared_length_unit_still_gives_origins(tmp_path):
    snap = extract(_model(tmp_path / "unit.ifc", walls=2))
    assert [e.origin_m for e in snap.elements] == [(0.0, 0.0, 0.0), (1000.0, 0.0, 0.0)]


PACK_RULE = {"id": "IDS:p", "source": {"kind": "ids", "reference": "pack@1 [draft] p"}}
CUSTOMER_RULE = {"id": "IDS:c", "source": {"kind": "ids", "reference": "c"}}


def test_passing_pack_rule_does_not_stand_in_for_the_customer_ids():
    counts = {"IDS:p": {"pass": 1}, "IDS:c": {"not_applicable": 1}}
    rules = [PACK_RULE, CUSTOMER_RULE]
    assert not ids_evaluated(counts, rules)
    assert ids_evaluated(counts | {"IDS:c": {"fail": 1}}, rules)
    assert ids_evaluated(counts, [PACK_RULE])  # no customer IDS in this audit


def test_customer_ids_version_mismatch_blocks():
    assert not ids_evaluated({"IDS:p": {"pass": 1}}, [PACK_RULE], "IDS targets IFC4; model is IFC2X3")


def test_section_with_needed_input_is_only_partly_assessed(fake_register):  # noqa: F811
    rule, key = FIXTURE["АР"]
    needs = _finding(rule, key, status="insufficient_data")
    summary = {
        "counts": {rule: {"pass": 1, "insufficient_data": 1}},
        "rules": [{"id": rule, "source": {"reference": needs.evidence["document"],
                                          "clause": needs.evidence["clause"]}}],
    }  # fmt: skip
    block = _build([needs], summary=summary).sections[0]
    assert block.verdict == "partly_assessed"


def _changed(snap: Snapshot, **update) -> set[str]:
    head = snap.elements[0].model_copy(update=update)
    new = snap.model_copy(update={"elements": (head, *snap.elements[1:])})
    return {c.path for c in diff(snap, new).changes}


def test_diff_detects_move_class_and_storey(tmp_path):
    snap = extract(_model(tmp_path / "a.ifc", walls=1))
    assert _changed(snap, origin_m=(0.5, 0.0, 0.0)) == {"placement"}
    assert _changed(snap, origin_m=(0.0002, 0.0, 0.0)) == set()
    assert _changed(snap, ifc_class="IfcColumn") == {"class"}
    assert _changed(snap, storey_global_id="S2") == {"storey"}
    assert _changed(snap, storey_global_id="S2", container_global_id="S2") == {"container"}


def _description_ids(path: Path) -> Path:
    specs = ids.Ids(title="t")
    spec = ids.Specification(name="walls", ifcVersion=["IFC4"], identifier="W1")
    spec.applicability.append(ids.Entity(name="IFCWALL"))
    spec.requirements.append(ids.Attribute(name="Description"))
    specs.specifications.append(spec)
    specs.to_xml(str(path))
    return path


def test_entities_without_global_id_get_their_own_finding_keys(tmp_path):
    model = _model(tmp_path / "g.ifc", walls=2, gid=False)
    ids_file = _description_ids(tmp_path / "d.ids")
    first = [f for f in run_ids(model, ids_file, 1).findings if f.status == "fail"]
    assert len({f.identity_key for f in first}) == 2
    assert all(f.global_id is None for f in first)
    again = [f for f in run_ids(model, ids_file, 1).findings if f.status == "fail"]
    assert [f.identity_key for f in again] == [f.identity_key for f in first]


def test_identical_entities_without_global_id_stay_apart(tmp_path):
    f = ifcopenshell.file(schema="IFC4")
    f.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new())
    f.create_entity("IfcWall")
    f.create_entity("IfcWall")
    f.write(str(tmp_path / "same.ifc"))
    out = run_ids(tmp_path / "same.ifc", _description_ids(tmp_path / "d.ids"), 1)
    assert len({x.identity_key for x in out.findings if x.status == "fail"}) == 2


def test_insufficient_data_is_not_a_norm_verdict():
    register = {
        "review_status": "draft",
        "documents": [{"designation": "X", "clauses": [{"implemented": "KZ-NORM-1"}]}],
    }
    rules = [{"id": "KZ-NORM-1", "source": {"reference": "X"}}]
    (row,) = norm_coverage({"KZ-NORM-1": {"insufficient_data": 2}}, rules, register)
    assert (row["implemented"], row["not_run"], row["insufficient"]) == (0, 1, 2)
