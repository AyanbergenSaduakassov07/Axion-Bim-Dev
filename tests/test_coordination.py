"""Cross-model consistency inside a project and the project-level delivery decision (D-39, audit gap G5)."""

import pytest

from axiom.coordination import ModelFacts, check, worst_decision
from tests.test_api import V1, _upload, client  # noqa: F401 - client is a fixture

ARCH = ModelFacts("ARCH", "METRE", {"crs": "EPSG:32642", "eastings": 1.0}, (("L0", 0.0), ("L1", 3.0)))


def _by_check(models):
    return {c["check"]: c for c in check(models)}


def test_one_model_cannot_be_compared_so_nothing_passes():
    assert {c["status"] for c in check([ARCH])} == {"not_evaluated"}


def test_identical_models_pass_every_check():
    twin = ModelFacts("STR", ARCH.length_unit, ARCH.georef, (("Level 0", 0.004), ("Level 1", 3.0)))
    assert {c["status"] for c in check([ARCH, twin]) if c["check"] != "site_coordinates"} == {
        "pass"
    }  # 4 mm apart is the same storey


def test_differences_are_named_per_model_and_missing_georef_is_not_a_pass():
    mm = ModelFacts("MEP", "MILLIMETRE", None, (("L0", 0.0), ("L1", 3.2)))
    got = _by_check([ARCH, mm])
    assert got["length_unit"]["status"] == "fail"
    assert got["length_unit"]["actual"] == {"ARCH": "METRE", "MEP": "MILLIMETRE"}
    assert got["georeferencing"]["status"] == "warning" and got["georeferencing"]["actual"]["MEP"] is None
    assert got["storey_elevations"]["status"] == "warning"
    assert got["storey_elevations"]["actual"] == {"ARCH": [3.0], "MEP": [3.2]}  # only the unmatched levels
    none = ModelFacts("STR", "METRE", None, ())
    got = _by_check([none, ModelFacts("MEP", "METRE", None, ())])
    assert got["georeferencing"]["status"] == got["storey_elevations"]["status"] == "not_evaluated"


def test_only_differing_map_conversions_fail():
    def conv(e: float) -> dict:
        return {"crs": "EPSG:28992", "eastings": e, "northings": 0.0, "orthogonal_height": 0.0, "scale": None}

    def site(lat: float) -> ModelFacts:
        return ModelFacts("STR", "METRE", {"ref_latitude": lat, "ref_longitude": 54.4}, ())

    a, b = ModelFacts("A", "METRE", conv(1.0), ()), ModelFacts("B", "METRE", conv(2.0), ())
    assert _by_check([a, b])["georeferencing"]["status"] == "fail"
    assert _by_check([site(24.5), site(43.9)])["georeferencing"]["status"] == "warning"  # Revit default sites
    assert _by_check([a, site(24.5)])["georeferencing"]["status"] == "warning"


def test_project_decision_is_the_worst_model_decision_and_unaudited_models_leave_it_undecided():
    assert worst_decision(["accepted", "accepted_with_comments"]) == "accepted_with_comments"
    assert worst_decision(["accepted", "rejected", "undecided"]) == "rejected"
    assert worst_decision(["accepted", None]) == "undecided"
    assert worst_decision([]) == "undecided"


def test_coordination_endpoint_compares_the_latest_revision_of_each_model(client, ifc_path):  # noqa: F811
    c = client
    pid = c.post(f"{V1}/projects", json={"name": "Demo"}).json()["id"]
    arch = c.post(f"{V1}/projects/{pid}/models", json={"name": "ARCH"}).json()["id"]
    mep = c.post(f"{V1}/projects/{pid}/models", json={"name": "MEP"}).json()["id"]
    c.post(f"{V1}/projects/{pid}/models", json={"name": "Empty"})
    _upload(c, arch, ifc_path("clean"))
    _upload(c, mep, ifc_path("weird_units"))

    d = c.get(f"{V1}/projects/{pid}/coordination").json()
    assert [(m["name"], m["seq"]) for m in d["models"]] == [("ARCH", 1), ("MEP", 1), ("Empty", None)]
    assert d["decision"] == "undecided"  # no IDS checked, and one model has no delivery at all
    checks = {k["check"]: k for k in d["checks"]}
    assert checks["length_unit"]["status"] == "fail"
    assert checks["length_unit"]["actual"] == {"ARCH": "METRE", "MEP": "MILLIMETRE"}
    assert checks["storey_elevations"]["status"] == "pass"
    assert c.get(f"{V1}/projects/999/coordination").status_code == 404


def test_coordination_for_a_stage_takes_each_models_latest_delivery_at_that_stage(client, ifc_path):  # noqa: F811
    c = client
    pid = c.post(f"{V1}/projects", json={"name": "Staged"}).json()["id"]
    arch = c.post(f"{V1}/projects/{pid}/models", json={"name": "ARCH"}).json()["id"]
    mep = c.post(f"{V1}/projects/{pid}/models", json={"name": "MEP"}).json()["id"]
    _upload(c, arch, ifc_path("clean"))
    _upload(c, arch, ifc_path("rev1"))  # later, but not marked as a design delivery
    _upload(c, mep, ifc_path("weird_units"))
    first = c.get(f"{V1}/models/{arch}/revisions").json()[0]["id"]
    c.put(f"{V1}/revisions/{first}/stage", json={"stage": "design"})

    d = c.get(f"{V1}/projects/{pid}/coordination", params={"stage": "design"}).json()
    assert d["stage"] == "design"
    assert [(m["name"], m["seq"]) for m in d["models"]] == [("ARCH", 1), ("MEP", None)]
    assert {k["status"] for k in d["checks"]} == {"not_evaluated"}  # only one model has a design delivery
    assert c.get(f"{V1}/projects/{pid}/coordination").json()["models"][0]["seq"] == 2  # no stage: latest
    assert c.get(f"{V1}/projects/{pid}/coordination", params={"stage": "x"}).status_code == 422


@pytest.mark.parametrize(
    ("lat", "lon", "flagged"),
    [
        (42.41, -71.26, True),  # the pilot hospital
        (42.3584, -71.0598, True),  # Revit's Boston default
        (42.40, -71.30, True),  # inside 0.05 deg
        (24.47, 54.42, True),  # Abu Dhabi default (Schependomlaan)
        (0.0, 0.0, True),
        (42.50, -71.26, False),
        (59.91, 10.75, False),  # Oslo
    ],
)
def test_site_coordinates_that_look_like_an_exporter_default_warn(lat, lon, flagged):
    got = _by_check([ModelFacts("HOSP", "METRE", {"ref_latitude": lat, "ref_longitude": lon}, ())])
    check_ = got["site_coordinates"]
    assert check_["status"] == ("warning" if flagged else "pass")
    assert bool(check_["actual"]) is flagged


def test_site_coordinates_not_evaluated_without_a_site():
    assert _by_check([ModelFacts("A", "METRE", None, ())])["site_coordinates"]["status"] == "not_evaluated"
