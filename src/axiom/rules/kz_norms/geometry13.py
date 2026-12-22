"""Wave 13: declared-condition checks for routes, stairwells, corridors and shared buildings."""

from __future__ import annotations

from collections.abc import Callable

from ifcopenshell import entity_instance

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS, _greater

from .common import HEALTHCARE_STANDARD, PRESCHOOL_STANDARD, NormRule, missing, rule
from .geometry6 import _condition
from .geometry10 import _flagged
from .geometry11 import EVAC_STANDARD, EVAC_TYPES, PUBLIC_AND_MULTI
from .geometry12 import FIRE_STANDARD, _all
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .properties9 import SCHOOL_STANDARD

HOSPITAL_STANDARD = ("СН РК 3.02-13-2014", "Астана 2026, официальное издание")
HOUSING_STANDARD = ("СН РК 3.02-01-2023", "Астана 2026, официальное издание")
STAIRWELL_HEIGHT = 28  # м, СН РК 2.02-01-2023 5.3.22 and 5.3.23 («более 28 м»)
FIRE_DOOR_HEIGHT = 50  # м, СН РК 2.02-01-2023 5.3.54 («более 50 м»)


def _any(*keys: str) -> Callable[[entity_instance], CheckResult]:
    """At least one declared alternative must hold; a gap in one hides a possible pass there."""

    def check(element: entity_instance) -> CheckResult:
        options = tuple(_condition(element, key) for key in keys)
        if any(option is PASS for option in options):
            return PASS
        return next((o for o in options if o.status is CheckStatus.INSUFFICIENT_DATA), options[0])

    return check


def _above(key: str, limit: float, then: str) -> Callable[[entity_instance], CheckResult]:
    """`then` must hold only when the declared `key` height is above `limit`."""

    def check(element: entity_instance) -> CheckResult:
        height = declared_length(element, key)
        if height[0] is None:
            return measurement_missing(height)
        return _condition(element, then) if _greater(height[0], limit) else PASS

    return check


def _book_storage(space: entity_instance) -> CheckResult:
    results = [_condition(space, "CompartmentDoorsFireRated")]
    rare = declared_bool(space, "RareEditionStorage")
    if rare is None:
        results.append(missing("property:unknown", f"{INPUTS}.RareEditionStorage"))
    elif rare:
        results.append(_condition(space, "SeparatedByFireWalls"))
    return checks(*results)


