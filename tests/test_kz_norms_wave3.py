"""Known-answer tests for the third wave of declared IFC property checks."""

import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _boundary, _fixture, _part

SCHOOL = "3.02-11-2011"
FIRE = "2.02-01-2023"
WATER = "4.01-101-2012"
EXIT = "Pset_DoorCommon.FireExit"
CLOSER = "Pset_DoorCommon.SelfClosing"
type Flags = dict[str, bool]
type Case = tuple[str, str, str, Flags, Flags]

CASES: tuple[Case, ...] = (
    (SCHOOL, "5.3.4", "IfcDoor", {EXIT: True}, {"HasVisibleExitSign": True}),
    (SCHOOL, "5.3.6", "IfcSpace", {"Cloakroom": True}, {"HasSmokeExtraction": True}),
    (FIRE, "5.3.14", "IfcWall", {"SlidingEgressPartition": True}, {"NormallyOpen": True}),
    (
        FIRE,
        "5.3.15",
        "IfcWall",
        {"SlidingEgressPartition": True},
        {
            "HasManualClosingDrive": True,
            "HasFireSignalClosingDrive": True,
            "HasCentralPanelClosingDrive": True,
            "ReopensOnObstructionDuringRemoteOrAutomaticClosing": True,
            "HasSealedSelfClosingDoor": True,
        },
    ),
    (FIRE, "5.3.18", "IfcStair", {"Type3Stair": True}, {"NonCombustibleMaterials": True}),
    (FIRE, "5.3.26", "IfcCovering", {"EgressFloorFinish": True}, {"SlipResistant": True}),
    (FIRE, "5.3.38", "IfcSpace", {"N2OrN3Stairwell": True}, {"HasSmokeControl": True}),
    (FIRE, "5.3.40", "IfcWindow", {"ServesN2Stairwell": True}, {"Openable": False}),
    (FIRE, "5.3.45", "IfcDoor", {EXIT: True}, {"ManualInsideReleaseWithoutKeyOrElectricDevice": True}),
    (
        FIRE,
        "5.3.47",
        "IfcDoor",
        {EXIT: True, "ServesForcedSmokeProtectionRoom": True},
        {CLOSER: True, "HasSmokeSeals": True},
    ),
    (
        FIRE,
        "5.3.48",
        "IfcDoor",
        {"ServesForcedSmokeProtectionRoom": True, "NormallyOpen": True},
        {"AutomaticallyClosesOnFire": True},
    ),
    (FIRE, "5.3.50", "IfcDoor", {"OnEgressRoute": True, "LockedInUse": True}, {"HasPanicRelease": True}),
    (
        FIRE,
        "5.3.52",
        "IfcDoor",
        {"ServesForcedSmokeProtectionRoom": True},
        {"AutomaticallyClosesOnFire": True, "HasSmokeSeals": True},
    ),
    (
        FIRE,
        "5.3.53",
        "IfcDoor",
        {"ServesAirlockVestibule": True},
        {"NonCombustibleMaterials": True},
    ),
    (
        WATER,
        "4.1.7",
        "IfcPipeSegment",
        {"InCondensationProtectionLocation": True, "FireRiser": False},
        {"HasCondensationInsulation": True},
    ),
)


def _write_flags(element: entity_instance, flags: Flags) -> None:
    by_pset: dict[str, Flags] = {}
    for key, value in flags.items():
        pset, _, prop = key.rpartition(".")
        by_pset.setdefault(pset or "Axiom_KzNorm", {})[prop] = value
    for pset, values in by_pset.items():
        _pset(element, pset, **values)


@pytest.mark.parametrize(
    ("case", "status", "changed"),
    [
        pytest.param(case, status, key, id=f"{case[0]}-{case[1]}-{status}-{key or 'all'}")
        for case in CASES
        for status, keys in (
            ("pass", (None,)),
            ("fail", tuple(case[4])),
            ("insufficient_data", (*case[3], *case[4])),
            ("not_applicable", tuple(case[3])),
        )
        for key in keys
    ],
)
def test_declared_property_rule(case: Case, status: str, changed: str | None) -> None:
    doc, clause, ifc_class, scope, requirements = case
    rule_id = f"KZ-NORM-{doc}-{clause}"
    model, building = _fixture("school" if doc == SCHOOL else "residential")
    element = _part(building, ifc_class)
    flags = scope | requirements
    if changed is not None:
        if status == "insufficient_data":
            del flags[changed]
        else:
            flags[changed] = not flags[changed]
    _write_flags(element, flags)

    output = run_norms(model, 42)
    assert output.counts[rule_id] == {status: 1}
    findings = [finding for finding in output.findings if finding.rule_id == rule_id]
    if status in {"pass", "not_applicable"}:
        assert findings == []
        return
    (finding,) = findings
    assert finding.global_id == element.GlobalId
    assert finding.evidence["clause"] == clause
    assert finding.evidence["register_row_id"] == f"{'СП' if doc == WATER else 'СН'} РК {doc} {clause}"
    if status == "insufficient_data":
        assert changed is not None
        assert finding.evidence["missing_inputs"] == [
            changed if "." in changed else f"Axiom_KzNorm.{changed}"
        ]


