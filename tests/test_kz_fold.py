"""Per-element insufficient_data rows fold into one finding per rule and issue."""

from axiom.rules.kz_norms import FOLD_LIMIT, run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part

RULE = "KZ-NORM-3.02-101-2012-4.6.6"
DOOR = "Pset_DoorCommon"


def _doors(count: int, *, failing: int = 0, passing: int = 0):
    model, building = _fixture("residential")
    doors = [_part(building, "IfcDoor") for _ in range(count + failing + passing)]
    for door in doors[count : count + failing]:
        _pset(door, DOOR, ThresholdHeight=model.createIfcLengthMeasure(100))
    for door in doors[count + failing :]:
        _pset(door, DOOR, ThresholdHeight=model.createIfcLengthMeasure(0))
    return doors, run_norms(model, 42)


def _rows(output):
    return [f for f in output.findings if f.rule_id == RULE]


def test_flood_folds_to_one_finding_with_count_and_first_ids() -> None:
    doors, output = _doors(FOLD_LIMIT + 5)

    (finding,) = _rows(output)
    assert finding.status == "insufficient_data"
    assert finding.global_id is None
    assert finding.evidence["count"] == FOLD_LIMIT + 5
    assert finding.evidence["element_ids"] == [d.GlobalId for d in doors]
    assert finding.evidence["element_ids_preview"] == [d.GlobalId for d in doors[:FOLD_LIMIT]]
    assert finding.evidence["building_use"] == "residential"
    assert output.counts[RULE] == {"insufficient_data": FOLD_LIMIT + 5}


def test_small_set_keeps_all_ids_untruncated() -> None:
    doors, output = _doors(3)

    (finding,) = _rows(output)
    assert finding.evidence["count"] == 3
    assert finding.evidence["element_ids"] == [d.GlobalId for d in doors]
    assert finding.evidence["element_ids_preview"] == finding.evidence["element_ids"]


def test_single_element_row_stays_per_element() -> None:
    doors, output = _doors(1)

    (finding,) = _rows(output)
    assert finding.global_id == doors[0].GlobalId


def test_fail_rows_stay_per_element_next_to_folded_row() -> None:
    doors, output = _doors(4, failing=2, passing=1)

    rows = _rows(output)
    fails = [f for f in rows if f.status == "fail"]
    folded = [f for f in rows if f.status == "insufficient_data"]
    assert sorted(f.global_id for f in fails) == sorted(d.GlobalId for d in doors[4:6])
    assert len(folded) == 1 and folded[0].evidence["count"] == 4
