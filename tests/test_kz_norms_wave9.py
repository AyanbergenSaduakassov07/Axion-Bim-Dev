"""Known-answer tests for wave 9: declared counts, classes and limits."""

import pytest
import yaml
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import NORM_RULES, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import REGISTER, _fixture, _part

SCHOOL = "СН РК 3.02-11-2011"
HEALTH = "СП РК 3.02-113-2014"
RESID = "СП РК 3.02-101-2012"
PUBLIC = "СП РК 3.02-107-2014"
ADMIN = "СП РК 3.02-108-2013"
PRESCH = "СП РК 3.02-110-2012"
ALARM = "СП РК 2.02-102-2022"
ACCESS = "СП РК 3.06-101-2012"

# doc, clause, use, class, scope flag, passing values, {failing key: failing value}
CASES = (
    (
        SCHOOL,
        "5.4.2.7",
        "school",
        "IfcSpace",
        "TeacherCloakroom",
        {"TeacherCloakroomPlaces": 20, "ClassCount": 10},
        {"TeacherCloakroomPlaces": 19},
    ),
    (
        HEALTH,
        "4.2.10",
        "healthcare",
        "IfcBuildingStorey",
        "StoreyInHealthcareBuilding",
        {
            "StoreyExitCount": 1,
            "BuildingHeightM": 15.0,
            "StoreyPartAreaM2": 300.0,
            "SimultaneousOccupants": 20,
            "StairDoorsType2": True,
            "SingleExitFunctionalClassAllowed": True,
        },
        {
            "StoreyExitCount": 0,
            "BuildingHeightM": 15.1,
            "StoreyPartAreaM2": 300.1,
            "SimultaneousOccupants": 21,
            "StairDoorsType2": False,
            "SingleExitFunctionalClassAllowed": False,
        },
    ),
    (
        HEALTH,
        "4.3.2.5",
        "healthcare",
        "IfcSpace",
        "TherapyPoolHall",
        {"SimultaneousPatientCount": 10, "HallHeightM": 4.2},
        {"HallHeightM": 4.3},
    ),
    (
        RESID,
        "4.2.14",
        "residential",
        "IfcSpace",
        "BasementOrPlinthCompartment",
        {
            "BasementWindowCount": 2,
            "SmallestWindowWidthM": 0.75,
            "SmallestWindowHeightM": 1.2,
            "WindowOpeningAreaM2": 2.0,
            "CompartmentFloorAreaM2": 1000.0,
            "WindowWellDistanceFromWallM": 0.7,
        },
        {
            "BasementWindowCount": 1,
            "SmallestWindowWidthM": 0.7,
            "SmallestWindowHeightM": 1.1,
            "WindowOpeningAreaM2": 1.9,
            "WindowWellDistanceFromWallM": 0.6,
        },
    ),
    (
        RESID,
        "4.2.27",
        "residential",
        "IfcSpace",
        "Stairwell",
        {
            "BuildingStoreyCount": 10,
            "StairwellTypeNumber": 2,
            "CorridorTypeApartmentBuilding": True,
            "StairwellHasAirPressurisation": True,
            "Type2Or3StairwellSharePercent": 50.0,
        },
        {
            "CorridorTypeApartmentBuilding": False,
            "StairwellHasAirPressurisation": False,
            "Type2Or3StairwellSharePercent": 51.0,
        },
    ),
    (
        RESID,
        "4.4.3.17",
        "residential",
        "IfcBuilding",
        "ResidentialBuilding",
        {"ResidentialBuildingClass": 3, "StoreyCount": 6, "TopFloorLevelAboveGradeM": 14.0, "LiftCount": 1},
        {"LiftCount": 0},
    ),
    (
        PUBLIC,
        "4.2.1.55",
        "public",
        "IfcSpace",
        "StageOrServiceArea",
        {"DispersedExitCount": 2},
        {"DispersedExitCount": 1},
    ),
    (
        PUBLIC,
        "4.2.2.1",
        "preschool",
        "IfcSpace",
        "GroupCellTerraceOrAccessibleRoof",
        {"DispersedExitCount": 2},
        {"DispersedExitCount": 1},
    ),
    (
        PUBLIC,
        "4.2.2.32",
        "school",
        "IfcSpace",
        "DeadEndCorridorOrHall",
        {"FireResistanceDegree": 3, "StoreyCount": 4, "ServedOccupants": 125, "RouteToFarStairM": 100.0},
        {"ServedOccupants": 126, "RouteToFarStairM": 100.5},
    ),
    (
        PUBLIC,
        "4.2.2.34",
        "public",
        "IfcDoor",
        "HallExitDoor",
        {"HallOccupants": 51, "ExitWidthM": 1.2},
        {"ExitWidthM": 1.1},
    ),
    (
        ADMIN,
        "4.2.7",
        "administrative",
        "IfcDoor",
        "EvacuationExitDoor",
        {"ExitWidthM": 0.8},
        {"ExitWidthM": 0.79},
    ),
    (
        PRESCH,
        "4.2.2",
        "preschool",
        "IfcSpace",
        "NurseryGroupPlayYard",
        {"YardAreaM2": 150.0, "PlaceCount": 20},
        {"YardAreaM2": 149.0},
    ),
    (
        PRESCH,
        "4.3.2",
        "preschool",
        "IfcBuilding",
        "PreschoolBuilding",
        {"FireResistanceDegree": 3, "InternalFireJetCount": 2, "InternalFireJetFlowLps": 2.5},
        {"InternalFireJetCount": 1, "InternalFireJetFlowLps": 2.4},
    ),
    (
        PRESCH,
        "4.3.9",
        "preschool",
        "IfcBuilding",
        "PreschoolBuilding",
        {"StoreyCount": 3, "FireResistanceDegree": 2, "StructuralFireHazardClassNumber": 1},
        {"FireResistanceDegree": 3, "StructuralFireHazardClassNumber": 2},
    ),
    (
        PRESCH,
        "4.4.2.9",
        "preschool",
        "IfcSpace",
        "UsesBunkOrFoldingBeds",
        {"AreaPerChildM2": 2.0, "HasBunkBeds": True, "BunkBedGuardHeightM": 0.3},
        {"AreaPerChildM2": 1.9, "BunkBedGuardHeightM": 0.2},
    ),
    (
        ALARM,
        "4.45",
        "residential",
        "IfcSpace",
        "ProtectedByFireAlarm",
        {"FireDetectorCount": 1, "SingleDetectorConditionsMet": True},
        {"FireDetectorCount": 0, "SingleDetectorConditionsMet": False},
    ),
    (
        ACCESS,
        "4.3.2.37",
        "school",
        "IfcRailing",
        "HandrailOrGuard",
        {"HorizontalDesignLoadKN": 1.3, "VerticalDesignLoadKN": 1.3},
        {"HorizontalDesignLoadKN": 1.2, "VerticalDesignLoadKN": 1.2},
    ),
)

