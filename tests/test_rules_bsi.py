"""Known-answer tests for the ported buildingSMART rules: one passing and one failing model each."""

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.rules.bsi import BSI_RULES, run_bsi
from axiom.services import audits
from tests.test_missing_inputs import audit_env  # noqa: F401 - fixture

API = ifcopenshell.api.run


@pytest.fixture(autouse=True)
def _restore_owner_settings():
    """IFC2X3 models patch the global owner settings; leave them as found for other tests."""
    settings = ifcopenshell.api.owner.settings
    saved = (settings.get_user, settings.get_application)
    yield
    settings.get_user, settings.get_application = saved


def _new(schema: str = "IFC4"):
    f = ifcopenshell.file(schema=schema)
    if schema == "IFC2X3":  # the API needs an owner history in IFC2X3
        person, org = API("owner.add_person", f), API("owner.add_organisation", f)
        user = API("owner.add_person_and_organisation", f, person=person, organisation=org)
        app = f.create_entity(
            "IfcApplication",
            ApplicationDeveloper=org,
            Version="1",
            ApplicationFullName="t",
            ApplicationIdentifier="t",
        )
        ifcopenshell.api.owner.settings.get_user = lambda _ifc: user
        ifcopenshell.api.owner.settings.get_application = lambda _ifc: app
    return f, API("root.create_entity", f, ifc_class="IfcProject", name="P")


def _spatial(f, project, *, site=True):
    """Project > [Site >] Building > Storey, properly aggregated."""
    parent = project
    out = {}
    for cls in (["IfcSite"] if site else []) + ["IfcBuilding", "IfcBuildingStorey"]:
        out[cls] = API("root.create_entity", f, ifc_class=cls, name=cls)
        API("aggregate.assign_object", f, products=[out[cls]], relating_object=parent)
        parent = out[cls]
    return out


def _wall(f, container=None):
    w = API("root.create_entity", f, ifc_class="IfcWall", name="W")
    if container is not None:
        API("spatial.assign_container", f, products=[w], relating_structure=container)
    return w


def _run(tmp_path, f, rule_id: str):
    path = tmp_path / "m.ifc"
    f.write(str(path))
    out = run_bsi(path, 1)
    found = [x for x in out.findings if x.rule_id == f"bSI-{rule_id}"]
    return out.counts[f"bSI-{rule_id}"], found


def _aggregate(f, part, parent):
    """Raw IfcRelAggregates: the API would drop the part's spatial containment."""
    f.create_entity(
        "IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=parent, RelatedObjects=[part]
    )


def _clean(f, project):
    s = _spatial(f, project)
    _wall(f, s["IfcBuildingStorey"])
    return s


def test_registry_cites_source_commit_and_licence():
    assert [m.id for m, _ in BSI_RULES] == [
        f"bSI-{i}"
        for i in (
            "PJS001",
            "PJS002",
            "PJS003",
            "PJS101",
            "SPS001",
            "SPS002",
            "SPS003",
            "SPS005",
            "SPS007",
            "SPS008",
        )
    ]
    for m, _ in BSI_RULES:
        assert m.source.kind == "ifc_spec"
        assert m.source.edition == "893f8275049b8960c3ce0c7379b4b57aefeaa8f9"
        assert "MIT" in m.source.reference
        assert m.source.uri.endswith(".feature")
    severity = {m.id: m.severity for m, _ in BSI_RULES}
    assert severity["bSI-PJS101"] == severity["bSI-SPS008"] == "medium"


def test_clean_model_has_no_bsi_findings(tmp_path):
    f, p = _new()
    _clean(f, p)
    crs = f.create_entity("IfcProjectedCRS", Name="EPSG:32642")  # GRF003: a building needs a CRS
    ctx = API("context.add_context", f, context_type="Model")  # IFC106: the CRS is reached from the project
    API(
        "context.add_context",
        f,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=ctx,
    )
    f.create_entity(
        "IfcMapConversion", SourceCRS=ctx, TargetCRS=crs, Eastings=0.0, Northings=0.0, OrthogonalHeight=0.0
    )
    path = tmp_path / "c.ifc"
    f.write(str(path))
    assert [x.rule_id for x in run_bsi(path, 1).findings] == []


