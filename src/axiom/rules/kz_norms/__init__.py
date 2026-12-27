"""Draft Kazakhstan norm checks for geometry and explicit IFC applicability data."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import replace
from functools import cache, partial
from pathlib import Path

import ifcopenshell
from ifcopenshell import entity_instance
from shapely.errors import GEOSException

from axiom.findings import CheckStatus, Finding
from axiom.rules.bsi import _finding
from axiom.rules.engine import REPORTED, AuditOutput, CheckResult, Rule, RuleMeta, ruleset_version
from axiom.rules.kz_fire.common import _containing_building
from axiom.topology import build_graph

from . import (
    accessibility,
    doors,
    geometry5,
    geometry6,
    geometry7,
    geometry8,
    geometry10,
    geometry11,
    geometry12,
    geometry13,
    geometry14,
    geometry15,
    geometry16,
    geometry17,
    healthcare,
    lighting,
    preschool,
    properties,
    properties4,
    properties9,
    properties12,
    public,
    residential,
    rooms,
    school,
    stairs,
)
from .common import DRAFT, UNMATCHED, BuildingUseEvidence, NormRule, resolve_building_use

log = logging.getLogger(__name__)

_ELEMENT_RULES = (
    school.RULES
    + preschool.RULES
    + healthcare.RULES
    + public.RULES
    + accessibility.RULES
    + residential.RULES
    + lighting.RULES
    + stairs.RULES
    + rooms.RULES
    + doors.RULES
    + properties.RULES
    + properties4.RULES
    + properties9.RULES
    + properties12.RULES
    + geometry5.RULES
    + geometry6.RULES
)
NORM_RULES = (
    _ELEMENT_RULES
    + geometry7.RULES
    + geometry8.RULES
    + geometry10.RULES
    + geometry11.RULES
    + geometry12.RULES
    + geometry13.RULES
    + geometry14.RULES
    + geometry15.RULES
    + geometry16.RULES
    + geometry17.RULES
)
NORM_RULE_IDS = frozenset(rule.meta.id for rule in NORM_RULES)
VERSION = ruleset_version(Rule(rule.meta, rule.check) for rule in NORM_RULES)


FOLD_LIMIT = 10  # element ids shown as a preview in a folded insufficient_data finding


def _fold(
    model_id: int, meta: RuleMeta, rows: list[tuple[entity_instance, CheckResult, BuildingUseEvidence]]
) -> Finding:
    """One finding for many elements missing one input; all ids in evidence, FOLD_LIMIT as preview."""
    # one issue_key, mixed statuses: INSUFFICIENT_DATA outranks NOT_EVALUATED
    element, result, use = min(rows, key=lambda row: row[1].status != CheckStatus.INSUFFICIENT_DATA)
    if len(rows) == 1:
        return _reported(model_id, meta, element, replace(result, evidence={**result.evidence, **use}))
    uses: list[BuildingUseEvidence] = []
    for row in rows:
        if row[2] not in uses:
            uses.append(row[2])
    folded = replace(
        result,
        actual=f"{len(rows)} элементов",
        message=f"{result.message} Затронуто элементов: {len(rows)}.",
        evidence={
            **result.evidence,
            **(uses[0] if len(uses) == 1 else {"building_uses": uses}),
            "count": len(rows),
            # full list: revision diff needs every element to tell "fixed" from "not evaluated"
            "element_ids": [row[0].GlobalId for row in rows],
            "element_ids_preview": [row[0].GlobalId for row in rows[:FOLD_LIMIT]],
        },
    )
    return _reported(model_id, meta, None, folded)


def _reported(model_id: int, meta: RuleMeta, element: entity_instance | None, result: CheckResult) -> Finding:
    source = meta.source
    citation = f"{source.reference}, {source.edition}, {source.clause}"
    result = replace(
        result,
        message=f"{citation}. Рекомендательная проверка ({DRAFT}). {result.message}",
        evidence={
            **result.evidence,
            "register_row_id": f"{source.reference} {source.clause}",
            "document": source.reference,
            "edition": source.edition,
            "clause": source.clause,
            "review": source.review,
        },
    )
    return _finding(model_id, meta, element, result)


def _run_rule(
    rule: NormRule,
    model_id: int,
    elements: tuple[entity_instance, ...],
    types: dict[entity_instance, BuildingUseEvidence],
    parents: dict[entity_instance, entity_instance | None],
) -> tuple[dict[str, int], list[Finding]]:
    meta, object_types, check = rule
    findings: list[Finding] = []
    counts: Counter[str] = Counter()
    unmatched_buildings = set()
    unmatched_count = 0
    insufficient: dict[str, list[tuple[entity_instance, CheckResult, BuildingUseEvidence]]] = {}
    mixed: set[entity_instance] = set()
    unusable = not types or any(use["building_use"] is None for use in types.values())
    unplaced = any(parents[element] is None for element in elements)
    if unusable or unplaced:
        result = CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "object_type:unknown",
            expected=(
                "Pset_BuildingCommon.OccupancyType, IfcBuilding.ObjectType/Description "
                "или назначение в проекте"
            ),
            message="Не проверено для объектов без установленного назначения (needs input: object type).",
            evidence={"missing_inputs": ["IfcBuilding usage" if unusable else "spatial containment"]},
        )
        counts[result.status] += 1
        findings.append(_reported(model_id, meta, None, result))
    for element in elements:
        building = parents[element]
        use = types.get(building)
        if use is None:
            continue
        if use["building_use"] not in object_types:
            if use["building_use"] == "multifunctional":
                mixed.add(building)
            continue
        try:
            result = check(element)
        except (
            RuntimeError,
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            IndexError,
            GEOSException,
        ) as exc:
            log.warning("Rule %s could not read IFC #%s: %s", meta.id, element.id(), exc)
            result = CheckResult(CheckStatus.ERROR, "rule:error", message="Не удалось прочитать данные IFC.")
        counts[result.status] += 1
        if result is UNMATCHED:
            unmatched_buildings.add(building)
            unmatched_count += 1
        elif result.status in (CheckStatus.INSUFFICIENT_DATA, CheckStatus.NOT_EVALUATED):
            insufficient.setdefault(result.issue_key, []).append((element, result, use))
        elif result.status in REPORTED:
            result = replace(result, evidence={**result.evidence, **use})
            findings.append(_reported(model_id, meta, element, result))
    findings.extend(_fold(model_id, meta, rows) for rows in insufficient.values())
    if mixed:
        counts[CheckStatus.INSUFFICIENT_DATA] += 1
        result = CheckResult(
            CheckStatus.INSUFFICIENT_DATA,
            "object_type:mixed",
            expected="назначение зоны (mixed-use building: zone use needed)",
            message="Не проверено. Mixed-use building: zone use needed.",
            evidence={"missing_inputs": ["zone use"], **types[next(iter(mixed))]},
        )
        findings.append(_reported(model_id, meta, None, result))
    if unmatched := unmatched_count:
        uses = [use for building, use in types.items() if building in unmatched_buildings]
        evidence = uses[0] if len(uses) == 1 else {"building_uses": uses}
        result = replace(
            UNMATCHED,
            actual=str(unmatched),
            message="Не проверены элементы без подходящего тега помещения или связи с таким помещением.",
            evidence={"unmatched_elements": unmatched, **evidence},
        )
        findings.append(_reported(model_id, meta, None, result))
    return {status.value: n for status, n in counts.items() if n} or {"not_applicable": 1}, findings


def _of_class(model: ifcopenshell.file, name: str) -> tuple[entity_instance, ...]:
    """Elements of a class; empty when the model's schema lacks it (e.g. IfcPipeSegment in IFC2X3)."""
    try:
        return tuple(model.by_type(name))
    except RuntimeError:
        return ()


