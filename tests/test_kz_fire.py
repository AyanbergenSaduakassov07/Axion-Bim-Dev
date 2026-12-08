"""Known-answer IFCs for the advisory fire-safety checks (СП РК 2.02-101-2022)."""

from pathlib import Path

import ifcopenshell
import ifcopenshell.api

from axiom.rules.engine import AuditOutput
from axiom.rules.kz_fire import FIRE_RULE_IDS, run_fire
from tests.test_kz_mgn import _element, _model, _pset


def _run(tmp_path: Path, model: ifcopenshell.file) -> AuditOutput:
    path = tmp_path / "fire.ifc"
    model.write(str(path))
    return run_fire(path, 1)


def _exit(
    model: ifcopenshell.file, width: float, height: float, clear: float | None = None, *, fire_exit=True
):
    door = _element(model, "IfcDoor")
    door.OverallWidth, door.OverallHeight = width, height  # millimetres
    values: dict[str, object] = {"FireExit": fire_exit}
    if clear is not None:
        values["ClearWidth"] = model.createIfcPositiveLengthMeasure(clear)
    _pset(door, "Pset_DoorCommon", **values)
    return door


def _keys(out: AuditOutput, rule_id: str) -> dict[str | None, str]:
    return {f.global_id: f.issue_key for f in out.findings if f.rule_id == rule_id}


def test_exit_width_uses_clear_width_and_overall_as_upper_bound(tmp_path):
    model = _model()
    narrow = _exit(model, 1000, 2100, clear=850)
    ok = _exit(model, 1000, 2100, clear=900)  # exactly 0.9 m passes ("не менее")
    tight = _exit(model, 880, 2100)  # overall below 0.9 m: a definite failure
    unknown = _exit(model, 1000, 2100)  # overall fine, clear width unknown
    _exit(model, 700, 1800, fire_exit=False)  # not an evacuation exit
    out = _run(tmp_path, model)
    keys = _keys(out, "KZ-FIRE-001")
    assert keys == {
        narrow.GlobalId: "exit:width",
        tight.GlobalId: "exit:width",
        unknown.GlobalId: "exit:width_unknown",
    }
    assert ok.GlobalId not in keys
    assert out.counts["KZ-FIRE-001"] == {"fail": 2, "insufficient_data": 1, "pass": 1, "not_applicable": 1}
    (f,) = [f for f in out.findings if f.rule_id == "KZ-FIRE-001" and f.global_id == narrow.GlobalId]
    assert f.evidence["clause"] == "5.2.2" and "СП РК 2.02-101-2022" in f.message


def test_exit_height_distinguishes_clear_height_and_technical_floor_exception(tmp_path: Path) -> None:
    model = _model()
    low = _exit(model, 1000, 1790, clear=900)
    maybe_technical = _exit(model, 1000, 1950, clear=900)
    unknown_clear = _exit(model, 1000, 2100, clear=900)
    good = _exit(model, 1000, 2100)
    _pset(good, "Pset_DoorCommon", ClearHeight=model.createIfcPositiveLengthMeasure(2000))
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-002") == {
        low.GlobalId: "exit:height",
        maybe_technical.GlobalId: "exit:height_unknown",
        unknown_clear.GlobalId: "exit:height_unknown",
    }
    assert out.counts["KZ-FIRE-002"] == {"fail": 1, "insufficient_data": 2, "pass": 1}


def test_stair_tread_and_riser_limits(tmp_path):
    model = _model()
    steep = _element(model, "IfcStairFlight")
    steep.RiserHeight, steep.TreadLength = 230, 250  # tread must be MORE than 0.25 m
    fine = _element(model, "IfcStairFlight")
    fine.RiserHeight, fine.TreadLength = 220, 280  # riser exactly 0.22 m passes ("не более")
    from_pset = _element(model, "IfcStairFlight")
    from_pset.RiserHeight, from_pset.TreadLength = 210, 280
    _pset(
        from_pset,
        "Pset_StairFlightCommon",
        RiserHeight=model.createIfcPositiveLengthMeasure(240),
        TreadLength=model.createIfcPositiveLengthMeasure(240),
    )
    blank = _element(model, "IfcStairFlight")
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-003") == {
        steep.GlobalId: "stair:tread",
        from_pset.GlobalId: "stair:tread",
        blank.GlobalId: "stair:tread_unknown",
    }
    assert _keys(out, "KZ-FIRE-004") == {
        steep.GlobalId: "stair:riser",
        from_pset.GlobalId: "stair:riser",
        blank.GlobalId: "stair:riser_unknown",
    }
    assert fine.GlobalId not in _keys(out, "KZ-FIRE-003") | _keys(out, "KZ-FIRE-004")


def test_rule_ids_are_the_advisory_set():
    assert {"KZ-FIRE-001", "KZ-FIRE-002", "KZ-FIRE-003", "KZ-FIRE-004"} == FIRE_RULE_IDS


def test_overall_size_falls_back_to_door_base_quantities(tmp_path):
    # Qto_DoorBaseQuantities names the overall size Width/Height, not OverallWidth/OverallHeight.
    model = _model()
    door = _exit(model, 0, 0)
    door.OverallWidth = door.OverallHeight = None
    qto = ifcopenshell.api.run("pset.add_qto", model, product=door, name="Qto_DoorBaseQuantities")
    qto.Quantities = [
        model.createIfcQuantityLength("Width", None, None, 800),
        model.createIfcQuantityLength("Height", None, None, 1700),
    ]
    out = _run(tmp_path, model)
    assert _keys(out, "KZ-FIRE-001") == {door.GlobalId: "exit:width"}
    assert _keys(out, "KZ-FIRE-002") == {door.GlobalId: "exit:height"}
