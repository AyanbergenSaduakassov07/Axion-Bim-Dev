"""IFC evidence shared by the wave-2 rules."""

from __future__ import annotations

from dataclasses import replace

from ifcopenshell import entity_instance
from ifcopenshell.util.element import get_pset

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import PASS
from axiom.rules.kz_mgn import _width

from .common import (
    Measurement,
    NormRule,
    label_declared,
    labels,
    matches,
    missing,
    normalize,
    note_input,
    register_basis,
)

INPUTS = "Axiom_KzNorm"


def tagged_use(
    element: entity_instance, keywords: dict[str, tuple[str, ...]], *, exclude: tuple[str, ...] = ()
) -> str | None:
    if element.is_a("IfcSpace"):
        names = labels(element)
    else:
        names = tuple(normalize(getattr(element, attr, None)) for attr in ("Name", "LongName"))
    if exclude and matches(names, exclude):
        return None
    found = [use for use, terms in keywords.items() if any(normalize(term) in names for term in terms)]
    return found[0] if len(found) == 1 else None


def declared_length(element: entity_instance, key: str, *sets: str) -> Measurement:
    value, source = _width(element, key, *sets, INPUTS)
    if source == f"{INPUTS}.{key}":
        note_input(key)
    return value, source or f"{INPUTS}.{key}"


def declared_bool(element: entity_instance, key: str, pset: str = INPUTS) -> bool | None:
    value = get_pset(element, pset, key)
    if type(value) is bool:
        if pset == INPUTS:
            note_input(key)
        return value
    return None


def condition(element: entity_instance, key: str, expected: bool = True) -> CheckResult:
    value = declared_bool(element, key)
    source = f"{INPUTS}.{key}"
    if value is None:
        return missing("property:unknown", source)
    if value is expected:
        return PASS
    return CheckResult(
        CheckStatus.FAIL,
        "property:condition",
        f"{source} = {expected}",
        str(value),
        "Заявленное условие не соответствует требованию нормы.",
        {"property_source": source, "measured": value},
    )


def checks(*results: CheckResult) -> CheckResult:
    for status in (CheckStatus.FAIL, CheckStatus.INSUFFICIENT_DATA):
        for result in results:
            if result.status == status:
                return result
    return PASS


def measurement_missing(measurement: Measurement) -> CheckResult:
    return missing("measurement:unknown", measurement[1])


def table_id(norm: NormRule, table: int) -> NormRule:
    # Keep the printed Cyrillic citation while following the wave-1 table ID convention.
    prefix = f"KZ-NORM-{norm.meta.source.reference.split()[-1]}"
    meta = replace(norm.meta, id=f"{prefix}-table-{table}")
    return norm._replace(
        meta=meta, check=label_declared(norm.check, register_basis(meta.id), norm.meta.required_inputs)
    )
