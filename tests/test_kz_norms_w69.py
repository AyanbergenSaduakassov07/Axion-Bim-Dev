"""W69: the declared label on PASS and FAIL, and every KZ rule source exists in the register."""

import ast
from pathlib import Path

import pytest
import yaml

from axiom.findings import CheckStatus, basis_of
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire import FIRE_RULES
from axiom.rules.kz_fire.common import PASS
from axiom.rules.kz_mgn import MGN_RULES
from axiom.rules.kz_norms import NORM_RULES, common, geometry17
from axiom.rules.kz_norms.measure import checks
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity
from tests.test_kz_norms_audit1222 import mixed

ROOT = Path(__file__).resolve().parents[1]
KZ_NORMS = ROOT / "src/axiom/rules/kz_norms"
DOCUMENTS = yaml.safe_load((ROOT / "standards/kz/norm-register.yaml").read_text(encoding="utf-8"))[
    "documents"
]
DECLARED = [r for r in NORM_RULES if common.register_basis(r.meta.id) == "declared"]
# these read the raw value and leave noting to their callers, or read only for scope
RAW_READERS = {"declared_value", "declared_bool", "_candidates", "_read_number", "_step_bounds"}


def _reads_declared(call: ast.Call) -> bool:
    name = getattr(call.func, "id", "")
    if name not in {"get_pset", "_width", "_measure"}:
        return False
    return any(
        (isinstance(a, ast.Name) and a.id == "INPUTS") or getattr(a, "value", None) == "Axiom_KzNorm"
        for a in call.args
    )


def test_every_axiom_input_read_is_noted_for_the_label() -> None:
    """A raw read that never calls note_input would leave a declared PASS/FAIL unlabelled."""
    silent = []
    for path in KZ_NORMS.glob("*.py"):
        for func in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(func, ast.FunctionDef) or func.name in RAW_READERS:
                continue
            calls = [n for n in ast.walk(func) if isinstance(n, ast.Call)]
            noted = any(getattr(c.func, "id", "") == "note_input" for c in calls)
            if not noted and any(map(_reads_declared, calls)):
                silent.append(f"{path.name}:{func.name}")
    assert silent == []


@pytest.mark.parametrize("norm", DECLARED, ids=lambda r: r.meta.id)
def test_every_declared_rule_is_wrapped_by_the_labeller(norm: common.NormRule) -> None:
    assert norm.check.__code__ is DECLARED[0].check.__code__


@pytest.mark.parametrize(("flag", "status"), [(True, CheckStatus.PASS), (False, CheckStatus.FAIL)])
def test_declared_pass_and_fail_carry_the_label(flag: bool, status: CheckStatus) -> None:
    model, building = _fixture("school")
    mixed(building, HasTwoOrMoreEvacuationExits=True, EvacuationExitsDispersed=flag)
    check = next(r for r in NORM_RULES if r.meta.id == "KZ-NORM-2.02-01-2023-5.2.4").check
    result = check(building)
    assert result.status == status
    assert basis_of(result.evidence) == "declared"


def test_every_kz_rule_source_is_in_the_register() -> None:
    register = {d["designation"]: d for d in DOCUMENTS}
    clauses = {
        (d["designation"], c["id"].removeprefix(d["designation"] + " "))
        for d in DOCUMENTS
        for c in d["clauses"]
    }
    rules = [r.meta for r in NORM_RULES] + [meta for meta, _ in (*FIRE_RULES, *MGN_RULES)]
    assert not sorted({m.source.reference for m in rules} - set(register))
    missing = [
        m.id for m in (r.meta for r in NORM_RULES) if (m.source.reference, m.source.clause) not in clauses
    ]
    assert missing == []


@pytest.mark.parametrize(
    ("persons", "degree", "status"),
    [
        (150, "III", CheckStatus.FAIL),
        (100, "III", CheckStatus.INSUFFICIENT_DATA),  # flight widths are not checked
        (100, "II", CheckStatus.INSUFFICIENT_DATA),
    ],
)
def test_exit_flow_uses_only_the_quoted_degrees(persons: int, degree: str, status: CheckStatus) -> None:
    model, building = _fixture("public")
    door = _part(building, "IfcDoor")
    mixed(
        door,
        CorridorToStairExit=True,
        CinemaClubTheatreOrSportsBuilding=False,
        EvacueeCount=persons,
        FireResistanceDegree=degree,
    )
    _pset(door, "Pset_DoorCommon", ClearWidth=model.createIfcLengthMeasure(1000.0))
    check = next(r for r in geometry17.RULES if r.meta.id.endswith("-4.2.2.28")).check
    assert check(door).status == status


@pytest.mark.parametrize(
    ("area", "boarding", "status"),
    [
        (69000000, False, CheckStatus.FAIL),
        (70000000, False, CheckStatus.PASS),
        (32000000, True, CheckStatus.PASS),
    ],
)
def test_assembly_hall_area_per_pupil(area: int, boarding: bool, status: CheckStatus) -> None:
    model, building = _fixture("school")
    space = _part(building, "IfcSpace")
    _quantity(space, "Qto_SpaceBaseQuantities", "NetFloorArea", area / 1000000)
    mixed(space, AssemblyHall=True, PupilCount=100, BoardingSchool=boarding)
    check = next(r for r in geometry17.RULES if r.meta.id.endswith("-table-15")).check
    assert check(space).status == status


@pytest.mark.parametrize("norm", geometry17.RULES, ids=lambda r: r.meta.id)
def test_wave17_without_inputs_never_passes_or_fails(norm: common.NormRule) -> None:
    model, building = _fixture("school")
    ifc_class = norm.meta.applies_to[0]
    element = building if ifc_class == "IfcBuilding" else _part(building, ifc_class)
    assert norm.check(element).status not in (CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.WARNING)


def test_checks_never_turns_nothing_into_pass() -> None:
    not_applicable = CheckResult(CheckStatus.NOT_APPLICABLE, "n/a")
    assert checks().status == CheckStatus.NOT_APPLICABLE
    assert checks(not_applicable, not_applicable).status == CheckStatus.NOT_APPLICABLE
    for status in (CheckStatus.ERROR, CheckStatus.WARNING, CheckStatus.NOT_EVALUATED):
        assert checks(PASS, CheckResult(status, "x")).status == status
    assert checks(PASS, not_applicable) is PASS
    both = checks(CheckResult(CheckStatus.ERROR, "e"), CheckResult(CheckStatus.FAIL, "f"))
    assert both.status == CheckStatus.FAIL
