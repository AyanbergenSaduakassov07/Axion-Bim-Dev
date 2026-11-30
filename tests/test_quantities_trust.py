"""Known answers for quantity trust, using small ifcopenshell-built fixtures."""

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.material
import ifcopenshell.api.owner
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.unit
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from axiom.cli import app
from axiom.extract import extract
from axiom.quantities import aggregate, geometry_volumes, run_qto_002
from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture


@pytest.fixture
def model() -> ifcopenshell.file:
    return _new_model("IFC4")


def _new_model(schema: str) -> ifcopenshell.file:
    f = ifcopenshell.file(schema=schema)
    if schema == "IFC2X3":
        person = ifcopenshell.api.owner.add_person(f)
        org = ifcopenshell.api.owner.add_organisation(f)
        ifcopenshell.api.owner.add_person_and_organisation(f, person=person, organisation=org)
        ifcopenshell.api.owner.add_application(f, application_developer=org)
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject")
    ifcopenshell.api.unit.assign_unit(
        f,
        units=[
            ifcopenshell.api.unit.add_si_unit(f, unit_type=kind)
            for kind in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")
        ],
    )
    context = ifcopenshell.api.context.add_context(f, context_type="Model")
    ifcopenshell.api.context.add_context(
        f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=context
    )
    return f


def _box(model: ifcopenshell.file, ifc_class: str, *, geometry: bool = True) -> ifcopenshell.entity_instance:
    el = ifcopenshell.api.root.create_entity(model, ifc_class=ifc_class)
    if geometry:
        body = model.by_type("IfcGeometricRepresentationSubContext")[0]
        rep = ifcopenshell.api.geometry.add_wall_representation(
            model,
            context=body,
            length=2,
            height=1,
            thickness=0.5,  # 1 m³, 7 m²
        )
        ifcopenshell.api.geometry.assign_representation(model, product=el, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=el)
    return el


def _qto(
    el: ifcopenshell.entity_instance,
    quantities: dict[str, float],
    set_name: str = "Qto_Test",
) -> None:
    types = {"Area": "Area", "Volume": "Volume", "Length": "Length", "Weight": "Weight"}
    qto = ifcopenshell.api.pset.add_qto(el.file, product=el, name=set_name)
    qto.Quantities = [
        el.file.create_entity(
            "IfcQuantity" + next(kind for suffix, kind in types.items() if name.endswith(suffix)),
            name,
            None,
            None,
            value,
        )
        for name, value in quantities.items()
    ]


def _write(model: ifcopenshell.file, tmp_path: Path) -> Path:
    path = tmp_path / "synthetic.ifc"
    model.write(path)
    return path


def test_gross_net_checks_same_set_without_geometry(model: ifcopenshell.file, tmp_path: Path) -> None:
    beam = _box(model, "IfcBeam", geometry=False)
    _qto(beam, {"GrossLength": 1.0, "NetLength": 2.0})
    _qto(beam, {"GrossLength": 0.5}, "Qto_Other")
    snap = extract(_write(model, tmp_path))
    rows = {(r.qto, r.quantity): r for r in aggregate(snap)}
    gross = rows["Qto_Test", "GrossLength"]
    assert gross.suspect and gross.total is None
    assert "NetLength" in gross.suspect_reason
    assert rows["Qto_Other", "GrossLength"].total == 0.5
    (finding,) = run_qto_002(snap, {}, model_id=1).findings
    assert finding.status == "fail" and "GrossLength" in finding.message


def test_all_geometry_outliers_reach_rows_and_findings(model: ifcopenshell.file, tmp_path: Path) -> None:
    slab = _box(model, "IfcSlab")
    _qto(slab, {"NetVolume": 1.0, "GrossVolume": 10.01, "GrossArea": 70.01})
    _qto(slab, {"CustomVolume": 0.49}, "Qto_Other")
    path = _write(model, tmp_path)
    snap, geometry = extract(path), geometry_volumes(path)
    rows = {r.quantity: r for r in aggregate(snap, geometry=geometry)}
    failed = {"GrossVolume", "GrossArea", "CustomVolume"}
    assert {r.quantity for r in rows.values() if r.suspect} == failed
    assert all(rows[name].total is None and rows[name].suspect_reason for name in failed)
    assert rows["NetVolume"].total == 1.0
    findings = run_qto_002(snap, geometry, model_id=1).findings
    assert all(any(name in finding.message for finding in findings) for name in failed)


@pytest.mark.parametrize("volume", [0.5, 2.0])
def test_geometry_threshold_boundaries_are_inclusive(
    model: ifcopenshell.file, tmp_path: Path, volume: float
) -> None:
    slab = _box(model, "IfcSlab")
    _qto(slab, {"GrossVolume": volume, "GrossArea": 70.0})
    path = _write(model, tmp_path)
    snap, geometry = extract(path), geometry_volumes(path)
    rows = {r.quantity: r for r in aggregate(snap, geometry=geometry)}
    assert (rows["GrossVolume"].suspect, rows["GrossVolume"].total) == (False, volume)
    assert (rows["GrossArea"].suspect, rows["GrossArea"].total) == (False, 70.0)
    assert not run_qto_002(snap, geometry, model_id=1).findings