# Outside the stated case: scope flag is true but a gating value excludes the clause.
OUT_OF_CASE = (
    (RESID, "4.2.27", {"BuildingStoreyCount": 9}),
    (RESID, "4.4.3.17", {"ResidentialBuildingClass": 2}),
    (RESID, "4.4.3.17", {"StoreyCount": 5}),
    (PUBLIC, "4.2.2.32", {"FireResistanceDegree": 4}),
    (PRESCH, "4.3.2", {"FireResistanceDegree": 2}),
    (PRESCH, "4.3.9", {"StoreyCount": 4}),
)


def _write(element: entity_instance, values: dict[str, bool | float]) -> None:
    _pset(element, "Axiom_KzNorm", **values)


def _element(case: tuple, extra: dict[str, bool | float]) -> tuple:
    _doc, _clause, use, ifc_class, scope, values, _fails = case
    model, building = _fixture(use)
    element = building if ifc_class == "IfcBuilding" else _part(building, ifc_class)
    _write(element, {scope: True} | values | extra)
    return model, element


def _id(case: tuple) -> str:
    return f"KZ-NORM-{case[0].split()[-1]}-{case[1]}"


def _ids(case: tuple, suffix: str) -> str:
    return f"{case[0].split()[-1]}-{case[1]}-{suffix}"


