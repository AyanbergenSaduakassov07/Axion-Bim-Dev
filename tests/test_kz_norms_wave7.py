"""Known-answer IFC route fixtures for the seventh wave."""

import pytest
from ifcopenshell import entity_instance

from axiom.rules.kz_norms import run_norms
from axiom.topology.egress import OUTSIDE
from tests.test_kz_mgn import _pset
from tests.test_topology_egress import Builder

FIRE = "2.02-01-2023"
INPUTS = "Axiom_KzNorm"
CASES = (
    ("3.02-11-2011", "5.4.3.6", "school", "SchoolCentre"),
    ("3.02-113-2014", "4.2.12", "healthcare", "StairwellDischarge"),
    ("3.02-107-2014", "4.2.1.55", "public", "StageServiceEgress"),
    (FIRE, "5.2.6", "public", "CrawlSpace"),
    (FIRE, "5.2.7", "public", "CrawlSpace"),
    (FIRE, "5.3.31", "public", "StairwellDischarge"),
    (FIRE, "5.3.37", "public", "SmokeFreeStairwellDischarge"),
    (FIRE, "5.3.42", "public", "SharedDischargeLobby"),
    (FIRE, "5.3.43", "public", "SharedDischargeLobby"),
    (FIRE, "5.3.55", "public", "CheckAtriumEgress"),
)


def _lobby(builder: Builder, start: entity_instance, clause: str, verdict: str) -> str:
    pair = clause == "5.3.42"
    stairs = [builder.space(f"Stair {index}") for index in range(2 if pair else 3)]
    builder.door(start, external=True)
    for stair in stairs:
        builder.door(start, stair)
    if verdict != "fail" or not pair:
        builder.door(stairs[0], external=not (verdict == "insufficient_data" and pair))
    if not pair and verdict != "fail":
        builder.door(stairs[1], external=verdict == "pass")
    return " ".join(stair.GlobalId for stair in stairs)


def _model(clause: str, scope: str, verdict: str) -> tuple[Builder, str]:
    builder = Builder()
    start = builder.space("Subject")
    middle = builder.space("Intermediate")
    good = verdict == "pass"
    unknown = verdict == "insufficient_data"
    props = {scope: True}
    if clause in ("5.3.42", "5.3.43"):
        props["StairwellDischargeIds"] = _lobby(builder, start, clause, verdict)
    elif clause == "4.2.1.55":
        builder.door(start, external=True, FireExit=True)
        if good or unknown:
            builder.door(start, external=good, FireExit=True)
    elif clause in ("4.2.12", "5.3.31"):
        builder.door(start, middle)
        builder.door(middle, external=not unknown)
        _pset(
            middle,
            INPUTS,
            DischargeLobby=clause == "5.3.31" or good or unknown,
            LobbySeparatedFromCorridors=good or unknown,
        )
    elif clause in ("5.2.7", "5.3.37"):
        if good or unknown:
            builder.door(start, external=good)
            props["EgressRoutes"] = OUTSIDE
        else:
            builder.door(start, middle)
            builder.door(middle, external=clause == "5.2.7")
            # 5.3.37 fail: the declared route ends in a space, not outside
            props["EgressRoutes"] = f"{middle.GlobalId} {OUTSIDE}" if clause == "5.2.7" else middle.GlobalId
    else:
        end = builder.space("End")
        builder.door(start, middle)
        if not unknown:
            builder.door(middle, end)
        else:
            builder.door(middle)
        if clause == "5.4.3.6":
            props["TeachingSection"] = False
            props["SchoolCentreRoutes"] = f"{middle.GlobalId} {end.GlobalId}"
            _pset(middle, INPUTS, TeachingSection=not good and not unknown)
            _pset(end, INPUTS, TeachingSection=False)
        else:
            builder.door(end, external=True)
            props["EgressRoutes"] = f"{middle.GlobalId} {end.GlobalId} {OUTSIDE}"
            flag = "CommonStairwell" if clause == "5.2.6" else "Atrium"
            _pset(middle, INPUTS, **{flag: clause == "5.2.6" and not good and not unknown})
            _pset(end, INPUTS, **{flag: clause == "5.3.55" and not good})
    _pset(start, INPUTS, **props)
    return builder, start.GlobalId


