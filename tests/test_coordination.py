"""Cross-model consistency inside a project and the project-level delivery decision (D-39, audit gap G5)."""

from pathlib import Path

import ifcopenshell
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from axiom.coordination import ModelFacts, check, worst_decision
from axiom.repo.tables import revisions
from tests.test_api import V1, _upload, client  # noqa: F401 - client is a fixture

ARCH = ModelFacts("ARCH", "METRE", {"crs": "EPSG:32642", "eastings": 1.0}, (("L0", 0.0), ("L1", 3.0)))


def _by_check(models):
    return {c["check"]: c for c in check(models)}


def test_one_model_without_grid_warns_while_cross_model_checks_are_not_evaluated():
    checks = _by_check([ARCH])
    assert checks.pop("base_grid")["status"] == "warning"
    assert {c["status"] for c in checks.values()} == {"not_evaluated"}


def test_identical_models_pass_every_check():
    twin = ModelFacts("STR", ARCH.length_unit, ARCH.georef, (("Level 0", 0.004), ("Level 1", 3.0)), True)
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


def test_model_sections_checks_project_tags_without_affecting_gate(client, ifc_path):  # noqa: F811
    pid = client.post(f"{V1}/projects", json={"name": "Sections"}).json()["id"]
    project = f"{V1}/projects/{pid}"
    arch = client.post(f"{project}/models", json={"name": "Architecture", "section": "АР"}).json()
    mech = client.post(f"{project}/models", json={"name": "Ventilation"}).json()
    policy = {"min_score": 50, "block_severity": "high", "require_ids": False}
    assert client.put(f"{project}/gate-policy", json=policy).status_code == 200
    gate_urls = []
    for model in (arch, mech):
        job = _upload(client, model["id"], ifc_path("clean"), stage="design")
        assert job["status"] == "done"
        gate_urls.append(f"{V1}/audits/{job['result']['audit_run_id']}/gate")
    original_gates = [client.get(url).json() for url in gate_urls]
    original_coordination = client.get(f"{project}/coordination").json()
    assert original_coordination["decision"] in {"accepted", "accepted_with_comments"}

    def section_check():
        response = client.get(f"{project}/coordination")
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["decision"] == original_coordination["decision"]
        assert result["models"] == original_coordination["models"]
        assert [client.get(url).json() for url in gate_urls] == original_gates
        return next(row for row in result["checks"] if row["check"] == "model_sections")

    assert section_check()["status"] == "not_evaluated"
    settings = f"{project}/required-sections"
    assert client.put(settings, json={"required_sections": ["АР", "ОВ"]}).status_code == 200
    warning = section_check()
    assert warning["status"] == "warning"
    assert warning["source"] == "СП РК 1.02-117-2018 п. 7.2.2"
    assert warning["actual"] == {"Architecture": "АР", "Ventilation": None}
    assert warning["missing_sections"] == ["ОВ"]
    assert warning["untagged_models"] == ["Ventilation"]

    assert client.put(settings, json={"required_sections": ["АР"]}).status_code == 200
    assert section_check()["status"] == "warning"  # the untagged model alone is evidence of a gap
    assert client.put(settings, json={"required_sections": ["АР", "ОВ"]}).status_code == 200
    assert client.put(f"{V1}/models/{mech['id']}/section", json={"section": "ОВ"}).status_code == 200
    complete = section_check()
    assert complete["status"] == "pass"
    assert complete["missing_sections"] == complete["untagged_models"] == []
    assert client.put(settings, json={"required_sections": []}).status_code == 200
    assert section_check()["status"] == "not_evaluated"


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
    checks = {row["check"]: row for row in d["checks"]}
    grid = checks.pop("base_grid")
    assert grid["status"] == "warning" and grid["actual"]["MEP"] is None
    assert {row["status"] for row in checks.values()} == {"not_evaluated"}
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


def _grid_delivery(path: Path, levels: tuple[tuple[str, float | None], ...], v_tag: str | None) -> Path:
    model = ifcopenshell.file(schema="IFC4")
    metre = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")
    units = model.create_entity("IfcUnitAssignment", Units=[metre])
    model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), UnitsInContext=units)
    for name, elevation in levels:
        model.create_entity(
            "IfcBuildingStorey", GlobalId=ifcopenshell.guid.new(), Name=name, Elevation=elevation
        )
    if v_tag is not None:
        origin = model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0))
        u_end = model.create_entity("IfcCartesianPoint", Coordinates=(1.0, 0.0))
        v_end = model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 1.0))
        u_curve = model.create_entity("IfcPolyline", Points=(origin, u_end))
        v_curve = model.create_entity("IfcPolyline", Points=(origin, v_end))
        u = model.create_entity("IfcGridAxis", AxisTag="A", AxisCurve=u_curve, SameSense=True)
        v = model.create_entity("IfcGridAxis", AxisTag=v_tag, AxisCurve=v_curve, SameSense=True)
        model.create_entity("IfcGrid", GlobalId=ifcopenshell.guid.new(), UAxes=(u,), VAxes=(v,))
    model.write(str(path))
    return path