def test_area_check_uses_the_ifc_unit_with_a_custom_quantity_name(
    model: ifcopenshell.file, tmp_path: Path
) -> None:
    el = _box(model, "IfcSlab")
    area_unit = ifcopenshell.api.unit.add_si_unit(model, unit_type="AREAUNIT", prefix="MILLI")
    qto = ifcopenshell.api.pset.add_qto(model, product=el, name="Qto_Custom")
    qto.Quantities = [model.create_entity("IfcQuantityArea", "Coverage", None, area_unit, 71_000_000.0)]
    path = _write(model, tmp_path)
    rows = aggregate(extract(path), geometry=geometry_volumes(path))
    row = next(r for r in rows if r.quantity == "Coverage")
    assert row.unit == "m2" and row.suspect and row.total is None


@pytest.mark.parametrize("ifc_class", ["IfcBeam", "IfcColumn", "IfcMember"])
def test_area_cap_is_per_element_and_independent_of_geometry(
    model: ifcopenshell.file, tmp_path: Path, ifc_class: str
) -> None:
    for area in (10_000.0, 10_000.0, 10_001.0):
        _qto(_box(model, ifc_class, geometry=False), {"GrossSurfaceArea": area})
    snap = extract(_write(model, tmp_path))
    (row,) = aggregate(snap)
    assert (row.total, row.count, row.suspect, row.missing) == (20_000.0, 2, True, ())
    assert "10,000" in row.suspect_reason
    (included,) = aggregate(snap, include_suspect=True)
    assert (included.total, included.count, included.suspect) == (30_001.0, 3, True)
    audit = run_qto_002(snap, {}, model_id=1)
    assert audit.counts["QTO-002"] == {"insufficient_data": 2, "fail": 1}


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CliRunner:
    monkeypatch.setenv("AXIOM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("AXIOM_DB_URL", raising=False)
    return CliRunner()


def test_cli_marks_excluded_rows_and_can_include_them(
    cli: CliRunner, model: ifcopenshell.file, tmp_path: Path
) -> None:
    _qto(_box(model, "IfcBeam", geometry=False), {"GrossSurfaceArea": 10_001.0})
    _qto(_box(model, "IfcBeam", geometry=False), {"GrossSurfaceArea": 8.0})
    output = tmp_path / "rows.json"
    args = ["quantities", str(_write(model, tmp_path)), "--json", str(output)]
    result = cli.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert any("!" in line and "GrossSurfaceArea" in line for line in result.output.splitlines())
    (row,) = json.loads(output.read_text())["rows"]
    assert row["suspect"] is True and row["total"] == 8.0
    result = cli.invoke(app, [*args, "--include-suspect"])
    assert result.exit_code == 0, result.output
    (row,) = json.loads(output.read_text())["rows"]
    assert row["suspect"] is True and row["total"] == 10_009.0


def test_cli_suggests_geometry_when_no_qto_sets(
    cli: CliRunner, model: ifcopenshell.file, tmp_path: Path
) -> None:
    _box(model, "IfcBeam")
    args = ["quantities", str(_write(model, tmp_path))]
    result = cli.invoke(app, args)
    assert result.exit_code == 0
    assert result.output == "no Qto sets in model; rerun with --geometry\n"
    result = cli.invoke(app, [*args, "--geometry"])
    assert result.exit_code == 0 and "1.0000" in result.output and "rerun" not in result.output


def test_cli_reuses_cached_surface_area(cli: CliRunner, model: ifcopenshell.file, tmp_path: Path) -> None:
    _qto(_box(model, "IfcSlab"), {"GrossArea": 71.0})
    args = ["quantities", str(_write(model, tmp_path))]
    result = cli.invoke(app, [*args, "--geometry"])
    assert result.exit_code == 0 and "! Qto_Test.GrossArea" in result.output
    result = cli.invoke(app, args)
    assert result.exit_code == 0 and "! Qto_Test.GrossArea" in result.output


def _density(el: ifcopenshell.entity_instance) -> None:
    f = el.file
    steel = ifcopenshell.api.material.add_material(f, name="Steel")
    ifcopenshell.api.material.assign_material(f, products=[el], material=steel)
    gram = ifcopenshell.api.unit.add_si_unit(f, unit_type="MASSUNIT")
    metre = ifcopenshell.api.unit.add_si_unit(f, unit_type="LENGTHUNIT")
    unit = ifcopenshell.api.unit.add_derived_unit(f, "MASSDENSITYUNIT", None, {gram: 1, metre: -3})
    pset = ifcopenshell.api.pset.add_pset(f, product=steel, name="Pset_MaterialCommon")
    density = f.create_entity("IfcMassDensityMeasure", 8_000_000.0)
    pset.Properties = [f.create_entity("IfcPropertySingleValue", "MassDensity", None, density, unit)]


def test_rebar_mass_uses_declared_mass_then_density_then_labelled_assumption(
    cli: CliRunner, model: ifcopenshell.file, tmp_path: Path
) -> None:
    for _ in range(2):
        declared = _box(model, "IfcReinforcingBar")
        declared.SteelGrade, declared.NominalDiameter = "B500", 0.016
        _qto(declared, {"NetWeight": 2500.0})
        qto = declared.IsDefinedBy[0].RelatingPropertyDefinition
        qto.Quantities[0].Unit = ifcopenshell.api.unit.add_si_unit(model, unit_type="MASSUNIT")
    bar = _box(model, "IfcReinforcingBar")
    bar.SteelGrade, bar.NominalDiameter = "B500", 0.020
    _density(bar)
    mesh = _box(model, "IfcReinforcingMesh")
    mesh.LongitudinalBarNominalDiameter, mesh.TransverseBarNominalDiameter = 0.008, 0.010
    output = tmp_path / "rows.json"
    args = ["quantities", str(_write(model, tmp_path)), "--json", str(output)]
    result = cli.invoke(app, args)
    assert result.exit_code == 0, result.output
    (declared_row,) = [r for r in json.loads(output.read_text())["rows"] if r["quantity"] == "Mass"]
    assert (declared_row["total"], declared_row["unit"], declared_row["method"]) == (5.0, "kg", "qto")
    result = cli.invoke(app, [*args, "--geometry"])
    assert result.exit_code == 0, result.output
    rows = [r for r in json.loads(output.read_text())["rows"] if r["quantity"] == "Mass"]
    assert len(rows) == 3 and {r["unit"] for r in rows} == {"kg"}
    assert next(r for r in rows if "16 mm" in r["group"]) == declared_row
    density = next(r for r in rows if "20 mm" in r["group"])
    assert "B500" in density["group"] and density["total"] == pytest.approx(8000)
    assert density["assumption"] is None and density["method"] == "geometry"
    fallback = next(r for r in rows if "IfcReinforcingMesh" in r["group"])
    assert "8" in fallback["group"] and "10 mm" in fallback["group"]
    assert fallback["total"] == pytest.approx(7850) and "7850 kg/m³" in fallback["assumption"]
    assert "7850 kg/m³" in result.output


def test_rebar_uses_ifc2x3_material_mass_density(cli: CliRunner, tmp_path: Path) -> None:
    f = _new_model("IFC2X3")
    bar = _box(f, "IfcReinforcingBar")
    steel = ifcopenshell.api.material.add_material(f, name="Steel")
    ifcopenshell.api.material.assign_material(f, products=[bar], material=steel)
    f.create_entity("IfcGeneralMaterialProperties", Material=steel, MassDensity=7900.0)
    output = tmp_path / "rows.json"
    result = cli.invoke(app, ["quantities", str(_write(f, tmp_path)), "--geometry", "--json", str(output)])
    assert result.exit_code == 0, result.output
    (row,) = [r for r in json.loads(output.read_text())["rows"] if r["quantity"] == "Mass"]
    assert row["total"] == pytest.approx(7900.0)
    assert row["assumption"] is None


def test_quantities_api_returns_suspect_fields_and_documents_the_row(
    client: TestClient,  # noqa: F811
    model: ifcopenshell.file,
    tmp_path: Path,
) -> None:
    _qto(_box(model, "IfcBeam", geometry=False), {"GrossSurfaceArea": 10_001.0})
    revision_id = _upload(client, _model(client), _write(model, tmp_path))["result"]["revision_id"]
    response = client.get(f"{V1}/revisions/{revision_id}/quantities")
    assert response.status_code == 200
    (row,) = response.json()["rows"]
    assert row["suspect"] is True and row["total"] is None and "10,000" in row["suspect_reason"]
    schema = client.get("/openapi.json").json()
    properties = schema["components"]["schemas"]["QuantityRow"]["properties"]
    assert {"suspect", "suspect_reason"} <= properties.keys()


def test_net_volume_keeps_the_tight_bound(model: ifcopenshell.file, tmp_path: Path) -> None:
    slab = _box(model, "IfcSlab")
    _qto(slab, {"NetVolume": 2.01, "GrossVolume": 4.5})
    path = _write(model, tmp_path)
    rows = {r.quantity: r for r in aggregate(extract(path), geometry=geometry_volumes(path))}
    assert (rows["NetVolume"].suspect, rows["GrossVolume"].suspect) == (True, False)
