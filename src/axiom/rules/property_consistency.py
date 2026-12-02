"""Advisory property comparisons on IFC pairs defined by a project standards pack."""

from __future__ import annotations

import logging
import math
import operator
from collections import Counter
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

import ifcopenshell
import yaml
from ifcopenshell import entity_instance, ifcopenshell_wrapper
from ifcopenshell.util.element import get_pset
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
    ValidationError,
    field_validator,
)

from axiom.findings import Category, CheckStatus, Severity
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, RuleMeta, Scope, is_subclass
from axiom.rules.provenance import RuleSource

log = logging.getLogger(__name__)

PROPERTY_CONSISTENCY_PREFIX = "PROP-CONSISTENCY:"
CLAUSE = "Annex Б, table Б.1, item 14"
HOSTED = "hosted_opening_filling"
AGGREGATES = "IfcRelAggregates"
CONTAINED = "IfcRelContainedInSpatialStructure"
Relation = Literal["hosted_opening_filling", "IfcRelAggregates", "IfcRelContainedInSpatialStructure"]
_ORDERED = {"left_ge_right": operator.ge, "left_le_right": operator.le}
_RuleKey = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]+$")]


@cache
def _is_object_class(ifc_class: str) -> bool:
    for name in ifcopenshell_wrapper.schema_names():
        if not name.startswith("IFC"):
            continue
        try:
            declaration = ifcopenshell_wrapper.schema_by_name(name).declaration_by_name(ifc_class)
        except RuntimeError:
            continue
        if (
            declaration.as_entity()
            and declaration.name() == ifc_class
            and is_subclass(name, ifc_class, "IfcObjectDefinition")
        ):
            return True
    return False


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ifc_class: str
    property: str

    @field_validator("ifc_class")
    @classmethod
    def _class(cls, value: str) -> str:
        if not _is_object_class(value):
            raise ValueError(f"{value!r} is not a canonical IFC object class")
        return value

    @field_validator("property")
    @classmethod
    def _property(cls, value: str) -> str:
        parts = value.split(".")
        if len(parts) != 2 or any(not part.strip() or part.strip() != part for part in parts):
            raise ValueError("expected pset.property with two nonempty names")
        return value


class ConsistencyRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    relation: Relation
    left: Endpoint
    right: Endpoint
    comparator: Literal["equal", "left_ge_right", "left_le_right"]
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def load_rules(path: Path) -> dict[str, ConsistencyRule]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return (
            RootModel[Annotated[dict[_RuleKey, ConsistencyRule], Field(min_length=1)]]
            .model_validate(data)
            .root
        )
    except (OSError, UnicodeError, yaml.YAMLError, ValidationError) as exc:
        raise ValueError(f"Invalid property consistency config {path}: {exc}") from exc


def _pairs(model: ifcopenshell.file, relation: Relation) -> Iterator[tuple[entity_instance, entity_instance]]:
    if relation == HOSTED:
        for link in model.by_type("IfcRelFillsElement"):
            opening, filling = link.RelatingOpeningElement, link.RelatedBuildingElement
            if opening is not None and filling is not None:
                for void in opening.VoidsElements:
                    if void.RelatingBuildingElement is not None:
                        yield filling, void.RelatingBuildingElement
    elif relation == AGGREGATES:
        for link in model.by_type(AGGREGATES):
            if link.RelatingObject is not None:
                yield from ((link.RelatingObject, child) for child in link.RelatedObjects or ())
    else:
        for link in model.by_type(CONTAINED):
            if link.RelatingStructure is not None:
                yield from ((link.RelatingStructure, child) for child in link.RelatedElements or ())


def _number(value: object) -> bool:
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


def _read(element: entity_instance, endpoint: Endpoint) -> object:
    pset, prop = endpoint.property.split(".")
    value = get_pset(element, pset, prop, psets_only=True)
    if isinstance(value, bool) or _number(value) or (isinstance(value, str) and value.strip()):
        return value
    return None


