"""Known-answer tests for the fourth wave of declared IFC property checks."""

import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _fixture, _part

SCHOOL = "СН РК 3.02-11-2011"
HEALTHCARE = "СН РК 3.02-13-2014"
PRESCHOOL = "СП РК 3.02-110-2012"
FIRE = "СН РК 2.02-01-2023"
COMBUSTIBLE = "Pset_CoveringCommon.Combustible"
CLOSER = "Pset_DoorCommon.SelfClosing"
type Requirement = bool | tuple[float, float]
type Case = tuple[str, str, str, str, dict[str, bool], dict[str, Requirement]]

CASES: tuple[Case, ...] = (
    (SCHOOL, "5.4.3.5", "school", "IfcSpace", {"TeachingRoom": True}, {"AssignedToTeachingSection": True}),
    (
        SCHOOL,
        "5.4.3.14",
        "school",
        "IfcDoor",
        {"BuildingEntranceDoor": True},
        {"HasHeatedEntranceVestibule": True},
    ),
    (
        HEALTHCARE,
        "5.7.7",
        "healthcare",
        "IfcCovering",
        {"PedestrianPathSidewalkOrRampFinish": True},
        {
            "HardSurfaceMaterial": True,
            "EvenSurface": True,
            "RoughSurface": True,
            "HasSurfaceGaps": False,
            "CausesVibrationInUse": False,
            "SlipResistant": True,
        },
    ),
    (
        PRESCHOOL,
        "4.3.3",
        "preschool",
        "IfcSpace",
        {"ExcludedFromPreschoolFireAlarm": False},
        {"HasAutomaticFireAlarmCoverage": True},
    ),
    (
        PRESCHOOL,
        "4.3.8",
        "preschool",
        "IfcDoor",
        {"MandatoryEgressExitDoor": True},
        {"OpensInEgressDirection": True, "OpensWithoutKeyOrTools": True},
    ),
    (
        FIRE,
        "5.2.9",
        "residential",
        "IfcSpace",
        {"Corridor": True, "CorridorRequiresFireBarrierSections": True},
        {"SubdividedByFireBarriers": True},
    ),
    (
        FIRE,
        "5.3.4",
        "residential",
        "IfcCovering",
        {"RoofEgressPathCovering": True, "UnderlyingRoofCoveringCombustible": True},
        {
            COMBUSTIBLE: False,
            "RoofEgressPassageWidth": (1200, 1201),
            "NonCombustibleCoveringWidth": (1200, 1199),
        },
    ),
    (
        FIRE,
        "5.3.41",
        "residential",
        "IfcDistributionElement",
        {"DeviceInSmokeFreeStairwell": True},
        {"HeatingDevice": True},
    ),
    (
        FIRE,
        "5.3.49",
        "residential",
        "IfcDoor",
        {"BetweenFireCompartments": True},
        {
            "FireDoor": True,
            CLOSER: True,
            "HasLock": False,
            "HasRebateSeals": True,
            "OpensTowardNearestExit": True,
        },
    ),
    (
        FIRE,
        "5.3.51",
        "residential",
        "IfcDoor",
        {"CommonCorridorStairwellOrLiftLobbyDoor": True},
        {CLOSER: True, "HasRebateSeals": True},
    ),
)


def _write_properties(element: entity_instance, values: dict[str, bool | float]) -> None:
    by_pset: dict[str, dict[str, object]] = {}
    for key, value in values.items():
        pset, _, prop = key.rpartition(".")
        by_pset.setdefault(pset or "Axiom_KzNorm", {})[prop] = (
            value if isinstance(value, bool) else element.file.createIfcLengthMeasure(value)
        )
    for pset, properties in by_pset.items():
        _pset(element, pset, **properties)