def test_property_rule_requires_ifc_boolean() -> None:
    model, building = _fixture("school")
    door = _part(building, "IfcDoor")
    _pset(door, "Pset_DoorCommon", FireExit=True)
    _pset(door, "Axiom_KzNorm", HasVisibleExitSign="yes")

    output = run_norms(model, 42)
    assert output.counts[f"KZ-NORM-{SCHOOL}-5.3.4"] == {"insufficient_data": 1}


def test_norm_rule_ids_match_register() -> None:
    rows = {
        row["implemented"]: (doc, row)
        for doc in yaml.safe_load(REGISTER.read_text(encoding="utf-8"))["documents"]
        for row in doc["clauses"]
        if row.get("implemented", "").startswith("KZ-NORM-")
    }
    assert len(NORM_RULES) == len(rows)
    assert {rule.meta.id for rule in NORM_RULES} == rows.keys()
    for doc, clause, *_ in CASES:
        rule_id = f"KZ-NORM-{doc}-{clause}"
        document, row = rows[rule_id]
        norm = next(norm for norm in NORM_RULES if norm.meta.id == rule_id)
        source = norm.meta.source
        assert row["checkable"] == "ifc_property"
        assert row["id"] == f"{source.reference} {source.clause}"
        assert document["edition"] == source.edition
        assert set(norm.object_types) <= set(row["object_types"])


def test_run_norms_on_ifc2x3_without_ifc4_only_classes() -> None:
    import ifcopenshell  # noqa: PLC0415

    model = ifcopenshell.file(schema="IFC2X3")
    model.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="B")
    out = run_norms(model, 1)
    assert out.rules


@pytest.mark.parametrize(("sign", "status"), [(True, "pass"), (False, "fail")])
def test_door_rule_uses_exit_role_when_fire_exit_undeclared(sign: bool, status: str) -> None:
    """L3: an external-boundary door with no FireExit property still counts as an exit."""
    model, building = _fixture("school")
    room = _part(building, "IfcSpace", "Класс")
    door = _part(building, "IfcDoor")
    _boundary(room, door, external=True)
    _write_flags(door, {"HasVisibleExitSign": sign})
    assert run_norms(model, 42).counts[f"KZ-NORM-{SCHOOL}-5.3.4"] == {status: 1}


def test_door_rule_unknown_exit_role_stays_insufficient() -> None:
    model, building = _fixture("school")
    door = _part(building, "IfcDoor")
    _write_flags(door, {"HasVisibleExitSign": True})
    assert run_norms(model, 42).counts[f"KZ-NORM-{SCHOOL}-5.3.4"] == {"insufficient_data": 1}


def test_run_norms_python_memory_stays_bounded_on_many_elements() -> None:
    """Norm step adds ~43 MB RSS on sixty5/arc.ifc (343 MB); 3000 doors peak ~5 MB of Python heap."""
    import tracemalloc  # noqa: PLC0415

    model, building = _fixture("residential")
    for index in range(3000):
        _part(building, "IfcDoor", f"D{index}")
    tracemalloc.start()
    try:
        run_norms(model, 1)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 50 * 1024 * 1024, f"norm step peaked at {peak / 1e6:.0f} MB for 3000 doors"


def test_declared_basis_pass_carries_evidence_text() -> None:
    from axiom.rules.kz_norms.properties import RULES  # noqa: PLC0415

    model, building = _fixture("school")
    door = _part(building, "IfcDoor")
    _write_flags(door, {EXIT: True, "HasVisibleExitSign": True})
    rule = next(r for r in RULES if r.meta.id == f"KZ-NORM-{SCHOOL}-5.3.4")
    result = rule.check(door)
    assert result.status.value == "pass"
    assert result.evidence["basis"] == (
        "заявлено автором модели (флаг Axiom_KzNorm); независимо не проверено "
        "(declared by the model author (Axiom_KzNorm flag); not independently verified)"
    )