@pytest.mark.parametrize(
    ("v_tag", "section_elevation", "has_grid", "reasons"),
    [
        ("1", 3.01, True, []),
        (None, 3.0, False, ["No model provides an IfcGrid with tagged U and V axes."]),
        (" ", 3.0, False, ["No model provides an IfcGrid with tagged U and V axes."]),
        ("1", 3.011, True, ["Storey elevations differ between models."]),
        ("1", None, True, ["Some storeys are missing elevations."]),
    ],
)
def test_base_grid_reports_ifc_evidence_without_changing_the_gate(
    client: TestClient,  # noqa: F811
    tmp_path: Path,
    *,
    v_tag: str | None,
    section_elevation: float | None,
    has_grid: bool,
    reasons: list[str],
) -> None:
    pid = client.post(f"{V1}/projects", json={"name": "Federation"}).json()["id"]
    for name, levels, tag in (
        ("Base", (("L0", 0.0), ("L1", 3.0)), v_tag),
        ("Section", (("Ground", 0.0), ("First", section_elevation)), None),
    ):
        model_id = client.post(f"{V1}/projects/{pid}/models", json={"name": name}).json()["id"]
        path = _grid_delivery(tmp_path / f"{name}.ifc", levels, tag)
        assert _upload(client, model_id, path)["status"] == "done"
    client.post(f"{V1}/projects/{pid}/models", json={"name": "Pending"})

    url = f"{V1}/projects/{pid}/coordination"
    response = client.get(url)
    assert response.status_code == 200, response.text
    result = response.json()
    checks = {c["check"]: c for c in result["checks"]}
    grid = checks["base_grid"]
    assert grid["status"] == ("warning" if reasons else "pass")
    assert grid["reasons"] == reasons
    assert grid["source"] == "СП РК 1.02-117-2018 п. 7.2.2"
    assert grid["actual"] == {
        "Base": {
            "has_grid_axes": has_grid,
            "storeys": [{"name": "L0", "elevation_m": 0.0}, {"name": "L1", "elevation_m": 3.0}],
        },
        "Section": {
            "has_grid_axes": False,
            "storeys": [
                {"name": "Ground", "elevation_m": 0.0},
                {"name": "First", "elevation_m": section_elevation},
            ],
        },
        "Pending": None,
    }
    assert result["decision"] == worst_decision([m["decision"] for m in result["models"]])


def test_base_grid_reads_the_stored_ifc_for_legacy_snapshots(client: TestClient, tmp_path: Path) -> None:  # noqa: F811
    pid = client.post(f"{V1}/projects", json={"name": "Legacy"}).json()["id"]
    model_id = client.post(f"{V1}/projects/{pid}/models", json={"name": "Base"}).json()["id"]
    path = _grid_delivery(tmp_path / "Base.ifc", (("L0", 0.0),), "1")
    assert _upload(client, model_id, path)["status"] == "done"

    with client.app.state.engine.begin() as conn:
        revision = conn.execute(select(revisions).where(revisions.c.model_id == model_id)).one()
        meta = {k: v for k, v in revision.metadata_json.items() if k != "has_grid_axes"}
        conn.execute(update(revisions).where(revisions.c.id == revision.id).values(metadata_json=meta))

    url = f"{V1}/projects/{pid}/coordination"
    result = client.get(url).json()
    grid = next(c for c in result["checks"] if c["check"] == "base_grid")
    assert grid["status"] == "pass"
    assert grid["actual"]["Base"]["has_grid_axes"] is True

    (client.app.state.settings.files_dir / f"{revision.file_sha256}.ifc").unlink()
    result = client.get(url).json()
    grid = next(c for c in result["checks"] if c["check"] == "base_grid")
    assert grid["status"] == "warning"
    assert grid["actual"]["Base"]["has_grid_axes"] is None


def test_117_map_undecidable_items_are_insufficient_data_with_decidable_after():
    """G-11: the six items the 117 text cannot decide stay undecided and name their missing input."""
    doc = (Path(__file__).parent.parent / "docs/standards/kz-sp-rk-1.02-117.md").read_text(encoding="utf-8")
    assert "`can check`" not in doc
    rows = [
        line
        for line in doc.splitlines()
        if line.startswith(("| 3.18 ", "| 8.1 (2)", "| 8.1 (4)", "| 11 |", "| 16 |", "| 17 |", "| 19 |"))
    ]
    assert len(rows) == 7  # 8.1 (2) carries two parts, counted as checks today
    assert all("Decidable after:" in row for row in rows)
    assert sum("`insufficient_data`" in row for row in rows) == 7