# PJS003
def test_pjs003_passes_valid_guid(tmp_path):
    f, p = _new()
    counts, found = _run(tmp_path, f, "PJS003")
    assert counts == {"pass": 1} and not found


@pytest.mark.parametrize(
    ("guid", "issue"),
    [
        ("0" * 21, "guid:length"),
        ("0" * 21 + "!", "guid:charset"),
        ("0" * 21 + ",", "guid:charset"),  # "," is not an encoding character
        ("4" + "0" * 21, "guid:first_char"),
    ],
)
def test_pjs003_fails_each_constraint(tmp_path, guid, issue):
    f, p = _new()
    p.GlobalId = guid
    _, found = _run(tmp_path, f, "PJS003")
    assert [x.issue_key for x in found] == [issue]


# PJS101
def test_pjs101_one_project_passes(tmp_path):
    f, _ = _new()
    assert _run(tmp_path, f, "PJS101")[0] == {"pass": 1}


def test_pjs101_two_projects_is_a_warning(tmp_path):
    f, _ = _new()
    API("root.create_entity", f, ifc_class="IfcProject", name="Q")
    _, found = _run(tmp_path, f, "PJS101")
    assert [(x.status, x.severity, x.actual) for x in found] == [("warning", "medium", "2")]


# PJS001
def _length_unit(
    f, project, name, *, prefix="MILLI", factor=25.4, si="METRE", unit_type="LENGTHUNIT", cls=None
):
    si_unit = f.createIfcSIUnit(None, unit_type, prefix, si)
    mwu = f.createIfcMeasureWithUnit(f.createIfcLengthMeasure(factor), si_unit)
    dims = f.createIfcDimensionalExponents(1, 0, 0, 0, 0, 0, 0)
    if cls == "IfcConversionBasedUnitWithOffset":
        unit = f.createIfcConversionBasedUnitWithOffset(dims, unit_type, name, mwu, 0.0)
    else:
        unit = f.createIfcConversionBasedUnit(dims, unit_type, name, mwu)
    project.UnitsInContext = f.createIfcUnitAssignment([unit])


def _pjs001(tmp_path, name, **kw):
    f, p = _new()
    unit_type = kw.setdefault("unit_type", "LENGTHUNIT")
    _length_unit(f, p, name, **kw)
    counts, found = _run(tmp_path, f, "PJS001")
    return counts, sorted(x.issue_key.rsplit(":", 1)[1] for x in found), unit_type


def test_pjs001_passes_inch_as_25_4_millimetre(tmp_path):
    assert _pjs001(tmp_path, "inch")[:2] == ({"pass": 1}, [])


def test_pjs001_accepts_the_same_factor_in_another_prefix(tmp_path):
    assert _pjs001(tmp_path, "inch", prefix=None, factor=0.0254)[:2] == ({"pass": 1}, [])


def test_pjs001_name_is_case_insensitive(tmp_path):
    assert _pjs001(tmp_path, "INCH")[:2] == ({"pass": 1}, [])


def test_pjs001_fails_unknown_name_and_wrong_si_unit(tmp_path):
    assert _pjs001(tmp_path, "thumb", prefix=None, si="GRAM")[1] == ["name", "si_unit"]


def test_pjs001_fails_wrong_conversion_factor(tmp_path):
    assert _pjs001(tmp_path, "inch", prefix=None, factor=25.4)[1] == ["factor"]  # 25.4 m, not 25.4 mm


def test_pjs001_factor_tolerance_is_one_part_per_million(tmp_path):
    assert _pjs001(tmp_path, "inch", factor=25.4 * (1 + 5e-7))[1] == []
    assert _pjs001(tmp_path, "inch", factor=25.4 * (1 + 5e-6))[1] == ["factor"]


def test_pjs001_acre_is_not_a_length_name(tmp_path):
    assert _pjs001(tmp_path, "acre", prefix=None, factor=4046.873)[1] == ["name"]  # table row is AREAUNIT


def test_pjs001_matches_conversion_based_unit_exactly_not_subtypes(tmp_path):
    counts, issues, _ = _pjs001(tmp_path, "thumb", cls="IfcConversionBasedUnitWithOffset")
    assert counts == {"not_applicable": 1} and issues == []


