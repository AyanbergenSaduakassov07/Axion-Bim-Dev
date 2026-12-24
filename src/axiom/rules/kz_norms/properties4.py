"""Fourth wave of advisory checks on declared IFC booleans and lengths."""

from dataclasses import replace

from ifcopenshell import entity_instance

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE

from .common import PRESCHOOL_STANDARD, dimension, label_declared, register_basis
from .doors import FIRE_STANDARD
from .measure import INPUTS, declared_bool, declared_length
from .properties import ALL_USES, SCHOOL, SCHOOL_STANDARD, SELF_CLOSING, _missing_properties, _property_rule

HEALTHCARE_SN = ("СН РК 3.02-13-2014", "Астана 2026, официальное издание")
ROOF_PASSAGE_WIDTH = "RoofEgressPassageWidth"
ROOF_COVERING_WIDTH = "NonCombustibleCoveringWidth"

_ROOF_MATERIAL = _property_rule(
    FIRE_STANDARD,
    "5.3.4",
    "Негорючее покрытие на ширину пути эвакуации по кровле",
    ALL_USES,
    "IfcCovering",
    when={"RoofEgressPathCovering": True, "UnderlyingRoofCoveringCombustible": True},
    require={"Pset_CoveringCommon.Combustible": False},
)


def _roof_egress_covering(element: entity_instance) -> CheckResult:
    material = _ROOF_MATERIAL.check(element)
    if material.status in {CheckStatus.NOT_APPLICABLE, CheckStatus.INSUFFICIENT_DATA}:
        return material

    if material.status == CheckStatus.FAIL:  # a combustible covering fails whatever the widths
        return material
    passage, passage_source = declared_length(element, ROOF_PASSAGE_WIDTH)
    covering, covering_source = declared_length(element, ROOF_COVERING_WIDTH)
    if passage is None or covering is None:
        return _missing_properties(
            [
                source
                for value, source in ((passage, passage_source), (covering, covering_source))
                if value is None
            ]
        )
    result = dimension((covering, covering_source), "м", minimum=passage)
    if result.status == CheckStatus.FAIL:
        return replace(
            result,
            message="Указанная ширина негорючего покрытия меньше ширины эвакуационного прохода.",
            evidence={**result.evidence, "passage_width_source": passage_source},
        )
    return result


_LOBBY_DOOR = _property_rule(
    FIRE_STANDARD,
    "5.3.51",
    "Самозакрывание и уплотнения дверей лестничных клеток и лифтовых холлов",
    ALL_USES,
    "IfcDoor",
    when={"CommonCorridorStairwellOrLiftLobbyDoor": True},
    require={SELF_CLOSING: True, "HasRebateSeals": True},
)


def _flag(name: str) -> str:
    return f"{INPUTS}.{name}"


SCOPE_FLAGS = ("StairwellDoorToCommonCorridor", "PressurisedLiftLobbyDoor")


def _stairwell_or_pressurised_lobby(door: entity_instance) -> CheckResult:
    """The quote's lift-lobby wording is garbled: a FAIL needs a stairwell or pressurised-lobby door."""
    result = _LOBBY_DOOR.check(door)
    if result.status is not CheckStatus.FAIL:
        return result
    flags = [declared_bool(door, flag) for flag in SCOPE_FLAGS]
    if True in flags:
        return result
    if all(flag is False for flag in flags):
        return NOT_APPLICABLE
    return _missing_properties(list(map(_flag, SCOPE_FLAGS)))


RULES = (
    _property_rule(
        SCHOOL_STANDARD,
        "5.4.3.5",
        "Включение учебных помещений в учебные секции",
        SCHOOL,
        "IfcSpace",
        when={"TeachingRoom": True},
        require={"AssignedToTeachingSection": True},
    ),
    _property_rule(
        SCHOOL_STANDARD,
        "5.4.3.14",
        "Обогреваемые тамбуры на входах в здание школы",
        SCHOOL,
        "IfcDoor",
        # shortcut: heated vestibule provision only, add a dimensions check when criteria are established
        when={"BuildingEntranceDoor": True},
        require={"HasHeatedEntranceVestibule": True},
    ),
    _property_rule(
        HEALTHCARE_SN,
        "5.7.7",
        "Свойства покрытия пешеходных дорожек, тротуаров и пандусов",
        ("healthcare",),
        "IfcCovering",
        when={"PedestrianPathSidewalkOrRampFinish": True},
        require={
            "HardSurfaceMaterial": True,
            "EvenSurface": True,
            "RoughSurface": True,
            "HasSurfaceGaps": False,
            "CausesVibrationInUse": False,
            "SlipResistant": True,
        },
    ),
    _property_rule(
        PRESCHOOL_STANDARD,
        "4.3.3",
        "Автоматическая пожарная сигнализация в помещениях ОДВО",
        ("preschool",),
        "IfcSpace",
        # Toilets, showers, laundry, vegetable storage, cold chambers, boiler,
        # pump and ventilation rooms are the listed exceptions.
        when={"ExcludedFromPreschoolFireAlarm": False},
        require={"HasAutomaticFireAlarmCoverage": True},
    ),
    _property_rule(
        PRESCHOOL_STANDARD,
        "4.3.8",
        "Открывание обязательных эвакуационных выходов ОДВО",
        ("preschool",),
        "IfcDoor",
        when={"MandatoryEgressExitDoor": True},
        require={"OpensInEgressDirection": True, "OpensWithoutKeyOrTools": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.2.9",
        "Деление коридоров на секции противопожарными преградами",
        ALL_USES,
        "IfcSpace",
        # The clause text has no length condition (it sits in the companion code), so the
        # designer declares whether this corridor needs sections; no threshold is invented.
        when={"Corridor": True, "CorridorRequiresFireBarrierSections": True},
        require={"SubdividedByFireBarriers": True},
    ),
    _ROOF_MATERIAL._replace(
        meta=replace(
            _ROOF_MATERIAL.meta,
            required_inputs=(
                *_ROOF_MATERIAL.meta.required_inputs,
                f"{INPUTS}.{ROOF_PASSAGE_WIDTH}",
                f"{INPUTS}.{ROOF_COVERING_WIDTH}",
            ),
        ),
        check=label_declared(
            _roof_egress_covering,
            register_basis(_ROOF_MATERIAL.meta.id),
            _ROOF_MATERIAL.meta.required_inputs,
        ),
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.41",
        "Приборы отопления в незадымляемых лестничных клетках",
        ALL_USES,
        "IfcDistributionElement",
        when={"DeviceInSmokeFreeStairwell": True},
        require={"HeatingDevice": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.49",
        "Требования к дверям между пожарными отсеками",
        ALL_USES,
        "IfcDoor",
        when={"BetweenFireCompartments": True},
        require={
            "FireDoor": True,
            SELF_CLOSING: True,
            "HasLock": False,
            "HasRebateSeals": True,
            "OpensTowardNearestExit": True,
        },
    ),
    _LOBBY_DOOR._replace(
        meta=replace(
            _LOBBY_DOOR.meta, required_inputs=(*_LOBBY_DOOR.meta.required_inputs, *map(_flag, SCOPE_FLAGS))
        ),
        check=label_declared(
            _stairwell_or_pressurised_lobby,
            register_basis(_LOBBY_DOOR.meta.id),
            _LOBBY_DOOR.meta.required_inputs,
        ),
    ),
)
