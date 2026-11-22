from pathlib import Path

import ifcopenshell
import pytest
from fastapi.testclient import TestClient

from axiom.coordination import ModelFacts, check
from tests.test_api import V1, _upload, client  # noqa: F401 - client is a fixture


def _map(
    name: str, e: float, n: float, h: float, rotation: float | None, *, unit_scale: float = 1.0
) -> ModelFacts:
    return ModelFacts(
        name,
        "METRE",
        {
            "crs": "EPSG:32642",
            "eastings": e,
            "northings": n,
            "orthogonal_height": h,
            "scale": 1.0,
            "rotation_deg": rotation,
            "map_unit_scale": unit_scale,
        },
        (),
    )


def _site(name: str, latitude: float, longitude: float) -> ModelFacts:
    return ModelFacts(name, "METRE", {"ref_latitude": latitude, "ref_longitude": longitude}, ())


def _georef(*models: ModelFacts) -> dict:
    return next(c for c in check(list(models)) if c["check"] == "georeferencing")


def test_map_offsets_use_name_order_metres_and_shortest_signed_rotation() -> None:
    base = _map("ARCH", 100.0, 200.0, 10.0, 179.0)
    far = _map("STR", 290100.0, 200.0, 10.0, None)
    near = _map("MEP", 100012.0, 199984.0, 9750.0, -179.0, unit_scale=0.001)

    result = _georef(far, near, base)

    assert result["status"] == "fail"
    assert result["actual"]["ARCH"] == base.georef
    offsets = result["offsets"]
    assert offsets["ARCH"] == {
        "dE_m": 0.0,
        "dN_m": 0.0,
        "dH_m": 0.0,
        "horizontal_m": 0.0,
        "rotation_deg": 0.0,
    }
    assert offsets["MEP"] == pytest.approx(
        {"dE_m": 0.012, "dN_m": -0.016, "dH_m": -0.25, "horizontal_m": 0.02, "rotation_deg": 2.0}
    )
    assert offsets["STR"] == {
        "dE_m": 290000.0,
        "dN_m": 0.0,
        "dH_m": 0.0,
        "horizontal_m": 290000.0,
        "rotation_deg": None,
    }


def test_site_offsets_follow_great_circle_across_the_antimeridian() -> None:
    # A 1° arc along the equator spans pi * 6,371,008.8 / 180 = 111,195.080 m.
    result = _georef(
        _site("STR", 0.0, -179.5),
        _map("A", 1.0, 2.0, 3.0, 0.0),
        _site("ARCH", 0.0, 179.5),
        ModelFacts("Unreferenced", "METRE", None, ()),
    )

    assert result["status"] == "warning"
    assert result["offsets"] == {
        "ARCH": {"horizontal_m": 0.0},
        "STR": {"horizontal_m": pytest.approx(111195.080, abs=0.001)},
        "A": None,
        "Unreferenced": None,
    }


def test_offsets_are_null_without_comparable_coordinates() -> None:
    incomplete = ModelFacts("Incomplete", "METRE", {"eastings": 1.0}, ())
    result = _georef(_map("Map", 1.0, 2.0, 3.0, None), _site("Site", 1.0, 2.0), incomplete)

    assert result["offsets"] == {"Incomplete": None, "Map": None, "Site": None}


def test_map_offsets_are_null_across_different_coordinate_systems() -> None:
    first = _map("A", 1.0, 2.0, 3.0, None)
    second = ModelFacts("B", "METRE", {**first.georef, "crs": "EPSG:28992"}, ())

    result = _georef(first, second)

    assert result["status"] == "fail"
    assert result["offsets"] == {"A": None, "B": None}


def test_added_metadata_preserves_georeference_verdict_for_legacy_snapshots() -> None:
    new = _map("B", 1.0, 2.0, 3.0, 30.0)
    old = ModelFacts(
        "A",
        "METRE",
        {"crs": "EPSG:32642", "eastings": 1.0, "northings": 2.0, "orthogonal_height": 3.0, "scale": 1.0},
        (),
    )

    result = _georef(new, old)

    assert result["status"] == "pass"
    assert result["offsets"]["B"]["rotation_deg"] is None


def test_model_named_offsets_keeps_georeference_used_by_clash_checks() -> None:
    model = _map("offsets", 1.0, 2.0, 3.0, None)

    result = _georef(model, _map("STR", 4.0, 5.0, 6.0, None))

    assert result["status"] == "fail"
    assert result["actual"]["offsets"] == model.georef
    assert result["offsets"]["STR"]["horizontal_m"] == 0.0  # "STR" sorts first, so it is the base


def test_coordination_api_returns_offsets_from_uploaded_sites(
    client: TestClient,  # noqa: F811
    ifc_path,
    tmp_path: Path,
) -> None:
    project = client.post(f"{V1}/projects", json={"name": "Offsets"}).json()["id"]
    for name, longitude in (("STR", 1), ("ARCH", 0)):
        model_id = client.post(f"{V1}/projects/{project}/models", json={"name": name}).json()["id"]
        model = ifcopenshell.open(ifc_path("clean"))
        site = model.by_type("IfcSite")[0]
        site.RefLatitude = (0, 0, 0)
        site.RefLongitude = (longitude, 0, 0)
        site.RefElevation = 12.0
        path = tmp_path / f"{name}.ifc"
        model.write(str(path))
        assert _upload(client, model_id, path)["status"] == "done"

    response = client.get(f"{V1}/projects/{project}/coordination")
    assert response.status_code == 200
    georef = next(c for c in response.json()["checks"] if c["check"] == "georeferencing")
    assert georef["status"] == "warning"
    assert georef["actual"]["STR"]["ref_elevation"] == 12.0
    assert georef["offsets"] == {
        "ARCH": {"horizontal_m": 0.0},
        "STR": {"horizontal_m": pytest.approx(111195.080, abs=0.001)},
    }