RULES: tuple[NormRule, ...] = (
    rule(
        SCHOOL_STANDARD,
        "5.3.10",
        "Дополнительный выход из мастерских по обработке древесины",
        ("school",),
        "IfcSpace",
        ("WoodworkShop", "ExitOutsideViaVestibule", "ExitViaCorridorWithoutClassExits"),
        _flagged("WoodworkShop", _any("ExitOutsideViaVestibule", "ExitViaCorridorWithoutClassExits")),
    ),
    rule(
        SCHOOL_STANDARD,
        "5.4.3.12",
        "Вход в спортивный зал без прохода через учебные секции",
        ("school",),
        "IfcSpace",
        ("SchoolSportsHall", "PassageThroughTeachingSections", "EntranceFromChangingOrSeparateCorridor"),
        _flagged(
            "SchoolSportsHall",
            lambda s: checks(
                _condition(s, "PassageThroughTeachingSections", expected=False),
                _condition(s, "EntranceFromChangingOrSeparateCorridor"),
            ),
        ),
    ),
    rule(
        SCHOOL_STANDARD,
        "5.6.3.5",
        "Ряды светильников учебных помещений и раздельное включение",
        ("school",),
        "IfcSpace",
        ("TeachingRoomLighting", "LuminaireRowsParallelToWindowWall", "RowWiseSwitching"),
        _flagged(
            "TeachingRoomLighting",
            _all(("LuminaireRowsParallelToWindowWall", True), ("RowWiseSwitching", True)),
        ),
    ),
    rule(
        HEALTHCARE_STANDARD,
        "4.3.2.13",
        "Естественное освещение коридоров палатных секций",
        ("healthcare",),
        "IfcSpace",
        ("WardSectionCorridor", "LitViaEndWindowsOrLightPockets"),
        _flagged("WardSectionCorridor", _all(("LitViaEndWindowsOrLightPockets", True))),
    ),
    rule(
        HOSPITAL_STANDARD,
        "5.7.4",
        "Пандусы для больных, передвигающихся на колясках",
        ("healthcare",),
        "IfcBuilding",
        ("WheelchairPatients", "HasWheelchairRamps"),
        _flagged("WheelchairPatients", _all(("HasWheelchairRamps", True))),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.3.4",
        "Деление коридоров между лестничными клетками самозакрывающимися дверями",
        ("preschool",),
        "IfcSpace",
        (
            "StairConnectingCorridor",
            "DividedBySelfClosingDoors",
            "DoorsHaveSealedClosures",
            "GroupCellsExitToDifferentSections",
        ),
        _flagged(
            "StairConnectingCorridor",
            _all(
                ("DividedBySelfClosingDoors", True),
                ("DoorsHaveSealedClosures", True),
                ("GroupCellsExitToDifferentSections", True),
            ),
        ),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.3.10",
        "Перегородки I типа и перекрытия III типа при встраивании и блокировке ОДВО",
        ("preschool",),
        "IfcSpace",
        ("PreschoolBuiltIn", "SeparatedByFirePartitionType1", "SeparatedByFloorType3"),
        _flagged(
            "PreschoolBuiltIn",
            _all(("SeparatedByFirePartitionType1", True), ("SeparatedByFloorType3", True)),
        ),
    ),
    rule(
        HOUSING_STANDARD,
        "5.2.14",
        "Входы помещений общественного назначения изолированы от жилой части",
        ("residential",),
        "IfcSpace",
        ("PublicRoomInResidential", "EntrancesIsolatedFromResidential"),
        _flagged("PublicRoomInResidential", _all(("EntrancesIsolatedFromResidential", True))),
    ),
    rule(
        FIRE_STANDARD,
        "5.3.1.30",
        "Противопожарные двери отсеков хранилищ и отделение хранилищ редких изданий",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        ("StorageCompartment", "CompartmentDoorsFireRated", "RareEditionStorage", "SeparatedByFireWalls"),
        _flagged("StorageCompartment", _book_storage),
    ),
    rule(
        EVAC_STANDARD,
        "5.2.8",
        "Запрещенное оборудование, трубопроводы и шкафы в коридорах",
        EVAC_TYPES,
        "IfcSpace",
        (
            "EvacuationCorridor",
            "HasObstructingEquipmentBelow2m",
            "HasGasOrFlammableLiquidPipes",
            "HasProhibitedBuiltInCabinets",
        ),
        _flagged(
            "EvacuationCorridor",
            _all(
                ("HasObstructingEquipmentBelow2m", False),
                ("HasGasOrFlammableLiquidPipes", False),
                ("HasProhibitedBuiltInCabinets", False),
            ),
        ),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.35",
        "Запрещенные установки и выходы грузовых лифтов в лестничных клетках",
        EVAC_TYPES,
        "IfcSpace",
        (
            "StairwellContentsScope",
            "HasGasOrFlammableLiquidPipes",
            "HasProhibitedBuiltInCabinets",
            "HasExposedLightingCables",
            "HasFreightLiftExit",
        ),
        _flagged(
            "StairwellContentsScope",
            _all(
                ("HasGasOrFlammableLiquidPipes", False),
                ("HasProhibitedBuiltInCabinets", False),
                ("HasExposedLightingCables", False),
                ("HasFreightLiftExit", False),
            ),
        ),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.6",
        "Эвакуационные пути через лифтовые шахты и эскалаторы",
        EVAC_TYPES,
        "IfcSpace",
        ("EvacuationRouteSpace", "RouteThroughLiftShaftOrEscalator"),
        _flagged("EvacuationRouteSpace", _all(("RouteThroughLiftShaftOrEscalator", False))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.11",
        "Стены и перегородки эвакуационных путей от пола до перекрытия",
        EVAC_TYPES,
        "IfcSpace",
        ("CommonEvacuationSpace", "WallsFloorToSlab"),
        _flagged("CommonEvacuationSpace", _all(("WallsFloorToSlab", True))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.12",
        "Примыкание перегородок путей эвакуации к глухим участкам наружных стен",
        EVAC_TYPES,
        "IfcSpace",
        ("RouteSeparationWalls", "PartitionsAbutSolidExteriorWall"),
        _flagged("RouteSeparationWalls", _all(("PartitionsAbutSolidExteriorWall", True))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.13",
        "Открытые проемы в стенах, отделяющих участки путей эвакуации",
        EVAC_TYPES,
        "IfcSpace",
        ("RouteSeparationWalls", "HasUnfilledOpenings"),
        _flagged("RouteSeparationWalls", _all(("HasUnfilledOpenings", False))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.39",
        "Оборудование в лестничных клетках не препятствует эвакуации",
        EVAC_TYPES,
        "IfcSpace",
        ("StairwellEquipmentScope", "EquipmentObstructsEvacuation"),
        _flagged("StairwellEquipmentScope", _all(("EquipmentObstructsEvacuation", False))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.21",
        "Единственная лестничная клетка здания Ф5 категорий А и Б",
        EVAC_TYPES,
        "IfcSpace",
        ("SingleStairF5CategoryAB", "SmokeFree"),
        _flagged("SingleStairF5CategoryAB", _all(("SmokeFree", True))),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.22",
        "Незадымляемые лестничные клетки в зданиях высотой более 28 м",
        EVAC_TYPES,
        "IfcSpace",
        ("StairwellSmokeFreeScope", "BuildingHeight", "SmokeFreeTypeH1"),
        _flagged("StairwellSmokeFreeScope", _above("BuildingHeight", STAIRWELL_HEIGHT, "SmokeFreeTypeH1")),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.23",
        "Единственная лестничная клетка здания Ф5 категорий В1-В4, Г, Д высотой более 28 м",
        EVAC_TYPES,
        "IfcSpace",
        ("SingleStairF5Other", "BuildingHeight", "SmokeFreeTypeH1"),
        _flagged("SingleStairF5Other", _above("BuildingHeight", STAIRWELL_HEIGHT, "SmokeFreeTypeH1")),
    ),
    rule(
        EVAC_STANDARD,
        "5.3.54",
        "Противопожарные двери в зданиях высотой более 50 м",
        EVAC_TYPES,
        "IfcDoor",
        ("TallBuildingEvacuationDoor", "BuildingHeight", "IsFireDoor"),
        _flagged("TallBuildingEvacuationDoor", _above("BuildingHeight", FIRE_DOOR_HEIGHT, "IsFireDoor")),
    ),
)


def rules_for(model: object = None, graph: object = None) -> tuple[NormRule, ...]:
    """Same entry point as the graph-based waves; these rules need no space graph."""
    return RULES


__all__ = ["RULES", "rules_for"]