def _check_pair(left: entity_instance, right: entity_instance, spec: ConsistencyRule) -> CheckResult:
    lhs, rhs = _read(left, spec.left), _read(right, spec.right)
    right_id = right.GlobalId
    key = f"pair:{right_id or right.id()}"
    expected = f"{spec.left.property} {spec.comparator} {spec.right.property}"
    evidence = {
        "relation": spec.relation,
        "right_global_id": right_id,
        "right_step_id": right.id(),
        "left_property": spec.left.property,
        "right_property": spec.right.property,
        "left_value": lhs,
        "right_value": rhs,
    }
    missing = [name for name, value in (("left", lhs), ("right", rhs)) if value is None]
    if missing:
        return CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            key,
            expected,
            message="Pair needs both scalar property values",
            evidence={
                **evidence,
                "missing_inputs": [f"{side}.{getattr(spec, side).property}" for side in missing],
            },
        )
    numbers = _number(lhs) and _number(rhs)
    if spec.comparator == "equal":
        passed = (numbers or type(lhs) is type(rhs)) and lhs == rhs
    elif numbers:
        passed = _ORDERED[spec.comparator](lhs, rhs)
    else:
        return CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            key,
            expected,
            message="Ordered comparison needs two numbers",
            evidence=evidence,
        )
    status = CheckStatus.PASS if passed else CheckStatus.FAIL
    return CheckResult(
        status,
        key,
        expected,
        f"{lhs!r} vs {rhs!r}",
        "Related properties differ from the project comparison",
        evidence,
    )


def _compare(
    model: ifcopenshell.file | None, spec: ConsistencyRule
) -> Iterator[tuple[entity_instance | None, CheckResult]]:
    if model is None:
        yield None, CheckResult(CheckStatus.NOT_EVALUATED, "ifc:missing", message="IFC file is unavailable")
        return
    seen: set[tuple[int, int]] = set()
    for left, right in _pairs(model, spec.relation):
        pair = (left.id(), right.id())
        if pair in seen or not left.is_a(spec.left.ifc_class) or not right.is_a(spec.right.ifc_class):
            continue
        seen.add(pair)
        try:
            result = _check_pair(left, right, spec)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            log.warning("property consistency could not read pair #%s and #%s: %s", *pair, exc)
            result = CheckResult(CheckStatus.ERROR, f"pair:{right.GlobalId or right.id()}", message=str(exc))
        yield left, result
    if not seen:
        yield None, CheckResult(CheckStatus.NOT_APPLICABLE, "population:empty")


def _meta(pack_id: str, pack_ref: str, key: str, spec: ConsistencyRule) -> RuleMeta:
    return RuleMeta(
        id=f"{PROPERTY_CONSISTENCY_PREFIX}{pack_id}:{key}",
        version="1",
        name="Related objects have consistent properties",
        category=Category.INFORMATION,
        severity=Severity.LOW,
        dimension="model_consistency",
        scope=Scope.MODEL,
        applies_to=(),
        description=(
            f"{spec.relation}: {spec.left.ifc_class} {spec.left.property} "
            f"{spec.comparator} {spec.right.ifc_class} {spec.right.property}"
        ),
        source=RuleSource(
            kind="project_rule",
            reference=f"{pack_ref} | СП РК 1.02-117-2018 | {spec.source}",
            edition="2018",
            clause=CLAUSE,
        ),
        required_inputs=(spec.left.property, spec.right.property),
    )


def run_property_consistency(
    model: ifcopenshell.file | None,
    model_id: int,
    pack_id: str,
    pack_ref: str,
    rules: dict[str, ConsistencyRule],
) -> AuditOutput:
    metas = tuple(_meta(pack_id, pack_ref, key, spec) for key, spec in rules.items())
    findings = []
    counts = {}
    for meta, spec in zip(metas, rules.values(), strict=True):
        tally: Counter = Counter()
        for left, result in _compare(model, spec):
            tally[result.status.value] += 1
            if result.status in REPORTED:
                findings.append(_finding(model_id, meta, left, result))
        counts[meta.id] = dict(tally)
    return AuditOutput(tuple(findings), counts, "property-consistency@1", metas)