# PJS002
def test_pjs002_passes_declared_project_library(tmp_path):
    f, p = _new()
    lib = API("root.create_entity", f, ifc_class="IfcProjectLibrary", name="L")
    API("project.assign_declaration", f, definitions=[lib], relating_context=p)
    assert _run(tmp_path, f, "PJS002")[0] == {"pass": 1}


def test_pjs002_fails_declared_wall(tmp_path):
    f, p = _new()
    API("project.assign_declaration", f, definitions=[_wall(f)], relating_context=p)
    _, found = _run(tmp_path, f, "PJS002")
    assert [x.issue_key for x in found] == ["declares:IfcWall"]


def test_pjs002_not_applicable_on_ifc2x3(tmp_path):
    f, _ = _new("IFC2X3")  # IFC2X3 has no IfcRelDeclares: by_type would raise
    assert _run(tmp_path, f, "PJS002")[0] == {"not_applicable": 1}


def test_pjs002_unset_relating_context_keeps_other_findings(tmp_path):
    f, p = _new()
    wall = _wall(f)
    f.create_entity("IfcRelDeclares", GlobalId=ifcopenshell.guid.new(), RelatedDefinitions=[_wall(f)])
    API("project.assign_declaration", f, definitions=[wall], relating_context=p)
    counts, found = _run(tmp_path, f, "PJS002")
    assert [x.issue_key for x in found] == ["declares:IfcWall"] and "error" not in counts


# SPS001
def _coordination_view(f):
    f.header.file_description.description = ("ViewDefinition [CoordinationView_V2.0]",)


def test_sps001_not_applicable_without_the_mvd(tmp_path):
    f, p = _new("IFC2X3")
    assert _run(tmp_path, f, "SPS001")[0] == {"not_applicable": 1}


def test_sps001_passes_site_building_chain(tmp_path):
    f, p = _new("IFC2X3")
    _coordination_view(f)
    _spatial(f, p)
    assert _run(tmp_path, f, "SPS001")[0] == {"pass": 1}


def test_sps001_fails_two_sites_no_building_link(tmp_path):
    f, p = _new("IFC2X3")
    _coordination_view(f)
    for _ in range(2):
        site = API("root.create_entity", f, ifc_class="IfcSite", name="S")
        API("aggregate.assign_object", f, products=[site], relating_object=p)
    API("root.create_entity", f, ifc_class="IfcBuilding", name="B")
    _, found = _run(tmp_path, f, "SPS001")
    assert [x.issue_key for x in found] == ["site:count"]  # an unaggregated building is not checked (step)


def test_sps001_fails_without_building(tmp_path):
    f, p = _new("IFC2X3")
    _coordination_view(f)
    _, found = _run(tmp_path, f, "SPS001")
    assert [x.issue_key for x in found] == ["building:none"]


@pytest.mark.parametrize(
    ("description", "applies"),
    [
        ("ViewDefinition [coordinationview_v2.0]", True),
        ("ViewDefinition [CoordinationView_V2.0_Experimental]", False),
        ("ViewDefinition [CoordinationView_V2.0, Other]", False),
        ("ViewDefinition [ReferenceView_V1.2]", False),
    ],
)
def test_sps001_matches_the_declared_mvd_exactly_and_case_insensitively(tmp_path, description, applies):
    f, _ = _new("IFC2X3")
    f.header.file_description.description = (description,)
    counts, _ = _run(tmp_path, f, "SPS001")
    assert ("not_applicable" not in counts) is applies


def test_sps001_unset_relating_object_keeps_other_findings(tmp_path):
    f, p = _new("IFC2X3")
    _coordination_view(f)
    for _ in range(2):
        API("root.create_entity", f, ifc_class="IfcSite", name="S")
    b = API("root.create_entity", f, ifc_class="IfcBuilding", name="B")
    f.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[b])
    counts, found = _run(tmp_path, f, "SPS001")
    assert sorted(x.issue_key for x in found) == ["building:assignment", "site:count"]
    assert "error" not in counts


# SPS002
def test_sps002_passes_table_conform_breakdown(tmp_path):
    f, p = _new()
    _spatial(f, p)
    counts, found = _run(tmp_path, f, "SPS002")
    assert counts == {"pass": 4} and not found  # site, building, storey and the project as the whole


