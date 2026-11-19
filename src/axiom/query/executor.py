"""Evaluate declared paths in a single project revision."""

import operator
from math import isfinite

from sqlalchemy import Engine

from axiom.extract.snapshot import Element
from axiom.query.models import (
    Aggregate,
    Predicate,
    QueryEvidence,
    QueryItem,
    QueryResult,
    QueryValue,
    ReadQuery,
)
from axiom.services import browse, revisions
from axiom.vocab import Field, FieldPath, Pack, Term

_ORDER = {"lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge}
_REDUCE = {"sum": sum, "min": min, "max": max}


class QueryError(ValueError):
    """The query is incompatible with the vocabulary pack."""


class QueryRefused(QueryError):
    """The query uses mappings that have not been verified."""

    def __init__(self, unverified: tuple[str, ...]) -> None:
        self.unverified = unverified
        super().__init__(f"unverified mapping: {', '.join(unverified)}")


def _resolve(pack: Pack, query: ReadQuery) -> tuple[Term, dict[str, Field]]:
    try:
        term = pack.term(query.term)
        fields = {field_id: pack.field(field_id) for field_id in query.field_ids()}
    except KeyError as e:
        raise QueryError(e.args[0]) from e
    applicable = {f.id for f in pack.fields_for(term.id)}
    for field_id in fields:
        if field_id not in applicable:
            raise QueryError(f"field {field_id!r} does not apply to term {term.id!r}")
    agg = query.aggregate
    if agg and agg.fn != "count" and fields[agg.field].value_type != "number":
        raise QueryError(f"{agg.fn} requires a number field")
    return term, fields


def _read(element: Element, path: FieldPath) -> QueryValue:
    match path.kind:
        case "attribute":
            return getattr(element, path.name)
        case "property":
            value = next(
                (p.value for p in element.properties if (p.pset, p.name) == (path.pset, path.name)), None
            )
            return None if isinstance(value, float) and not isfinite(value) else value
        case "quantity":
            return next(
                (
                    q.si_value
                    for q in element.quantities
                    if (q.qto, q.name) == (path.qto, path.name) and isfinite(q.si_value)
                ),
                None,
            )
        case "material":
            return [m.name for m in element.materials] or None
        case "classification":
            return [
                c.identification
                for c in element.classifications
                if c.identification is not None and (path.system is None or path.system == c.system)
            ] or None
    raise QueryError(f"unsupported path kind {path.kind!r}")


def _matches(actual: QueryValue, predicate: Predicate) -> bool:
    op, expected = predicate.op, predicate.value
    if op == "missing":
        return actual is None
    if op == "present":
        return actual is not None
    if actual is None:
        return False
    if op == "contains":
        return isinstance(actual, str | list) and isinstance(expected, str) and expected in actual
    numeric = type(actual) in (int, float) and type(expected) in (int, float)
    equal = (type(actual) is type(expected) or numeric) and actual == expected
    if op in ("eq", "ne"):
        return equal if op == "eq" else not equal
    comparable = numeric or isinstance(actual, str) and isinstance(expected, str)
    return comparable and _ORDER[op](actual, expected)


def _aggregate(
    agg: Aggregate | None, rows: list[tuple[Element, dict[str, QueryValue]]]
) -> int | float | None:
    if agg is None:
        return None
    values = [values[agg.field] for _, values in rows]
    if agg.fn == "count":
        return sum(value is not None for value in values)
    numbers = [value for value in values if type(value) in (int, float)]
    if not numbers:
        return None
    result = _REDUCE[agg.fn](numbers)
    if isinstance(result, float) and not isfinite(result):
        raise QueryError(f"{agg.fn} exceeds numeric range")
    return result


def execute(engine: Engine, project_id: int, pack: Pack, query: ReadQuery) -> QueryResult:
    revision = browse.revision_summary(engine, query.revision_id)
    if revision["project_id"] != project_id:
        raise LookupError(f"revision {query.revision_id} not found in this project")
    term, fields = _resolve(pack, query)
    unverified = tuple(sorted({entry.id for entry in (term, *fields.values()) if not entry.verified}))
    if unverified and not query.allow_unverified:
        raise QueryRefused(unverified)
    paths = {field_id: field.path for field_id, field in fields.items()}
    elements = revisions.load_snapshot(engine, query.revision_id).elements
    ordered = sorted(
        (e for e in elements if e.ifc_class in term.ifc_classes), key=lambda e: (e.global_id, e.step_id)
    )
    rows = []
    for element in ordered:
        values = {field_id: _read(element, path) for field_id, path in paths.items()}
        if all(_matches(values[p.field], p) for p in query.where):
            rows.append((element, values))

    start, stop = query.offset, query.offset + query.limit
    return QueryResult(
        items=[
            QueryItem(
                global_id=e.global_id, name=e.name, values={field: values[field] for field in query.select}
            )
            for e, values in rows[start:stop]
        ],
        total=len(rows),
        has_more=stop < len(rows),
        aggregate=_aggregate(query.aggregate, rows),
        evidence=QueryEvidence(
            pack_ref=pack.ref,
            pack_digest=pack.digest,
            revision_id=query.revision_id,
            term=term.id,
            ifc_classes=term.ifc_classes,
            paths=paths,
            unverified=unverified,
            authoritative=not unverified,
        ),
    )