@pytest.mark.parametrize(
    ("case", "status", "changed"),
    [
        pytest.param(case, status, key, id=f"{case[0].split()[-1]}-{case[1]}-{status}-{key or 'all'}")
        for case in CASES
        for status, keys in (
            ("pass", (None,)),
            ("fail", tuple(case[5])),
            ("insufficient_data", (*case[4], *case[5])),
            ("not_applicable", tuple(case[4])),
        )
        for key in keys
    ],
)
def test_declared_property_rule(case: Case, status: str, changed: str | None) -> None:
    doc, clause, use, ifc_class, scope, requirements = case
    rule_id = f"KZ-NORM-{doc.split()[-1]}-{clause}"
    model, building = _fixture(use)
    element = _part(building, ifc_class)
    values: dict[str, bool | float] = {}
    for key, value in (scope | requirements).items():
        if key == changed and status == "insufficient_data":
            continue
        differs = key == changed
        values[key] = value[differs] if isinstance(value, tuple) else value != differs
    _write_properties(element, values)

    output = run_norms(model, 42)
    assert output.counts[rule_id] == {status: 1}
    findings = [finding for finding in output.findings if finding.rule_id == rule_id]
    if status in {"pass", "not_applicable"}:
        assert findings == []
        return
    (finding,) = findings
    assert finding.global_id == element.GlobalId
    assert finding.status == status
    assert finding.evidence["register_row_id"] == f"{doc} {clause}"
    if status == "insufficient_data":
        assert changed is not None
        assert finding.evidence["missing_inputs"] == [
            changed if "." in changed else f"Axiom_KzNorm.{changed}"
        ]


def test_roof_width_uses_explicit_length_units() -> None:
    model, building = _fixture("residential")
    covering = _part(building, "IfcCovering")
    _pset(covering, "Pset_CoveringCommon", Combustible=False)
    _pset(
        covering,
        "Axiom_KzNorm",
        RoofEgressPathCovering=True,
        UnderlyingRoofCoveringCombustible=True,
        RoofEgressPassageWidth=model.createIfcLengthMeasure(1200),
        NonCombustibleCoveringWidth=model.createIfcLengthMeasure(1.2),
    )
    (width,) = (
        prop for prop in model.by_type("IfcPropertySingleValue") if prop.Name == "NonCombustibleCoveringWidth"
    )
    width.Unit = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")

    assert run_norms(model, 42).counts["KZ-NORM-2.02-01-2023-5.3.4"] == {"pass": 1}


def test_combustible_roof_covering_fails_even_without_widths() -> None:
    model, building = _fixture("residential")
    covering = _part(building, "IfcCovering")
    _pset(covering, "Pset_CoveringCommon", Combustible=True)
    _pset(covering, "Axiom_KzNorm", RoofEgressPathCovering=True, UnderlyingRoofCoveringCombustible=True)

    assert run_norms(model, 42).counts["KZ-NORM-2.02-01-2023-5.3.4"] == {"fail": 1}


def test_norm_rule_ids_match_register() -> None:
    rows = {
        row["implemented"]: (doc, row)
        for doc in yaml.safe_load(REGISTER.read_text(encoding="utf-8"))["documents"]
        for row in doc["clauses"]
        if row.get("implemented", "").startswith("KZ-NORM-")
    }
    assert len(NORM_RULES) == len(rows)
    assert {rule.meta.id for rule in NORM_RULES} == rows.keys()
    for doc, clause, _, ifc_class, scope, requirements in CASES:
        rule_id = f"KZ-NORM-{doc.split()[-1]}-{clause}"
        document, row = rows[rule_id]
        norm = next(norm for norm in NORM_RULES if norm.meta.id == rule_id)
        source = norm.meta.source
        assert row["checkable"] == "ifc_property"
        assert row["id"] == f"{source.reference} {source.clause}" == f"{doc} {clause}"
        assert document["edition"] == source.edition
        assert set(norm.object_types) <= set(row["object_types"])
        assert norm.meta.applies_to == (ifc_class,)
        assert set(norm.meta.required_inputs) == {
            "IfcBuilding usage",
            *(key if "." in key else f"Axiom_KzNorm.{key}" for key in (*scope, *requirements)),
        }
