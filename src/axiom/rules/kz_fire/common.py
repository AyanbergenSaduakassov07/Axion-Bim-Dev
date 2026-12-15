from __future__ import annotations

import logging
import math
import re

import ifcopenshell
from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_parent, get_pset
from ifcopenshell.util.unit import get_project_unit

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.engine import CheckResult, RuleMeta, Scope
from axiom.rules.kz_mgn import _greater as _greater  # noqa: PLC0414 - re-exported for fire checks
from axiom.rules.kz_mgn import _scaled, _width
from axiom.rules.provenance import RuleSource

log = logging.getLogger("axiom.rules.kz_fire")

STANDARD = "СП РК 2.02-101-2022"
SOURCE_URL = "https://new-shop.ksm.kz/media/egfntd/ntdgo/C%D0%9F_%D0%A0%D0%9A_2.02-101.pdf"
SPACE_OCCUPANCY_PSET = "Pset_SpaceOccupancyRequirements"
FUNCTIONAL_CLASS_PROPERTY = "Pset_BuildingCommon.OccupancyType"
FUNCTIONAL_CLASS_PATTERN = re.compile(r"[ФF]\s*(\d)\.(\d)", re.IGNORECASE)
PASS = CheckResult(CheckStatus.PASS)
NOT_APPLICABLE = CheckResult(CheckStatus.NOT_APPLICABLE)


def _result(
    status: CheckStatus,
    clause: str,
    key: str,
    expected: str,
    message: str,
    *,
    actual: str | None = None,
    source: str = "",
    missing_inputs: tuple[str, ...] = (),
) -> CheckResult:
    evidence = {
        "clause": clause,
        **({"measurement_source": source} if source else {}),
        **({"missing_inputs": list(missing_inputs)} if missing_inputs else {}),
    }
    return CheckResult(status, key, expected, actual, f"{STANDARD} §{clause}. {message}", evidence)


def _length(
    element: entity_instance, attribute: str, *fallback_sets: str, quantity: str = ""
) -> tuple[float | None, str]:
    """An IFC attribute in project units, else the property `quantity` (default: same name), own unit."""
    unit = get_project_unit(element.file, "LENGTHUNIT", use_cache=True)
    value = _scaled(getattr(element, attribute, None), unit, "LENGTHUNIT")
    if value is not None and value > 0:
        return value, f"{element.is_a()}.{attribute}"
    return _width(element, quantity or attribute, *fallback_sets)


def _space_occupancies(spaces: set[entity_instance]) -> dict[entity_instance, int | float]:
    occupancies: dict[entity_instance, int | float] = {}
    for space in spaces:
        count = get_pset(space, SPACE_OCCUPANCY_PSET, "OccupancyNumber")
        if type(count) in (int, float) and math.isfinite(count) and count >= 0:
            occupancies[space] = count
    return occupancies


def _containing_building(element: entity_instance) -> entity_instance | None:
    seen: set[entity_instance] = set()
    parent: entity_instance | None = element
    while parent is not None and parent not in seen:
        if parent.is_a("IfcBuilding"):
            return parent
        seen.add(parent)
        parent = get_parent(parent)
    return None


_BuildingFireData = dict[entity_instance, tuple[tuple[str, ...], int | None]]


def _building_fire_data(model: ifcopenshell.file) -> _BuildingFireData:
    data: _BuildingFireData = {}
    pset, prop = FUNCTIONAL_CLASS_PROPERTY.split(".")
    for building in model.by_type("IfcBuilding"):
        occupancy = get_pset(building, pset, prop)
        if isinstance(occupancy, str):
            classes = tuple(
                sorted({f"Ф{major}.{minor}" for major, minor in FUNCTIONAL_CLASS_PATTERN.findall(occupancy)})
            )
            if classes:
                data[building] = classes, 0

    schools = {building for building, (classes, _) in data.items() if "Ф4.1" in classes}
    if schools:
        unit = get_project_unit(model, "LENGTHUNIT", use_cache=True) if model.by_type("IfcProject") else None
        for storey in model.by_type("IfcBuildingStorey"):
            building = _containing_building(storey)
            if building is not None and building in schools:
                classes, count = data[building]
                if count is not None:
                    elevation = _scaled(storey.Elevation, unit, "LENGTHUNIT")
                    data[building] = classes, None if elevation is None else count + (elevation >= 0)
    return data


def _meta(id: str, name: str, clause: str, applies_to: tuple[str, ...], inputs: tuple[str, ...]) -> RuleMeta:
    return RuleMeta(
        id,
        "1",
        name,
        Category.GEOMETRY,
        Severity.MEDIUM,
        Category.GEOMETRY,
        Scope.ELEMENT,
        applies_to,
        f"Advisory dimensional check against {STANDARD} §{clause}.",
        RuleSource(
            kind="project_rule",
            reference=STANDARD,
            edition="2022",
            clause=clause,
            uri=SOURCE_URL,
            review="draft",
        ),
        inputs,
    )