def run_norms(
    ifc: Path | ifcopenshell.file, model_id: int, *, building_use: str | None = None
) -> AuditOutput:
    """Read a model or IFC path without modifying it."""
    with geometry11.audit_run():  # per-run caches die with the run, never serve an edited model
        return _run_norms(ifc, model_id, building_use)


def _run_norms(ifc: Path | ifcopenshell.file, model_id: int, building_use: str | None) -> AuditOutput:
    model = ifc if isinstance(ifc, ifcopenshell.file) else ifcopenshell.open(str(ifc))
    types = {
        building: resolve_building_use(building, building_use) for building in model.by_type("IfcBuilding")
    }
    classes = sorted({name for rule in NORM_RULES for name in rule.meta.applies_to})
    elements_for = {name: _of_class(model, name) for name in classes}
    parent_of = cache(_containing_building)
    parents = {element: parent_of(element) for elements in elements_for.values() for element in elements}
    findings: list[Finding] = []
    counts: dict[str, dict[str, int]] = {}
    graph = cache(partial(build_graph, model))  # one space graph shared by the wave 7, 8, 10 and 11 rules
    for rule in (
        _ELEMENT_RULES
        + geometry7.rules_for(model, graph)
        + geometry8.rules_for(model, graph)
        + geometry10.rules_for(model, graph)
        + geometry11.rules_for(model, graph)
        + geometry12.rules_for(model, graph)
        + geometry13.rules_for(model, graph)
        + geometry14.rules_for(model, graph)
        + geometry15.rules_for(model, graph)
        + geometry16.rules_for(model, graph)
        + geometry17.RULES
    ):
        ifc_classes = rule.meta.applies_to
        elements = (
            elements_for[ifc_classes[0]]
            if len(ifc_classes) == 1
            else tuple(element for ifc_class in ifc_classes for element in elements_for[ifc_class])
        )
        if rule.meta.id in geometry12.SITE_RULE_IDS:
            elements = geometry12.site_representatives(elements, types, rule)
        tally, reported = _run_rule(rule, model_id, elements, types, parents)
        counts[rule.meta.id] = tally
        findings.extend(reported)
    return AuditOutput(tuple(findings), counts, VERSION, tuple(rule.meta for rule in NORM_RULES))
