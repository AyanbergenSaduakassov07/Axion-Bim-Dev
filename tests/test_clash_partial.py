"""Tests for partial clash results when a later pair times out."""

from unittest.mock import patch

import ifcopenshell

from axiom.services import clash


def _fake_job(a: int, b: int) -> clash.PairJob:
    return clash.PairJob(
        a_model=a,
        b_model=b,
        mode="hard",
        threshold_m=0.01,
        clearance=False,
        rules=(),
        classes=((), ()),
        zone_names=None,
    )


def test_shared_pairs_keeps_completed_results_on_timeout(tmp_path) -> None:
    dummy = ifcopenshell.file(schema="IFC4")
    paths = {1: tmp_path / "a.ifc", 2: tmp_path / "b.ifc", 3: tmp_path / "c.ifc"}
    jobs = [_fake_job(1, 2), _fake_job(1, 3)]
    rev_ids = {1: 10, 2: 20, 3: 30}
    row = {"clash_key": "1:A|2:B", "a_model_id": 1, "b_model_id": 2}
    calls = 0

    def fake_pair_rows(_a, _b, _job, _revs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise TimeoutError("pair timed out")
        return [row], 1, []

    with (
        patch("axiom.services.clash.ifcopenshell.open", return_value=dummy),
        patch("axiom.services.clash._require_clashable"),
        patch("axiom.services.clash.pair_rows", side_effect=fake_pair_rows),
    ):
        outcomes = clash._shared_pairs(jobs, paths, rev_ids, None)

    (rows, ignored, _skipped), evaluated, reason = clash._combine_pair_outcomes([(1, 2), (1, 3)], outcomes)
    assert evaluated == [(1, 2)]
    assert rows == [row]
    assert ignored == 1
    assert "partial: timed out after 1 of 2 pairs" in reason
