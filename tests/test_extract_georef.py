from pathlib import Path

import ifcopenshell
import pytest

from axiom.extract import extract


@pytest.mark.parametrize(("axes", "rotation"), [((0.0, 1.0), 90.0), ((None, None), None)])
@pytest.mark.parametrize("explicit_map_unit", [True, False])
def test_extract_keeps_map_coordinates_and_records_rotation_and_unit(
    tmp_path: Path, ifc_path, axes: tuple, rotation: float | None, explicit_map_unit: bool
) -> None:
    model = ifcopenshell.open(ifc_path("clean" if explicit_map_unit else "weird_units"))
    map_unit = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    crs = model.create_entity(
        "IfcProjectedCRS", Name="EPSG:32642", MapUnit=map_unit if explicit_map_unit else None
    )
    model.create_entity(
        "IfcMapConversion",
        SourceCRS=model.by_type("IfcGeometricRepresentationContext")[0],
        TargetCRS=crs,
        Eastings=300010.0,
        Northings=400000.0,
        OrthogonalHeight=12000.0,
        XAxisAbscissa=axes[0],
        XAxisOrdinate=axes[1],
        Scale=1.0,
    )
    path = tmp_path / "map.ifc"
    model.write(str(path))

    assert extract(path).meta.georef == {
        "crs": "EPSG:32642",
        "eastings": 300010.0,
        "northings": 400000.0,
        "orthogonal_height": 12000.0,
        "scale": 1.0,
        "rotation_deg": rotation,
        "map_unit_scale": 0.001,
    }


@pytest.mark.parametrize("elevation", [0.0, 54.2, None])
def test_extract_records_site_reference_elevation_and_fractional_arcseconds(
    tmp_path: Path, ifc_path, elevation: float | None
) -> None:
    model = ifcopenshell.open(ifc_path("clean"))
    site = model.by_type("IfcSite")[0]
    site.RefLatitude = (0, 0, 0)
    site.RefLongitude = (-1, -30, -18, -360000)
    site.RefElevation = elevation
    path = tmp_path / "site.ifc"
    model.write(str(path))

    georef = extract(path).meta.georef
    assert georef is not None
    assert georef["ref_latitude"] == 0.0
    assert georef["ref_longitude"] == pytest.approx(-1.5051)
    assert georef.get("ref_elevation") == elevation


def test_extract_keeps_site_elevation_without_latitude_or_longitude(tmp_path: Path, ifc_path) -> None:
    model = ifcopenshell.open(ifc_path("clean"))
    site = model.by_type("IfcSite")[0]
    site.RefLatitude = site.RefLongitude = None
    site.RefElevation = 85.0
    path = tmp_path / "site-height.ifc"
    model.write(str(path))

    assert extract(path).meta.georef == {"ref_elevation": 85.0}
