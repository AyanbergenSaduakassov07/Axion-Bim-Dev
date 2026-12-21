"""'multifunctional' building use resolves only from explicit model or project statements."""

import pytest

from axiom.rules.kz_norms import run_norms
from axiom.rules.kz_norms.common import resolve_building_use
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
    model, _ = _fixture("multifunctional")
    out = run_norms(model, 1)
    assert out.counts[SCHOOL_EXIT] == {"not_applicable": 1}