def test_pass() -> None:
    for case in CASES:
        model, _ = _element(case, {})
        assert run_norms(model, 1).counts[_id(case)] == {"pass": 1}, case[:2]


def test_fail_per_property() -> None:
    for case in CASES:
        for key, bad in case[6].items():
            model, element = _element(case, {key: bad})
            output = run_norms(model, 1)
            assert output.counts[_id(case)] == {"fail": 1}, (case[:2], key)
            (finding,) = [f for f in output.findings if f.rule_id == _id(case)]
            assert finding.global_id == element.GlobalId
            assert finding.evidence["register_row_id"] == f"{case[0]} {case[1]}"


def test_undeclared_is_insufficient_never_pass() -> None:
    for case in CASES:
        for key in (case[4], *case[5]):
            model, element = _element(case, {})
            props = next(
                r for r in element.IsDefinedBy if r.RelatingPropertyDefinition.Name == "Axiom_KzNorm"
            )
            pset = props.RelatingPropertyDefinition
            pset.HasProperties = tuple(p for p in pset.HasProperties if p.Name != key)
            output = run_norms(model, 1)
            assert output.counts[_id(case)] == {"insufficient_data": 1}, (case[:2], key)
            (finding,) = [f for f in output.findings if f.rule_id == _id(case)]
            assert finding.evidence["missing_inputs"] == [f"Axiom_KzNorm.{key}"]


def test_wrong_type_is_insufficient() -> None:
    case = CASES[0]
    model, _ = _element(case, {"ClassCount": True})  # a flag where a count belongs
    assert run_norms(model, 1).counts[_id(case)] == {"insufficient_data": 1}


@pytest.mark.parametrize("case", CASES, ids=lambda c: _ids(c, "scope"))
def test_scope_flag_false_is_not_applicable(case: tuple) -> None:
    model, _ = _element(case, {case[4]: False})
    assert run_norms(model, 1).counts[_id(case)] == {"not_applicable": 1}


@pytest.mark.parametrize(("doc", "clause", "extra"), OUT_OF_CASE, ids=lambda v: str(v)[:20])
def test_outside_stated_case_is_not_applicable(doc: str, clause: str, extra: dict) -> None:
    case = next(c for c in CASES if c[:2] == (doc, clause))
    model, _ = _element(case, extra)
    assert run_norms(model, 1).counts[_id(case)] == {"not_applicable": 1}


def test_two_detectors_pass_and_single_needs_conditions() -> None:
    case = next(c for c in CASES if c[1] == "4.45")
    model, _ = _element(case, {"FireDetectorCount": 2, "SingleDetectorConditionsMet": False})
    assert run_norms(model, 1).counts[_id(case)] == {"pass": 1}


def test_hospital_two_exits_need_no_exception_data() -> None:
    case = next(c for c in CASES if c[1] == "4.2.10")
    model, building = _fixture("healthcare")
    storey = _part(building, "IfcBuildingStorey")
    _write(storey, {"StoreyInHealthcareBuilding": True, "StoreyExitCount": 2})
    assert run_norms(model, 1).counts[_id(case)] == {"pass": 1}


