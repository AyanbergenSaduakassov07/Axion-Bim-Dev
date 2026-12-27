import importlib
import pkgutil
import re

import pytest

import axiom.rules
from axiom.fix_guidance import LANGS, TOOLS, _data, lookup
from axiom.quantities import plausibility
from axiom.rules import passport, property_consistency
from axiom.rules.engine import Rule, RuleMeta, builtin_rules
from axiom.rules.kz_norms.needs_input import NEEDS_INPUT_IDS, NEEDS_INPUT_PREFIX
from axiom.rules.kz_norms.reference import REFERENCE_IDS, REFERENCE_PREFIX
from axiom.schema_check import META as SCHEMA_META
from axiom.services.standards import NAMING_RULE_ID, STATUS_RULE_ID


def _engine_rule_ids() -> set[str]:
    """Every RuleMeta id held by an axiom.rules module, plus the ids built at run time."""
    ids: set[str] = set()

    def walk(obj: object, depth: int = 0) -> None:
        if isinstance(obj, RuleMeta):
            ids.add(obj.id)
        elif isinstance(obj, Rule):
            ids.add(obj.meta.id)
        elif depth < 3 and isinstance(obj, (tuple, list, dict)):
            for item in obj.values() if isinstance(obj, dict) else obj:
                walk(item, depth + 1)

    builtin_rules()
    for info in pkgutil.walk_packages(axiom.rules.__path__, "axiom.rules."):
        for value in vars(importlib.import_module(info.name)).values():
            walk(value)
    ids |= NEEDS_INPUT_IDS | REFERENCE_IDS  # built lazily from the register
    return ids | {
        f"{NEEDS_INPUT_PREFIX}x",
        f"{REFERENCE_PREFIX}x",
        SCHEMA_META.id,
        plausibility.META.id,
        NAMING_RULE_ID,
        STATUS_RULE_ID,
        "IDS:Walls have a fire rating",
        f"{property_consistency.PROPERTY_CONSISTENCY_PREFIX}pack:key",
        f"{passport.PASS_PREFIX}ADDRESS",
        f"{passport.TEP_PREFIX}NET-AREA",
    }


def test_every_engine_rule_has_guidance() -> None:
    ids = _engine_rule_ids()
    assert len(ids) > 300
    for prefix in ("bSI-", "KZ-NORM-", "KZ-FIRE-", "KZ-MGN-", "KZ-REF-", "KZ-INPUT-", "LOD-", "MVD-"):
        assert any(i.startswith(prefix) for i in ids), prefix
    assert sorted(i for i in ids if lookup(i) is None) == []


def test_every_entry_has_all_languages() -> None:
    data = _data()
    texts = [data["element"], *data["notes"], *data["steps"].values()]
    texts += [t[tool] for t in data["properties"].values() for tool in TOOLS]
    texts += [e["summary"] for e in data["rules"]]
    for text in texts:
        assert set(text) == set(LANGS) and all(text.values()), text
    used = {k for e in data["rules"] for tool in TOOLS for k in e[tool]}
    used |= {f"reexport_{tool}" for tool in TOOLS}
    assert used == set(data["steps"])
    for template in data["properties"].values():
        for tool in TOOLS:
            fields = [set(re.findall(r"\{(\w+)\}", template[tool][lang])) for lang in LANGS]
            assert fields[0] == fields[1] == fields[2]


@pytest.mark.parametrize("rule_id", ["NOPE-001", "", "GEO-999", "bsi-GEM001"])
def test_unknown_rule_returns_none(rule_id: str) -> None:
    assert lookup(rule_id) is None


@pytest.mark.parametrize("lang", LANGS)
def test_properties_in_finding_text_become_steps(lang: str) -> None:
    text = "Axiom_KzNorm.PatientWard, Pset_DoorCommon.FireExit, Qto_SpaceBaseQuantities.NetFloorArea"
    plain = lookup("KZ-NORM-x", lang=lang)
    full = lookup("KZ-NORM-x", lang=lang, prop=text)
    for tool in TOOLS:
        steps = getattr(full, tool)
        assert len(steps) == len(getattr(plain, tool)) + 3
        assert "Axiom_KzNorm.PatientWard" in steps[0] and "IfcDoor" not in steps[0]


def test_unknown_language_falls_back_to_english() -> None:
    assert lookup("MAT-001", lang="de") == lookup("MAT-001")


@pytest.mark.parametrize(
    ("number", "step"),
    [
        (1, "door_width"),
        (8, "stair"),
        (10, "stair"),
        (13, "egress_space"),
        (14, "egress_space"),
        (16, "stair"),
    ],
)
def test_fire_rules_route_to_the_right_family(number: int, step: str) -> None:
    assert _data()["steps"][step]["en"] in lookup(f"KZ-FIRE-{number:03d}").revit


@pytest.mark.parametrize(
    ("prop", "owner"),
    [
        ("Pset_SpaceOccupancyRequirements.OccupancyNumber", "IfcSpace"),
        ("Pset_BuildingCommon.OccupancyType", "IfcBuilding"),
        ("Axiom_KzNorm.BuildingUse", "IfcBuilding"),
    ],
)
def test_property_step_names_the_class_the_engine_reads(prop: str, owner: str) -> None:
    step = lookup("KZ-FIRE-007", prop=prop).revit[0]
    assert owner in step and "IfcDoor" not in step


def test_unknown_property_set_names_no_class() -> None:
    assert "IfcDoor" not in lookup("MAT-001", prop="Pset_Unheard.Of").revit[0]


@pytest.mark.parametrize(
    "rule_id",
    ["KZ-FIRE-000", "KZ-FIRE-017", "KZ-FIRE-099", "KZ-MGN-004", "bSI-PJS999", "bSI-SPS004", "bSI-GEM999"],
)
def test_unknown_id_in_known_family_returns_none(rule_id: str) -> None:
    assert lookup(rule_id) is None


def _revit(rule_id: str) -> str:
    return " ".join(lookup(rule_id).revit)


@pytest.mark.parametrize("rule_id", ["bSI-PJS001", "bSI-PJS002", "bSI-PJS003", "bSI-PJS101"])
def test_project_rules_never_ask_to_recreate_elements(rule_id: str) -> None:
    assert _data()["steps"]["unique_guid"]["en"] not in _revit(rule_id)


def test_distinct_rules_get_distinct_fixes() -> None:
    for family in (("PJS001", "PJS002", "PJS003", "PJS101"), ("SPS001", "SPS002", "SPS003", "SPS005",
                                                              "SPS007", "SPS008")):  # fmt: skip
        assert len({_revit(f"bSI-{n}") for n in family}) == len(family)
    assert _revit("KZ-MGN-002") != _revit("KZ-MGN-003")


def test_4x3_view_rules_keep_the_view() -> None:
    for rule_id in ("bSI-IFC430", "bSI-IFC431"):
        assert "Coordination View 2.0" not in _revit(rule_id) and "4X3" in _revit(rule_id)


def test_door_flags_are_not_interchangeable() -> None:
    assert "HandicapAccessible" not in _revit("KZ-FIRE-001")
    assert "FireExit" not in _revit("KZ-MGN-001")


def test_texts_match_engine_semantics() -> None:
    assert "plane angle" in _revit("KZ-MGN-002") and "3D Axis" in _revit("KZ-MGN-002")
    assert "IfcFacility" in _revit("SPA-001")
    assert "Geographic Reference" in _revit("bSI-GRF001")
    assert "comparison" in _revit("PROP-CONSISTENCY:pack:key")
