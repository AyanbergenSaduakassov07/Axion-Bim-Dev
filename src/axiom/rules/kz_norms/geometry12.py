"""Wave 12: declared site, storey, stairwell and sloped-room limits (Axiom_KzNorm.* inputs)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_parent, get_parts

from axiom.findings import CheckStatus
from axiom.rules.engine import REPORTED, CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS, _greater

from .common import HEALTHCARE_STANDARD, PRESCHOOL_STANDARD, NormRule, dimension, rule, undecided
from .geometry6 import _condition
from .geometry10 import _count, _flagged, _len, _number
from .geometry11 import EVAC_STANDARD, EVAC_TYPES, PUBLIC_AND_MULTI
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .residential import STANDARD as RESIDENTIAL_STANDARD

FIRE_STANDARD = ("СН РК 3.02-07-2014", "Астана 2026, официальное издание")
PEDESTRIAN_STANDARD = ("СП РК 3.06-101-2012", "Нұр-Сұлтан 2019, официальное издание")
PRESCHOOL_SITE_AREA = 2.2  # га, СП РК 3.02-110-2012 4.2.3
PATH_STEP = 0.02  # м, СП РК 3.06-101-2012 4.3.1.11
AREA_LIMIT = 500  # м², СП РК 3.02-101-2012 4.2.25 and 4.2.26


def _site_of(building: entity_instance) -> entity_instance | None:
    parent = get_parent(building)
    while parent is not None and not parent.is_a("IfcSite"):
        parent = get_parent(parent)
    return parent


def site_representatives(
    buildings: tuple[entity_instance, ...], uses: dict[entity_instance, dict], rule: NormRule
) -> tuple[entity_instance, ...]:
    """Buildings to judge: one per IfcSite when the site declares the flag, else every declaring one.

    Site-less buildings form one group. A group where nothing declares the flag keeps one building
    (use matches the rule, then lowest id) so the gap is reported once.
    When the site declares the flag, its value supersedes building-level ones; `_on_site` warns on conflict.
    """
    groups: dict[entity_instance | None, list[entity_instance]] = {}
    for building in sorted(buildings, key=lambda item: item.id()):
        groups.setdefault(_site_of(building), []).append(building)
    flag = rule.check.flag  # type: ignore[attr-defined]

    def rank(building: entity_instance) -> int:
        matches = uses.get(building, {}).get("building_use") in rule.object_types
        return 2 * matches + (declared_bool(building, flag) is not None)

    chosen: list[entity_instance] = []
    for site, group in groups.items():
        declaring = [b for b in group if declared_bool(b, flag) is not None]
        if site is not None and declared_bool(site, flag) is not None or not declaring:
            chosen.append(max(group, key=rank))  # max keeps the first of equals
        else:
            chosen.extend(declaring)
    return tuple(chosen)


def _outcome(result: CheckResult) -> tuple[CheckStatus, str | None]:
    return result.status, result.actual


def _on_site(
    flag: str, check: Callable[[entity_instance], CheckResult]
) -> Callable[[entity_instance], CheckResult]:
    """Read the declarations from the IfcSite when it declares the flag, else from the building."""

    def run(building: entity_instance) -> CheckResult:
        site = _site_of(building)
        holder = site if site is not None and declared_bool(site, flag) is not None else building
        result = _flagged(flag, check)(holder)
        if holder is site:
            judged = _flagged(flag, check)
            conflicts = [
                other.GlobalId
                for other in get_parts(site)
                if other.is_a("IfcBuilding")
                and declared_bool(other, flag) is not None
                and (own := judged(other)).status is not CheckStatus.INSUFFICIENT_DATA  # scope flag only
                and _outcome(own) != _outcome(result)
            ]
            if conflicts:
                note = (
                    "building-level declaration conflicts with the site-level one; "
                    f"site-level value used ({result.status.value})"
                )
                if result.status not in REPORTED:  # a pass would hide the conflict
                    result = replace(
                        result, status=CheckStatus.WARNING, issue_key="site:conflict", message=note
                    )
                result = replace(
                    result, evidence={**result.evidence, "note": note, "conflicting_buildings": conflicts}
                )
        return result

    run.flag = flag  # type: ignore[attr-defined]
    return run


def _all(*items: tuple[str, bool]) -> Callable[[entity_instance], CheckResult]:
    """Every declared boolean must have the expected value."""
    return lambda element: checks(*(_condition(element, key, expected) for key, expected in items))


def _fire_road(building: entity_instance) -> CheckResult:
    return checks(
        _condition(building, "RoadsOnBothLongSides"),
        _len(building, "FireRoadMinDistance", minimum=5),
        _len(building, "FireRoadMaxDistance", maximum=8),
    )


def _level_sections(building: entity_instance) -> CheckResult:
    return checks(
        _len(building, "LevelSectionLength", minimum=6),
        _len(building, "LevelSectionInterval", maximum=100),
    )


def _special_school_site(building: entity_instance) -> CheckResult:
    return dimension(_number(building, "SiteAreaHectares"), "га", minimum=PRESCHOOL_SITE_AREA)


def _path_ramp(building: entity_instance) -> CheckResult:
    step = declared_length(building, "PathLevelDifference")
    if step[0] is None:
        return measurement_missing(step)
    return _condition(building, "HasPathRamp") if _greater(step[0], PATH_STEP) else PASS


def _storey_exits(storey: entity_instance) -> CheckResult:
    area = _number(storey, "ApartmentAreaOnStorey")
    if area[0] is None:
        return measurement_missing(area)
    count = _count(storey, "EvacuationExitCount")
    exits = dimension(count, "", minimum=2)
    if not _greater(area[0], AREA_LIMIT):  # one exit is allowed, but flats above 15 m need an emergency exit
        if count[0] == 0:
            return dimension(count, "", minimum=1)
        if exits.status is CheckStatus.PASS:
            return PASS
        return _condition(storey, "EmergencyExitsForApartmentsAbove15m")
    return exits


def _gallery_stairs(storey: entity_instance) -> CheckResult:
    storeys = _number(storey, "BuildingStoreyCount")
    area = _number(storey, "ApartmentAreaOnStorey")
    if storeys[0] is None:
        return measurement_missing(storeys)
    if _greater(storeys[0], 9):
        return NOT_APPLICABLE  # the clause covers buildings up to 9 storeys
    if area[0] is None:
        return measurement_missing(area)
    two_stairs = dimension(_count(storey, "Type1StairExitCount"), "", minimum=2)
    if not _greater(AREA_LIMIT, area[0]) or two_stairs.status is CheckStatus.PASS:
        return two_stairs
    stairs = dimension(_count(storey, "Type1StairExitCount"), "", minimum=1)
    if stairs.status is not CheckStatus.PASS or declared_bool(storey, "EndExitsToType3Stairs") is True:
        return stairs
    # below 500 м² the corridor ends need type-3 stairs; the Table 2 exception is not quoted
    return undecided(
        "выходы в торцах коридора (галереи) на наружные лестницы 3-го типа",
        f"{INPUTS}.EndExitsToType3Stairs = True",
    )


def _sloped_ceiling(space: entity_instance) -> CheckResult:
    # the 1,6 / 1,9 м heights only define which area is usable; the one requirement is the 50 % share
    return dimension(_number(space, "AreaBelow2_5mPercent"), "%", maximum=50)


def _l2_roof_light(space: entity_instance) -> CheckResult:
    options = (_condition(space, "RoofGlazingWithFlightGap"), _condition(space, "FullHeightLightShaft"))
    if any(option is PASS for option in options):
        return PASS
    # a gap in one option hides a possible pass there; only two declared misses fail
    return next((o for o in options if o.status is CheckStatus.INSUFFICIENT_DATA), options[0])


def _below_grade_exit(space: entity_instance) -> CheckResult:
    return checks(
        _condition(space, "SeparateBelowGradeExit"),
        dimension(_number(space, "SeparationHeightStoreys"), "этаж", minimum=1),
        _condition(space, "SolidFirePartitionType1"),
    )


RULES: tuple[NormRule, ...] = (
    rule(
        HEALTHCARE_STANDARD,
        "4.3.1.10",
        "Проезды для пожарных автомобилей у лечебных корпусов",
        ("healthcare",),
        "IfcBuilding",
        ("HealthcareFireRoads", "RoadsOnBothLongSides", "FireRoadMinDistance", "FireRoadMaxDistance"),
        _on_site("HealthcareFireRoads", _fire_road),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.1.25",
        "Горизонтальные участки на путях с уклоном от 3 % до 6 %",
        ("healthcare",),
        "IfcBuilding",
        ("SitePath3To6Percent", "LevelSectionLength", "LevelSectionInterval"),
        _on_site("SitePath3To6Percent", _level_sections),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.2.3",
        "Площадь участка специальной коррекционной образовательной организации",
        ("preschool",),
        "IfcBuilding",
        ("SpecialCorrectionalSite", "SiteAreaHectares"),
        _on_site("SpecialCorrectionalSite", _special_school_site),
    ),
    rule(
        PEDESTRIAN_STANDARD,
        "4.3.1.11",
        "Пандусы на тротуарных дорожках при перепаде более 20 мм",
        EVAC_TYPES,
        "IfcBuilding",
        ("SitePedestrianPath", "PathLevelDifference", "HasPathRamp"),
        _on_site("SitePedestrianPath", _path_ramp),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.25",
        "Число эвакуационных выходов с этажа жилого здания",
        ("residential",),
        "IfcBuildingStorey",
        (
            "ResidentialStoreyExits",
            "ApartmentAreaOnStorey",
            "EvacuationExitCount",
            "EmergencyExitsForApartmentsAbove15m",
        ),
        _flagged("ResidentialStoreyExits", _storey_exits),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.26",
        "Выходы из коридоров (галерей) на лестничные клетки 1-го типа",
        ("residential",),
        "IfcBuildingStorey",
        (
            "GalleryCorridorStorey",
            "BuildingStoreyCount",
            "ApartmentAreaOnStorey",
            "Type1StairExitCount",
            "EndExitsToType3Stairs",
        ),
        _flagged("GalleryCorridorStorey", _gallery_stairs),
    ),
    rule(
        RESIDENTIAL_STANDARD,
        "4.4.4.24",
        "Пригодная высота помещения с наклонным потолком",
        ("residential",),
        "IfcSpace",
        ("SlopedCeilingRoom", "AreaBelow2_5mPercent"),
        _flagged("SlopedCeilingRoom", _sloped_ceiling),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.32",
        "Остекленные проемы лестничных клеток Л1 на каждом этаже",
        EVAC_TYPES,
        "IfcSpace",
        ("StairwellL1", "GlazedOpeningEveryStorey"),
        _flagged("StairwellL1", _all(("GlazedOpeningEveryStorey", True))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.33",
        "Остекленные проемы в покрытии или световая шахта лестничной клетки Л2",
        EVAC_TYPES,
        "IfcSpace",
        ("StairwellL2", "RoofGlazingWithFlightGap", "FullHeightLightShaft"),
        _flagged("StairwellL2", _l2_roof_light),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.19",
        "Площадки лестниц 3-го типа на уровне эвакуационных выходов",
        EVAC_TYPES,
        "IfcStair",
        ("Type3Stair", "LandingAtExitLevels"),
        _flagged("Type3Stair", _all(("LandingAtExitLevels", True))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.17",
        "Лестница из подвального или цокольного этажа и вестибюль со второй лестницей 2-го типа",
        EVAC_TYPES,
        "IfcStair",
        ("BasementStair", "DischargesToType2LinkedVestibule"),
        _flagged("BasementStair", _all(("DischargesToType2LinkedVestibule", False))),
    ),
    rule(
        FIRE_STANDARD,
        "5.3.2.5",
        "Обособленный выход из подвального или цокольного этажа в общей лестничной клетке",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        (
            "SharedBelowAboveStairwell",
            "SeparateBelowGradeExit",
            "SeparationHeightStoreys",
            "SolidFirePartitionType1",
        ),
        _flagged("SharedBelowAboveStairwell", _below_grade_exit),
    ),
)


# rules judged once per site
SITE_RULE_IDS = frozenset(r.meta.id for r in RULES if r.meta.applies_to == ("IfcBuilding",))


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["FIRE_STANDARD", "RULES", "SITE_RULE_IDS", "declared_bool", "rules_for"]