def test_sps002_fails_storey_aggregated_by_project(tmp_path):
    f, p = _new()
    s = API("root.create_entity", f, ifc_class="IfcBuildingStorey", name="X")
    API("aggregate.assign_object", f, products=[s], relating_object=p)
    _, found = _run(tmp_path, f, "SPS002")
    assert [x.issue_key for x in found] == ["aggregation:IfcBuildingStorey:part:IfcProject"]  # once


def test_sps002_fails_wall_aggregated_by_project(tmp_path):
    f, p = _new()
    _aggregate(f, _wall(f), p)
    _, found = _run(tmp_path, f, "SPS002")
    assert [(x.ifc_class, _no_guid(x.issue_key)) for x in found] == [
        ("IfcProject", "aggregation:IfcProject:whole:IfcWall")
    ]


def test_sps002_ifc4x3_bridge_may_aggregate_road_through_ifcfacility(tmp_path):
    f, p = _new("IFC4X3")
    bridge = API("root.create_entity", f, ifc_class="IfcBridge", name="B")
    road = API("root.create_entity", f, ifc_class="IfcRoad", name="R")
    _aggregate(f, bridge, p)
    _aggregate(f, road, bridge)
    counts, found = _run(tmp_path, f, "SPS002")
    assert not found and counts["pass"] == 3


@pytest.mark.parametrize(("assembly_first", "fails"), [(False, False), (True, True)])
def test_sps002_checks_only_the_first_aggregation_like_the_bsi_step(tmp_path, assembly_first, fails):
    f, p = _new("IFC4X3")
    railway = API("root.create_entity", f, ifc_class="IfcRailway", name="R")
    _aggregate(f, railway, p)
    part = API("root.create_entity", f, ifc_class="IfcRailwayPart", name="P")
    assembly = API("root.create_entity", f, ifc_class="IfcElementAssembly", name="A")
    order = [assembly, part] if assembly_first else [part, assembly]
    for child in order:  # one relationship each, in this order
        guid = ifcopenshell.guid.new()
        f.create_entity("IfcRelAggregates", GlobalId=guid, RelatingObject=railway, RelatedObjects=[child])
    _, found = _run(tmp_path, f, "SPS002")
    assert (
        "aggregation:IfcRailway:whole:IfcElementAssembly" in [_no_guid(x.issue_key) for x in found]
    ) is fails


def test_sps002_unset_relating_object_keeps_other_findings(tmp_path):
    f, p = _new()
    s = API("root.create_entity", f, ifc_class="IfcBuildingStorey", name="X")
    f.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[s])
    _aggregate(f, _wall(f), p)
    counts, found = _run(tmp_path, f, "SPS002")
    assert [_no_guid(x.issue_key) for x in found] == ["aggregation:IfcProject:whole:IfcWall"]
    assert "error" not in counts


def test_sps002_not_applicable_on_ifc2x3(tmp_path):
    f, _ = _new("IFC2X3")
    assert _run(tmp_path, f, "SPS002")[0] == {"not_applicable": 1}


# SPS005
def test_sps005_passes_contained_element(tmp_path):
    f, p = _new()
    _clean(f, p)
    assert _run(tmp_path, f, "SPS005")[0] == {"pass": 1}


def test_sps005_fails_uncontained_and_double_parent(tmp_path):
    f, p = _new()
    s = _spatial(f, p)
    _wall(f)  # no relationship
    both = _wall(f, s["IfcBuildingStorey"])  # contained and aggregated
    _aggregate(f, both, _wall(f, s["IfcBuildingStorey"]))
    counts, found = _run(tmp_path, f, "SPS005")
    assert sorted(x.actual for x in found) == ["Decomposes,ContainedInStructure", "none"]
    assert counts["pass"] == 1


# SPS007
def test_sps007_passes_contained_wall_and_grid(tmp_path):
    f, p = _new()
    s = _spatial(f, p)
    _wall(f, s["IfcBuildingStorey"])
    grid = API("root.create_entity", f, ifc_class="IfcGrid", name="G")
    API("spatial.assign_container", f, products=[grid], relating_structure=s["IfcBuilding"])
    counts, found = _run(tmp_path, f, "SPS007")
    assert counts == {"pass": 5} and not found  # incl. site, building, storey: no containment