@pytest.mark.parametrize(("standard", "clause", "use", "scope"), CASES)
@pytest.mark.parametrize("status", ("pass", "fail", "insufficient_data"))
def test_wave7_routes(standard: str, clause: str, use: str, scope: str, status: str) -> None:
    builder, _ = _model(clause, scope, status)
    result = run_norms(builder.m, 1, building_use=use)
    rule_id = f"KZ-NORM-{standard}-{clause}"
    assert result.counts[rule_id].get(status) == 1, result.counts[rule_id]


def test_confirmed_indirect_crawl_exit_beats_unresolved_second_route() -> None:
    builder, sid = _model("5.2.7", "CrawlSpace", "fail")
    crawl = builder.m.by_guid(sid)
    other = builder.space("Unmapped exit")
    builder.door(crawl)
    properties = next(
        rel.RelatingPropertyDefinition
        for rel in crawl.IsDefinedBy
        if rel.RelatingPropertyDefinition.Name == INPUTS
    )
    route = next(prop for prop in properties.HasProperties if prop.Name == "EgressRoutes")
    route.NominalValue.wrappedValue += f"\n{other.GlobalId} {OUTSIDE}"
    output = run_norms(builder.m, 1, building_use="public")
    assert output.counts[f"KZ-NORM-{FIRE}-5.2.7"].get("fail") == 1


def test_two_confirmed_stage_exits_survive_incomplete_graph() -> None:
    builder, _ = _model("4.2.1.55", "StageServiceEgress", "pass")
    builder.door()
    output = run_norms(builder.m, 1, building_use="public")
    assert output.counts["KZ-NORM-3.02-107-2014-4.2.1.55"].get("pass") == 1


def test_stairwell_discharge_via_vestibule_to_outside_is_not_failed() -> None:
    builder = Builder()
    start, vestibule = builder.space("Stairwell"), builder.space("Vestibule")
    builder.door(start, vestibule)
    builder.door(vestibule, external=True)
    _pset(start, INPUTS, SmokeFreeStairwellDischarge=True, EgressRoutes=f"{vestibule.GlobalId} {OUTSIDE}")
    output = run_norms(builder.m, 1, building_use="public")
    counts = output.counts[f"KZ-NORM-{FIRE}-5.3.37"]
    assert not counts.get("fail")
    assert counts.get("insufficient_data") == 1


def test_prohibited_verified_prefix_fails_despite_broken_later_link() -> None:
    builder = Builder()
    start, middle, end = (builder.space(name) for name in ("Subject", "Intermediate", "End"))
    builder.door(start, middle)
    builder.door(middle)  # middle -> end is not verified
    builder.door(end, external=True)
    route = f"{middle.GlobalId} {end.GlobalId} {OUTSIDE}"
    _pset(start, INPUTS, CrawlSpace=True, EgressRoutes=route)
    _pset(middle, INPUTS, CommonStairwell=True)
    output = run_norms(builder.m, 1, building_use="public")
    assert output.counts[f"KZ-NORM-{FIRE}-5.2.6"].get("fail") == 1


def test_teaching_centre_and_origin_are_not_passages() -> None:
    builder = Builder()
    start, middle, end = (builder.space(name) for name in ("Centre", "Corridor", "Origin"))
    builder.door(start, middle)
    builder.door(middle, end)
    _pset(
        start,
        INPUTS,
        SchoolCentre=True,
        SchoolCentreRoutes=f"{middle.GlobalId} {end.GlobalId}",
        TeachingSection=True,
    )
    _pset(middle, INPUTS, TeachingSection=False)
    _pset(end, INPUTS, TeachingSection=True)
    output = run_norms(builder.m, 1, building_use="school")
    assert output.counts["KZ-NORM-3.02-11-2011-5.4.3.6"].get("pass") == 1
