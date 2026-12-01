"""Known-answer tests for the ported buildingSMART rules: one passing and one failing model each."""

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.guid
import pytest

from axiom.rules.bsi import BSI_RULES, run_bsi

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
        f"bSI-{i}" for i in ("PJS001", "PJS002", "PJS003", "PJS101", "SPS001", "SPS002", "SPS005", "SPS007")
    ]
    for m, _ in BSI_RULES:
        assert m.source.kind == "ifc_spec"
        assert m.source.edition == "893f8275049b8960c3ce0c7379b4b57aefeaa8f9"
        assert "MIT" in m.source.reference
        assert m.source.uri.endswith(".feature")
    assert {m.id: m.severity for m, _ in BSI_RULES}["bSI-PJS101"] == "medium"


def test_clean_model_has_no_bsi_findings(tmp_path):
    f, p = _new()
    _clean(f, p)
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
    [("0" * 21, "guid:length"), ("0" * 21 + "!", "guid:charset"), ("4" + "0" * 21, "guid:first_char")],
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
def _length_unit(f, project, name, component_name="METRE"):
    si = f.createIfcSIUnit(None, "LENGTHUNIT", None, component_name)
    mwu = f.createIfcMeasureWithUnit(f.createIfcLengthMeasure(25.4), si)
    unit = f.createIfcConversionBasedUnit(
        f.createIfcDimensionalExponents(1, 0, 0, 0, 0, 0, 0), "LENGTHUNIT", name, mwu
    )
    project.UnitsInContext = f.createIfcUnitAssignment([unit])


def test_pjs001_passes_known_unit_based_on_metre(tmp_path):
    f, p = _new()
    _length_unit(f, p, "inch")
    assert _run(tmp_path, f, "PJS001")[0] == {"pass": 1}


def test_pjs001_fails_unknown_name_and_wrong_si_unit(tmp_path):
    f, p = _new()
    _length_unit(f, p, "thumb", component_name="GRAM")
    _, found = _run(tmp_path, f, "PJS001")
    assert sorted(x.issue_key.rsplit(":", 1)[1] for x in found) == ["name", "si_unit"]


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
    assert sorted(x.issue_key for x in found) == ["building:assignment", "site:count"]


def test_sps001_fails_without_building(tmp_path):
    f, p = _new("IFC2X3")
    _coordination_view(f)
    _, found = _run(tmp_path, f, "SPS001")
    assert [x.issue_key for x in found] == ["building:none"]


# SPS002
def test_sps002_passes_table_conform_breakdown(tmp_path):
    f, p = _new()
    _spatial(f, p)
    counts, found = _run(tmp_path, f, "SPS002")
    assert counts == {"pass": 3} and not found


def test_sps002_fails_storey_aggregated_by_project(tmp_path):
    f, p = _new()
    s = API("root.create_entity", f, ifc_class="IfcBuildingStorey", name="X")
    API("aggregate.assign_object", f, products=[s], relating_object=p)
    _, found = _run(tmp_path, f, "SPS002")
    assert [x.issue_key for x in found] == ["aggregation:IfcBuildingStorey"]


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


def test_rule_without_population_reports_not_applicable(tmp_path):
    f, _ = _new()
    assert _run(tmp_path, f, "PJS002")[0] == {"not_applicable": 1}
