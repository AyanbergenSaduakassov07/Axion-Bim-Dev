"""Wave 12: declared property limits for doors, ramps, preschool rooms and smoke-free stairwells."""

from __future__ import annotations

from ifcopenshell import entity_instance

from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, _greater

from .common import ACCESS_STANDARD, PRESCHOOL_STANDARD, NormRule, dimension, missing, rule
from .geometry6 import _condition
from .geometry10 import _flagged, _number
from .geometry11 import EVAC_TYPES, PUBLIC_AND_MULTI
from .geometry12 import FIRE_STANDARD
from .measure import INPUTS, checks, declared_bool, declared_length, measurement_missing
from .residential import STANDARD as RESIDENTIAL_STANDARD

SMOKE_FREE_HEIGHT = 28  # м, СН РК 3.02-07-2014 5.4.3.9


def _swing(door: entity_instance) -> CheckResult:
    occupants, _ = _number(door, "SimultaneousOccupants")
    storage, _ = _number(door, "StorageRoomArea")
    # an exemption is claimed by declaring it; an undeclared one does not apply
    exempt = (
        any(declared_bool(door, key) for key in ("SanitaryRoom", "OpensToType3StairLanding", "FireClassF13"))
        or (occupants is not None and not _greater(occupants, 15))
        or (storage is not None and not _greater(storage, 200))
    )
    if exempt:
        return NOT_APPLICABLE
    return _condition(door, "OpensInEgressDirection")


def _preschool_daylight(space: entity_instance) -> CheckResult:
    ratio = dimension(_number(space, "DaylightNonUniformity"), ": 1", maximum=5)
    group = declared_bool(space, "GroupRoom")
    if group is None:
        return checks(ratio, missing("property:unknown", f"{INPUTS}.GroupRoom"))
    if not group:
        return ratio
    return checks(ratio, dimension(_number(space, "OpenableWindowPercent"), "%", minimum=50))


def _ramp_fire(ramp: entity_instance) -> CheckResult:
    return checks(
        _condition(ramp, "StructureNonCombustible"),
        dimension(_number(ramp, "StructureREIMinutes"), "мин", minimum=60),
        dimension(_number(ramp, "EnclosureRMinutes"), "мин", minimum=120),
    )


def _smoke_free(space: entity_instance) -> CheckResult:
    height = declared_length(space, "BuildingHeight")
    results = []
    if height[0] is None:
        results.append(measurement_missing(height))
    elif not _greater(SMOKE_FREE_HEIGHT, height[0]):
        results.append(_condition(space, "SmokeFree"))
    smoke_free = declared_bool(space, "SmokeFree")
    if smoke_free is None:
        results.append(missing("property:unknown", f"{INPUTS}.SmokeFree"))
    elif smoke_free:
        results += [
            _condition(space, "EntranceViaLiftHall", expected=False),
            _condition(space, "InInternalCornerOfWall", expected=False),
        ]
    return checks(*results)


RULES: tuple[NormRule, ...] = (
    rule(
        RESIDENTIAL_STANDARD,
        "4.2.22",
        "Направление открывания дверей эвакуационных выходов",
        ("residential",),
        "IfcDoor",
        (
            "EgressExitDoor",
            "OpensInEgressDirection",
            "SanitaryRoom",
            "OpensToType3StairLanding",
            "FireClassF13",
            "SimultaneousOccupants",
            "StorageRoomArea",
        ),
        _flagged("EgressExitDoor", _swing),
    ),
    rule(
        PRESCHOOL_STANDARD,
        "4.4.4.19",
        "Неравномерность освещения и проветриваемые проемы групповых",
        ("preschool",),
        "IfcSpace",
        ("PreschoolMainRoom", "DaylightNonUniformity", "GroupRoom", "OpenableWindowPercent"),
        _flagged("PreschoolMainRoom", _preschool_daylight),
    ),
    rule(
        ACCESS_STANDARD,
        "4.3.2.23",
        "Огнестойкость и горючесть конструкций пандусов",
        EVAC_TYPES,
        "IfcRamp",
        ("AccessibleRamp", "StructureNonCombustible", "StructureREIMinutes", "EnclosureRMinutes"),
        _flagged("AccessibleRamp", _ramp_fire),
    ),
    rule(
        FIRE_STANDARD,
        "5.4.3.9",
        "Незадымляемые лестничные клетки в зданиях высотой 28 м и более",
        PUBLIC_AND_MULTI,
        "IfcSpace",
        (
            "StairwellSmokeScope",
            "BuildingHeight",
            "SmokeFree",
            "EntranceViaLiftHall",
            "InInternalCornerOfWall",
        ),
        _flagged("StairwellSmokeScope", _smoke_free),
    ),
)
