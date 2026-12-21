"""'multifunctional' building use resolves only from explicit model or project statements."""

import pytest

from axiom.rules.kz_norms import run_norms
from axiom.rules.kz_norms.common import resolve_building_use
from axiom.tep_kz import detect_rule_set
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _exit, _fixture

SCHOOL_EXIT = "KZ-NORM-3.02-107-2014-4.2.2.29"


def _use(occupancy=None, *, object_type=None, declared=None, project=None):
    _, building = _fixture(occupancy)
    building.ObjectType = object_type
    if declared is not None:
        _pset(building, "Axiom_KzNorm", BuildingUse=declared)
    return resolve_building_use(building, project)


@pytest.mark.parametrize(
    ("kwargs", "source"),
    [
        ({"occupancy": "Multifunctional"}, "из модели"),
        ({"occupancy": "многофункциональное здание"}, "из модели"),
        ({"declared": "multifunctional"}, "из модели"),
        ({"object_type": "mixed-use"}, "из модели"),
        ({"project": "multifunctional"}, "указано в проекте"),
        ({"occupancy": "school, residential"}, "из модели"),
        ({"declared": "hospital and office building"}, "из модели"),
    ],
)
def test_multifunctional_resolves_when_stated(kwargs, source):
    use = _use(**kwargs)
    assert (use["building_use"], use["building_use_source"]) == ("multifunctional", source)


UNKNOWN = [{}, {"occupancy": "warehouse"}, {"declared": "storage"}, {"project": "warehouse"}]


@pytest.mark.parametrize("kwargs", UNKNOWN)
def test_unknown_stays_unresolved(kwargs):
    assert _use(**kwargs)["building_use"] is None


def test_single_declared_use_is_not_multifunctional():
    assert _use(declared="school")["building_use"] == "school"
    assert _use(occupancy="public building")["building_use"] == "public"


def test_geometry_never_implies_multifunctional():
    model, building = _fixture(None)
    _exit(building, "Classroom", 16, 899)
    out = run_norms(model, 1)
    assert out.counts[SCHOOL_EXIT] == {"insufficient_data": 1}


def test_multifunctional_building_runs_its_norm_rules():
    model, building = _fixture("multifunctional")
    _exit(building, "Classroom", 16, 899)
    _exit(building, "Classroom", 16, 899)
    out = run_norms(model, 1)
    assert out.counts[SCHOOL_EXIT] == {"insufficient_data": 1}
    rows = [f for f in out.findings if f.rule_id == SCHOOL_EXIT]
    assert len(rows) == 1 and "zone use needed" in rows[0].message


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"object_type": "Public school"}, "school"),
        ({"object_type": "Общественное здание - школа"}, "school"),
        ({"object_type": "Public hospital"}, "healthcare"),
        ({"occupancy": "public school"}, "school"),
        ({"object_type": "former school, now office building"}, None),
        ({"occupancy": "public building, residential"}, "multifunctional"),
    ],
)
def test_public_is_parent_and_free_text_is_not_multi(kwargs, expected):
    assert _use(**kwargs)["building_use"] == expected


def test_free_text_fields_are_separate_candidates():
    _, building = _fixture(None)
    building.ObjectType, building.Description = "School", "Residential block B"
    assert resolve_building_use(building)["building_use"] is None


def test_declared_beats_occupancy_and_records_conflict():
    use = _use("school", declared="residential")
    assert use["building_use"] == "residential"
    assert use["building_use_occupancy"] == "school"
    assert "building_use_declared" not in use


def test_tep_maps_multifunctional_to_kz_public():
    _, building = _fixture("multifunctional")
    assert detect_rule_set(building)[0] == "kz_public"
