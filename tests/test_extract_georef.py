from pathlib import Path

import ifcopenshell
import pytest

from axiom.extract import extract


@pytest.mark.parametrize(("axes", "rotation"), [((0.0, 1.0), 90.0), ((None, None), None)])
@pytest.mark.parametrize("explicit_map_unit", [True, False])
def test_extract_keeps_map_coordinates_and_records_rotation_and_unit(
    tmp_path: Path, ifc_path, axes: tuple, rotation: float | None, explicit_map_unit: bool
) -> None:
    model = ifcopenshell.open(ifc_path("clean_local" if explicit_map_unit else "weird_units_local"))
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
        "x_axis_abscissa": axes[0],
        "x_axis_ordinate": axes[1],
        "rotation_deg": rotation,
        "map_unit_scale": 0.001,
    }


def _add_georef_pset(
    model: ifcopenshell.file,
    owner: ifcopenshell.entity_instance,
    name: str,
    values: tuple[tuple[str, str, float | str], ...],
) -> None:
    pset = model.create_entity(
        "IfcPropertySet",
        GlobalId=ifcopenshell.guid.new(),
        Name=name,
        HasProperties=[
            model.create_entity(
                "IfcPropertySingleValue", Name=key, NominalValue=model.create_entity(kind, value)
            )
            for key, kind, value in values
        ],
    )
    model.create_entity(
        "IfcRelDefinesByProperties",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=[owner],
        RelatingPropertyDefinition=pset,
    )


@pytest.mark.parametrize(("owner_class", "prefix"), [("IfcProject", "ePSet"), ("IfcSite", "EPset")])
def test_ifc2x3_extracts_map_conversion_and_verbatim_crs(
    tmp_path: Path, owner_class: str, prefix: str
) -> None:
    model = ifcopenshell.file(schema="IFC2X3")
    unit = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    project = model.create_entity(
        "IfcProject",
        GlobalId=ifcopenshell.guid.new(),
        UnitsInContext=model.create_entity("IfcUnitAssignment", Units=[unit]),
    )
    site = model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), RefElevation=7.0)
    owner = project if owner_class == "IfcProject" else site
    _add_georef_pset(
        model,
        owner,
        f"{prefix}_MapConversion",
        (
            ("Eastings", "IfcLengthMeasure", 333780622.0),
            ("Northings", "IfcLengthMeasure", 6246775891.0),
            ("OrthogonalHeight", "IfcLengthMeasure", 97457.0),
            ("XAxisAbscissa", "IfcReal", 0.0),
            ("XAxisOrdinate", "IfcReal", -1.0),
            ("Scale", "IfcReal", 0.999998),
        ),
    )
    _add_georef_pset(model, owner, f"{prefix}_ProjectedCRS", (("Name", "IfcLabel", " Local Grid / KZ "),))
    path = tmp_path / "map-2x3.ifc"
    model.write(str(path))

    assert extract(path).meta.georef == {
        "crs": " Local Grid / KZ ",
        "eastings": 333780622.0,
        "northings": 6246775891.0,
        "orthogonal_height": 97457.0,
        "x_axis_abscissa": 0.0,
        "x_axis_ordinate": -1.0,
        "rotation_deg": -90.0,
        "scale": 0.999998,
        "map_unit_scale": 0.001,
        "ref_elevation": 7.0,
    }


def test_ifc2x3_reports_crs_and_site_without_a_complete_map_conversion(tmp_path: Path) -> None:
    model = ifcopenshell.file(schema="IFC2X3")
    model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new())
    site = model.create_entity("IfcSite", GlobalId=ifcopenshell.guid.new(), RefElevation=7.0)
    _add_georef_pset(model, site, "ePSet_MapConversion", (("Eastings", "IfcLengthMeasure", 12.0),))
    _add_georef_pset(model, site, "ePSet_ProjectedCRS", (("Name", "IfcLabel", "Survey grid"),))
    path = tmp_path / "crs-only.ifc"
    model.write(str(path))

    assert extract(path).meta.georef == {"crs": "Survey grid", "ref_elevation": 7.0}


@pytest.mark.parametrize("elevation", [0.0, 54.2, None])
def test_extract_records_site_reference_elevation_and_fractional_arcseconds(
    tmp_path: Path, ifc_path, elevation: float | None
) -> None:
    model = ifcopenshell.open(ifc_path("clean_local"))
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
    model = ifcopenshell.open(ifc_path("clean_local"))
    site = model.by_type("IfcSite")[0]
    site.RefLatitude = site.RefLongitude = None
    site.RefElevation = 85.0
    path = tmp_path / "site-height.ifc"
    model.write(str(path))

    assert extract(path).meta.georef == {"ref_elevation": 85.0}