def test_sps007_fails_each_scenario(tmp_path):
    f, p = _new()
    s = _spatial(f, p)
    store = s["IfcBuildingStorey"]
    _wall(f)  # element not contained
    API("root.create_entity", f, ifc_class="IfcGrid", name="G")  # grid not contained
    API("root.create_entity", f, ifc_class="IfcAnnotation", name="A")  # annotation not contained
    part_parent = _wall(f, store)
    part = _wall(f, store)  # aggregated part that is also contained
    _aggregate(f, part, part_parent)
    _, found = _run(tmp_path, f, "SPS007")
    assert sorted(x.issue_key for x in found) == [
        "containment:aggregated_part",
        "containment:annotation",
        "containment:element",
        "containment:grid",
    ]


def test_sps007_fails_contained_alignment_ifc4x3(tmp_path):
    f, p = _new("IFC4X3")
    s = _spatial(f, p)
    a = API("root.create_entity", f, ifc_class="IfcAlignment", name="A")
    API("spatial.assign_container", f, products=[a], relating_structure=s["IfcBuilding"])
    _, found = _run(tmp_path, f, "SPS007")
    assert [x.issue_key for x in found] == ["containment:other"]


def test_sps007_ifc2x3_annotation_nested_under_annotation_is_exempt(tmp_path):
    f, p = _new("IFC2X3")
    s = _spatial(f, p)
    parent = API("root.create_entity", f, ifc_class="IfcAnnotation", name="A")
    API("spatial.assign_container", f, products=[parent], relating_structure=s["IfcBuilding"])
    child = API("root.create_entity", f, ifc_class="IfcAnnotation", name="C")
    f.create_entity(
        "IfcRelNests", GlobalId=ifcopenshell.guid.new(), RelatingObject=parent, RelatedObjects=[child]
    )
    counts, found = _run(tmp_path, f, "SPS007")
    assert not found and "error" not in counts


def test_sps007_unset_relating_structure_keeps_other_findings(tmp_path):
    f, p = _new()
    _spatial(f, p)
    f.create_entity(
        "IfcRelContainedInSpatialStructure", GlobalId=ifcopenshell.guid.new(), RelatedElements=[_wall(f)]
    )
    _wall(f)
    counts, found = _run(tmp_path, f, "SPS007")
    assert [x.issue_key for x in found] == ["containment:element"] * 2
    assert "error" not in counts


def test_audit_persists_a_bsi_sps007_finding_for_an_uncontained_wall(audit_env, ifc_path, tmp_path):  # noqa: F811
    from axiom.services import projects, revisions  # noqa: PLC0415

    engine, _, files = audit_env
    f = ifcopenshell.open(str(ifc_path("clean")))
    assert f.schema == "IFC4"
    API("root.create_entity", f, ifc_class="IfcWall", name="Loose")
    f.write(str(loose := tmp_path / "loose.ifc"))
    model_id = projects.ensure_model(engine, "Demo", "Loose")
    rev = revisions.ingest(engine, model_id, loose, files_dir=files).revision_id
    run = audits.run_audit(engine, rev, files_dir=files)
    stored = [x for x in audits.load_findings(engine, run.audit_run_id) if x.rule_id == "bSI-SPS007"]
    assert [(x.element_name, x.issue_key) for x in stored] == [("Loose", "containment:element")]


def test_rule_without_population_reports_not_applicable(tmp_path):
    f, _ = _new()
    assert _run(tmp_path, f, "PJS002")[0] == {"not_applicable": 1}


def _no_guid(issue_key: str) -> str:
    return issue_key.rsplit(":", 1)[0] if ":whole:" in issue_key else issue_key


def test_sps002_two_bad_parts_give_two_distinct_findings(tmp_path):
    f, p = _new()
    storey = API("root.create_entity", f, ifc_class="IfcBuildingStorey", name="S")
    _aggregate(f, storey, p)
    API("aggregate.assign_object", f, products=[_wall(f), _wall(f)], relating_object=storey)
    _, found = _run(tmp_path, f, "SPS002")
    keys = [x.identity_key for x in found if ":whole:IfcWall:" in x.issue_key]
    assert len(keys) == 2 and len(set(keys)) == 2
