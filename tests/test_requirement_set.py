"""G-06: every score names its requirement set; scores from different sets are never subtracted."""

from axiom.score.requirement_set import requirement_set
from axiom.services.comparisons import _mhi_delta

REPRO = {
    "scoring_config": "2026.12-5",
    "ruleset_version": "r1",
    "ids_hash": "abc",
    "packs": [{"id": "kz-itz", "version": "0.2", "status": "draft", "sha256": "s1"}],
    "created_at": "2026-12-06T10:00:00+00:00",
}


def _summary(score: float, repro: dict) -> dict:
    dims = {"schema": {"contribution": score}}
    return {"mhi": {"score": score, "dimensions": dims}, "reproducibility": repro}


def test_id_is_stable_and_ignores_timestamps_and_pack_order():
    other = REPRO | {"created_at": "2027-01-01", "packs": list(reversed(REPRO["packs"]))}
    assert requirement_set(REPRO)["id"] == requirement_set(other)["id"]
    assert requirement_set(REPRO)["packs"] == ["kz-itz@0.2"]


def test_id_changes_with_config_ids_or_pack_version():
    base = requirement_set(REPRO)["id"]
    assert requirement_set(REPRO | {"scoring_config": "2026.12-4"})["id"] != base
    assert requirement_set(REPRO | {"ids_hash": "def"})["id"] != base
    bumped = [REPRO["packs"][0] | {"version": "0.3"}]
    assert requirement_set(REPRO | {"packs": bumped})["id"] != base


def test_missing_reproducibility_gives_none():
    assert requirement_set(None) is None and requirement_set({}) is None


def test_delta_within_one_set():
    d = _mhi_delta(_summary(80.0, REPRO), _summary(90.0, REPRO))
    assert d["comparable"] and d["delta"] == 10.0 and d["dimensions"] == {"schema": 10.0}


def test_no_delta_across_sets():
    d = _mhi_delta(_summary(80.0, REPRO), _summary(90.0, REPRO | {"scoring_config": "2026.12-4"}))
    assert d["comparable"] is False and d["delta"] is None and d["dimensions"] == {}
    assert d["base"] == 80.0 and d["head"] == 90.0 and d["requirement_sets"][0] != d["requirement_sets"][1]
