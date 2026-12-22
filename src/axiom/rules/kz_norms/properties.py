"""Register checks based on explicitly declared IFC Boolean properties.

Applicability properties describe the modeled element and its relationships.
The checks evaluate the declarations recorded in IFC.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from ifcopenshell import entity_instance

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS
from axiom.rules.kz_fire.exits import _door_exit_role
from axiom.rules.kz_mgn import DOOR_PSET

from .common import PUBLIC_TYPES, NormRule, missing, rule
from .doors import FIRE_STANDARD
from .measure import INPUTS, declared_bool

SCHOOL_STANDARD = ("СН РК 3.02-11-2011", "Астана 2024, официальное издание")
WATER_STANDARD = ("СП РК 4.01-101-2012", "Астана 2025, официальное издание")
SCHOOL = ("school",)
ALL_USES = (*PUBLIC_TYPES, "residential")
FIRE_EXIT = f"{DOOR_PSET}.FireExit"
SELF_CLOSING = f"{DOOR_PSET}.SelfClosing"


def _properties(values: dict[str, bool]) -> dict[str, bool]:
    return {key if "." in key else f"{INPUTS}.{key}": value for key, value in values.items()}


def _value(element: entity_instance, name: str) -> bool | None:
    pset, key = name.split(".", 1)
    declared = declared_bool(element, key, pset)
    if declared is None and name == FIRE_EXIT and _door_exit_role(element) != "unknown":
        return True  # positive evidence only: external boundary or stair, never inferred "internal"
    return declared


DECLARED_BASIS = (
    "заявлено автором модели (флаг Axiom_KzNorm); независимо не проверено "
    "(declared by the model author (Axiom_KzNorm flag); not independently verified)"
)


def _missing_properties(names: list[str]) -> CheckResult:
    return replace(
        missing("property:unknown", ", ".join(names)),
        evidence={"missing_inputs": names},
    )


def _property_rule(
    standard: tuple[str, str],
    clause: str,
    name: str,
    uses: tuple[str, ...],
    ifc_class: str,
    *,
    when: dict[str, bool],
    require: dict[str, bool],
) -> NormRule:
    scope, requirements = _properties(when), _properties(require)

    def check(element: entity_instance) -> CheckResult:
        applicability = {key: _value(element, key) for key in scope}
        if any(value is not None and value is not scope[key] for key, value in applicability.items()):
            return NOT_APPLICABLE
        if unknown := [key for key, value in applicability.items() if value is None]:
            return _missing_properties(unknown)

        declared = {key: _value(element, key) for key in requirements}
        if unknown := [key for key, value in declared.items() if value is None]:
            return _missing_properties(unknown)
        mismatches = [key for key, value in declared.items() if value is not requirements[key]]
        if not mismatches:
            return replace(PASS, evidence={"basis": DECLARED_BASIS, "declared_properties": declared})

        def describe(values: Mapping[str, bool | None]) -> str:
            return ", ".join(f"{key} = {'да' if values[key] else 'нет'}" for key in mismatches)

        return CheckResult(
            CheckStatus.FAIL,
            "property:requirement",
            expected=describe(requirements),
            actual=describe(declared),
            message="Указанные в модели свойства не соответствуют требованиям пункта.",
            evidence={"declared_properties": declared},
        )

    return rule(standard, clause, name, uses, ifc_class, (*scope, *requirements), check)


RULES = (
    _property_rule(
        SCHOOL_STANDARD,
        "5.3.4",
        "Обозначение эвакуационного выхода",
        SCHOOL,
        "IfcDoor",
        when={FIRE_EXIT: True},
        require={"HasVisibleExitSign": True},
    ),
    _property_rule(
        SCHOOL_STANDARD,
        "5.3.6",
        "Дымоудаление из гардеробных",
        SCHOOL,
        "IfcSpace",
        when={"Cloakroom": True},
        require={"HasSmokeExtraction": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.14",
        "Открытое положение раздвижных перегородок на путях эвакуации",
        ALL_USES,
        "IfcWall",
        when={"SlidingEgressPartition": True},
        require={"NormallyOpen": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.15",
        "Приводы, открывание при препятствии и дверь раздвижной перегородки",
        ALL_USES,
        "IfcWall",
        when={"SlidingEgressPartition": True},
        require={
            "HasManualClosingDrive": True,
            "HasFireSignalClosingDrive": True,
            "HasCentralPanelClosingDrive": True,
            "ReopensOnObstructionDuringRemoteOrAutomaticClosing": True,
            "HasSealedSelfClosingDoor": True,
        },
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.18",
        "Негорючие материалы лестницы 3-го типа",
        ALL_USES,
        "IfcStair",
        when={"Type3Stair": True},
        require={"NonCombustibleMaterials": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.26",
        "Нескользкое напольное покрытие на пути эвакуации",
        ALL_USES,
        "IfcCovering",
        when={"EgressFloorFinish": True},
        require={"SlipResistant": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.38",
        "Противодымная защита лестничных клеток Н2 и Н3",
        ALL_USES,
        "IfcSpace",
        when={"N2OrN3Stairwell": True},
        require={"HasSmokeControl": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.40",
        "Неоткрывающиеся окна лестничных клеток Н2",
        ALL_USES,
        "IfcWindow",
        when={"ServesN2Stairwell": True},
        require={"Openable": False},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.45",
        "Ручное открывание эвакуационного выхода изнутри без ключа",
        ALL_USES,
        "IfcDoor",
        when={FIRE_EXIT: True},
        require={"ManualInsideReleaseWithoutKeyOrElectricDevice": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.47",
        "Самозакрывание и уплотнения на эвакуационных выходах из помещений с противодымной защитой",
        ALL_USES,
        "IfcDoor",
        when={FIRE_EXIT: True, "ServesForcedSmokeProtectionRoom": True},
        require={SELF_CLOSING: True, "HasSmokeSeals": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.48",
        "Автоматическое закрывание при пожаре дверей, эксплуатируемых открытыми",
        ALL_USES,
        "IfcDoor",
        when={"ServesForcedSmokeProtectionRoom": True, "NormallyOpen": True},
        require={"AutomaticallyClosesOnFire": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.50",
        "Запор «антипаника» на запираемой двери пути эвакуации",
        ALL_USES,
        "IfcDoor",
        when={"OnEgressRoute": True, "LockedInUse": True},
        require={"HasPanicRelease": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.52",
        "Закрывание при пожаре и уплотнения дверей помещений с противодымной защитой",
        ALL_USES,
        "IfcDoor",
        when={"ServesForcedSmokeProtectionRoom": True},
        require={"AutomaticallyClosesOnFire": True, "HasSmokeSeals": True},
    ),
    _property_rule(
        FIRE_STANDARD,
        "5.3.53",
        "Негорючие материалы дверей тамбуров-шлюзов",
        ALL_USES,
        "IfcDoor",
        when={"ServesAirlockVestibule": True},
        require={"NonCombustibleMaterials": True},
    ),
    _property_rule(
        WATER_STANDARD,
        "4.1.7",
        "Изоляция трубопроводов от конденсации влаги",
        ALL_USES,
        "IfcPipeSegment",
        # The register lists ducts, shafts, cabins, tunnels and high-humidity rooms.
        when={"InCondensationProtectionLocation": True, "FireRiser": False},
        require={"HasCondensationInsulation": True},
    ),
)