def test_rule_ids_match_register() -> None:
    rows = {
        row["implemented"]: (doc, row)
        for doc in yaml.safe_load(REGISTER.read_text(encoding="utf-8"))["documents"]
        for row in doc["clauses"]
        if row.get("implemented", "").startswith("KZ-NORM-")
    }
    assert {rule.meta.id for rule in NORM_RULES} == rows.keys()
    for case in CASES:
        document, row = rows[_id(case)]
        norm = next(n for n in NORM_RULES if n.meta.id == _id(case))
        assert (
            row["id"] == f"{norm.meta.source.reference} {norm.meta.source.clause}" == f"{case[0]} {case[1]}"
        )
        assert row["checkable"] == "ifc_property"
        assert document["edition"] == norm.meta.source.edition
        assert set(norm.object_types) <= set(row["object_types"])
        assert norm.meta.applies_to == (case[3],)
        assert set(norm.meta.required_inputs) == {
            "IfcBuilding usage",
            *(f"Axiom_KzNorm.{key}" for key in (case[4], *case[5])),
        }


# Certain failures are reported before the exception inputs are read.
FAIL_FIRST = (
    (
        "4.2.10",
        {"StoreyExitCount": 0},
        ("BuildingHeightM", "StairDoorsType2", "SingleExitFunctionalClassAllowed"),
    ),
    ("4.45", {"FireDetectorCount": 0}, ("SingleDetectorConditionsMet",)),
    ("4.3.9", {"FireResistanceDegree": 3}, ("StructuralFireHazardClassNumber",)),
    (
        "4.2.27",
        {"CorridorTypeApartmentBuilding": False},
        ("StairwellHasAirPressurisation", "Type2Or3StairwellSharePercent"),
    ),
    ("4.4.2.9", {"AreaPerChildM2": 1.0}, ("BunkBedGuardHeightM",)),
)


def _drop(element: entity_instance, keys: tuple[str, ...]) -> None:
    pset = next(
        r.RelatingPropertyDefinition
        for r in element.IsDefinedBy
        if r.RelatingPropertyDefinition.Name == "Axiom_KzNorm"
    )
    pset.HasProperties = tuple(p for p in pset.HasProperties if p.Name not in keys)


@pytest.mark.parametrize(("clause", "bad", "drop"), FAIL_FIRST, ids=lambda v: str(v)[:24])
def test_certain_failure_reported_without_exception_inputs(clause: str, bad: dict, drop: tuple) -> None:
    case = next(c for c in CASES if c[1] == clause)
    model, element = _element(case, bad)
    _drop(element, drop)
    assert run_norms(model, 1).counts[_id(case)] == {"fail": 1}


@pytest.mark.parametrize(
    ("clause", "bad"),
    [
        ("4.3.9", {"FireResistanceDegree": 6}),
        ("4.3.9", {"FireResistanceDegree": 2.5}),
        ("4.3.9", {"StructuralFireHazardClassNumber": 4}),
        ("4.3.2", {"FireResistanceDegree": 0}),
        ("4.2.2.32", {"FireResistanceDegree": 9}),
        ("4.2.27", {"StairwellTypeNumber": 4}),
    ],
)
def test_coded_value_out_of_range_is_insufficient(clause: str, bad: dict) -> None:
    case = next(c for c in CASES if c[1] == clause)
    model, _ = _element(case, bad)
    assert run_norms(model, 1).counts[_id(case)] == {"insufficient_data": 1}


def test_structural_class_c0_passes_for_three_storeys() -> None:
    case = next(c for c in CASES if c[1] == "4.3.9")
    model, _ = _element(case, {"StructuralFireHazardClassNumber": 0})
    assert run_norms(model, 1).counts[_id(case)] == {"pass": 1}


def test_single_exit_class_flag_is_required_and_decisive() -> None:
    case = next(c for c in CASES if c[1] == "4.2.10")
    model, _ = _element(case, {"SingleExitFunctionalClassAllowed": False})
    assert run_norms(model, 1).counts[_id(case)] == {"fail": 1}


def test_no_bunk_beds_needs_no_guard() -> None:
    case = next(c for c in CASES if c[1] == "4.4.2.9")
    model, element = _element(case, {"HasBunkBeds": False})
    _drop(element, ("BunkBedGuardHeightM",))
    assert run_norms(model, 1).counts[_id(case)] == {"pass": 1}
