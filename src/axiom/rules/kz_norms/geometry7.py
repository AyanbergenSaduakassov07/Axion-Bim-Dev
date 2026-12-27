"""Wave 7 route checks using space boundaries and explicit designations."""

from __future__ import annotations

from collections.abc import Callable
from functools import cache, partial

from ifcopenshell import entity_instance, file

from axiom.findings import CheckStatus
from axiom.rules.engine import CheckResult
from axiom.rules.kz_fire.common import NOT_APPLICABLE, PASS
from axiom.topology.egress import OUTSIDE, UNKNOWN, Reach, SpaceGraph, build_graph, separate_from

from .common import (
    HEALTHCARE_STANDARD,
    PUBLIC_STANDARD,
    PUBLIC_TYPES,
    UNMATCHED,
    NormRule,
    declared_value,
    missing,
    rule,
)
from .doors import FIRE_STANDARD
from .geometry5 import ACCESS_TYPES
from .measure import INPUTS, checks, declared_bool

SCHOOL_STANDARD = ("СН РК 3.02-11-2011", "Астана 2024, официальное издание")
BOUNDARIES = "IfcRelSpaceBoundary с InternalOrExternalBoundary"
type RouteCheck = Callable[[SpaceGraph, entity_instance], CheckResult]


def _scoped(
    graph_for: Callable[[entity_instance], SpaceGraph], scope: str, check: RouteCheck, space: entity_instance
) -> CheckResult:
    active = declared_bool(space, scope)
    if active is None:
        return UNMATCHED
    return check(graph_for(space), space) if active else NOT_APPLICABLE


def _unknown(space_id: str) -> CheckResult:
    return missing("route:unknown", f"{BOUNDARIES}, IfcSpace {space_id}")


def _fail(expected: str, actual: str, **evidence: object) -> CheckResult:
    return CheckResult(
        CheckStatus.FAIL, "route:noncompliant", expected, actual, "Требование к пути не выполнено.", evidence
    )


def _adjacent(graph: SpaceGraph, space_id: str) -> set[str]:
    return {other for other, _ in graph.adjacency().get(space_id, ())}


def _unresolved(graph: SpaceGraph, adjacent: set[str]) -> bool:
    return graph.incomplete or not adjacent or UNKNOWN in adjacent


def _direct(graph: SpaceGraph, space_id: str) -> Reach:
    adjacent = _adjacent(graph, space_id)
    if OUTSIDE in adjacent:
        return Reach.YES
    return Reach.UNKNOWN if _unresolved(graph, adjacent) else Reach.NO


def _stairwell(graph: SpaceGraph, space: entity_instance, *, separated: bool) -> CheckResult:
    sid = space.GlobalId
    adjacent = _adjacent(graph, sid)
    if OUTSIDE in adjacent:
        return PASS
    pending = _unresolved(graph, adjacent)
    for lobby_id in adjacent - {UNKNOWN}:
        direct = _direct(graph, lobby_id)
        if direct is Reach.NO:
            continue
        lobby = space.file.by_guid(lobby_id)
        is_lobby = declared_bool(lobby, "DischargeLobby")
        partition = declared_bool(lobby, "LobbySeparatedFromCorridors") if separated else True
        if is_lobby is False or partition is False:
            continue
        if direct is Reach.YES and is_lobby is True and partition is True:
            return PASS
        pending = True
    if pending:
        return missing("route:unknown", f"{BOUNDARIES}, {INPUTS}.DischargeLobby/LobbySeparatedFromCorridors")
    return _fail(
        "Выход наружу непосредственно или через подходящий вестибюль",
        "Подходящий выход отсутствует",
        space_id=sid,
        adjacent_space_ids=sorted(adjacent),
    )


def _stage_exits(graph: SpaceGraph, space: entity_instance) -> CheckResult:
    sid = space.GlobalId
    passages = graph.adjacency().get(sid, ())
    confirmed: set[str] = set()
    pending = graph.incomplete or not passages
    for other, edge in passages:
        if other == UNKNOWN:
            pending = True
            continue
        passage = space.file.by_guid(edge.element_id)
        if not passage.is_a("IfcDoor"):
            pending = True  # a non-door opening needs an explicit exit classification
            continue
        designated = declared_bool(passage, "FireExit", "Pset_DoorCommon")
        if designated is False:
            continue
        reach = Reach.YES if other == OUTSIDE else separate_from(graph, other, {sid})
        if reach is Reach.YES and designated is True:
            confirmed.add(edge.element_id)
        elif reach is not Reach.NO:
            pending = True
    if len(confirmed) >= 2:
        return PASS
    if pending:
        return missing("route:unknown", f"{BOUNDARIES}, Pset_DoorCommon.FireExit")
    return _fail("Не менее двух эвакуационных выходов", str(len(confirmed)), door_ids=sorted(confirmed))


def _shared_lobby(graph: SpaceGraph, space: entity_instance, *, more_than_two: bool) -> CheckResult:
    key = "StairwellDischargeIds"
    value = declared_value(space, key)
    ids = value.split() if isinstance(value, str) else []
    if not ids or len(set(ids)) != len(ids) or space.GlobalId in ids or not set(ids) <= graph.spaces:
        return missing("route:inventory", f"{INPUTS}.{key}")
    if (len(ids) > 2 if more_than_two else len(ids) == 2) is False:
        return NOT_APPLICABLE
    if not set(ids) <= _adjacent(graph, space.GlobalId):
        return _unknown(space.GlobalId)
    minimum = (len(ids) + 1) // 2
    direct = {sid: _direct(graph, sid) for sid in ids}
    count = sum(reach is Reach.YES for reach in direct.values())
    possible = count + sum(reach is Reach.UNKNOWN for reach in direct.values())
    if count >= minimum:
        return PASS
    if possible >= minimum:
        return _unknown(space.GlobalId)
    return _fail(
        f"Не менее {minimum} лестничных клеток с непосредственным выходом наружу",
        str(count),
        stairwell_reach={sid: reach.value for sid, reach in direct.items()},
        confirmed=count,
        possible=possible,
    )


def _path_restrictions(
    graph: SpaceGraph, start: entity_instance, path: tuple[str, ...], restriction: str
) -> CheckResult:
    if restriction == "direct":
        return PASS if path == (OUTSIDE,) else _fail("Непосредственно наружу", "Через помещения", route=path)
    if restriction == "outside":
        if path[-1] != OUTSIDE:
            return _fail("Маршрут наружу", path[-1], route=path)
        if path == (OUTSIDE,):
            return PASS
        # shortcut: 5.3.37 'наружу' read as unresolved for indirect routes, see w57-routes-skipped.md
        return missing("route:classification", f"{INPUTS}.EgressRoutes (route {' '.join(path)})")
    adjacent = _adjacent(graph, start.GlobalId)
    pending = False
    for sid in path:
        if sid == OUTSIDE or (restriction == "Atrium" and sid in adjacent):
            continue
        value = declared_bool(start.file.by_guid(sid), restriction)
        if value is True:
            if restriction == "Atrium" and _unresolved(graph, adjacent):
                pending = True  # direct access may exist and exempt this room
                continue
            return _fail(f"Путь без {restriction}", sid, route=path, prohibited_space_id=sid)
        pending |= value is None
    return missing("route:classification", f"{INPUTS}.{restriction}") if pending else PASS


def _designated_routes(graph: SpaceGraph, space: entity_instance, *, restriction: str) -> CheckResult:
    school = restriction == "TeachingSection"
    key = "SchoolCentreRoutes" if school else "EgressRoutes"
    value = declared_value(space, key)
    paths = (
        [tuple(line.split()) for line in value.splitlines() if line.strip()] if isinstance(value, str) else []
    )
    if not paths:
        return missing("route:inventory", f"{INPUTS}.{key}")
    start = space.GlobalId
    results = []
    for path in paths:
        outside = restriction == "outside"
        interior = path if school or (outside and path[-1] != OUTSIDE) else path[:-1]
        nodes = (start, *path)
        if not (
            (school or outside or path[-1] == OUTSIDE)
            and set(interior) <= graph.spaces
            and len(set(nodes)) == len(nodes)
        ):
            results.append(missing("route:inventory", f"{INPUTS}.{key} (IfcSpace GlobalId)"))
        elif (
            k := next(
                (
                    i
                    for i, (left, right) in enumerate(zip(nodes, nodes[1:], strict=False))
                    if right not in _adjacent(graph, left)
                ),
                None,
            )
        ) is not None:
            # the verified prefix can still prove a violation; the rest stays unknown
            prefix = (
                _path_restrictions(graph, space, path[:k], restriction)
                if restriction not in ("direct", "outside")
                else None
            )
            results.append(prefix if prefix and prefix.status is CheckStatus.FAIL else _unknown(start))
        else:
            scan = path[:-1] if school else path  # 5.4.3.6 bars only passage through interior spaces
            results.append(_path_restrictions(graph, space, scan, restriction))
    return checks(*results)


def _rules(graph_for: Callable[[entity_instance], SpaceGraph]) -> tuple[NormRule, ...]:
    rows = (
        (
            SCHOOL_STANDARD,
            "5.4.3.6",
            "Проходы в общешкольный центр",
            ("school",),
            "SchoolCentre",
            ("SchoolCentreRoutes", "TeachingSection"),
            partial(_designated_routes, restriction="TeachingSection"),
        ),
        (
            HEALTHCARE_STANDARD,
            "4.2.12",
            "Выход из лестничной клетки",
            ("healthcare",),
            "StairwellDischarge",
            ("DischargeLobby",),
            partial(_stairwell, separated=False),
        ),
        (
            PUBLIC_STANDARD,
            "4.2.1.55",
            "Число выходов со сцены и обслуживающих помещений",
            PUBLIC_TYPES,
            "StageServiceEgress",
            ("Pset_DoorCommon.FireExit",),
            _stage_exits,
        ),
        (
            FIRE_STANDARD,
            "5.2.6",
            "Обособление выходов из технических подполий",
            ACCESS_TYPES,
            "CrawlSpace",
            ("EgressRoutes", "CommonStairwell"),
            partial(_designated_routes, restriction="CommonStairwell"),
        ),
        (
            FIRE_STANDARD,
            "5.2.7",
            "Выходы из технических подполий непосредственно наружу",
            ACCESS_TYPES,
            "CrawlSpace",
            ("EgressRoutes",),
            partial(_designated_routes, restriction="direct"),
        ),
        (
            FIRE_STANDARD,
            "5.3.31",
            "Выход из лестничной клетки наружу или через вестибюль",
            ACCESS_TYPES,
            "StairwellDischarge",
            ("DischargeLobby", "LobbySeparatedFromCorridors"),
            partial(_stairwell, separated=True),
        ),
        (
            FIRE_STANDARD,
            "5.3.37",
            "Выход из незадымляемой лестничной клетки наружу",
            ACCESS_TYPES,
            "SmokeFreeStairwellDischarge",
            ("EgressRoutes",),
            partial(_designated_routes, restriction="outside"),
        ),
        (
            FIRE_STANDARD,
            "5.3.42",
            "Прямой выход при двух лестничных клетках с общим вестибюлем",
            ACCESS_TYPES,
            "SharedDischargeLobby",
            ("StairwellDischargeIds",),
            partial(_shared_lobby, more_than_two=False),
        ),
        (
            FIRE_STANDARD,
            "5.3.43",
            "Прямые выходы при общем вестибюле более двух лестничных клеток",
            ACCESS_TYPES,
            "SharedDischargeLobby",
            ("StairwellDischargeIds",),
            partial(_shared_lobby, more_than_two=True),
        ),
        (
            FIRE_STANDARD,
            "5.3.55",
            "Эвакуация через атриум только при непосредственном доступе",
            ACCESS_TYPES,
            "CheckAtriumEgress",
            ("EgressRoutes", "Atrium"),
            partial(_designated_routes, restriction="Atrium"),
        ),
    )
    return tuple(
        rule(
            standard,
            clause,
            name,
            uses,
            "IfcSpace",
            (BOUNDARIES, scope, *inputs),
            partial(_scoped, graph_for, scope, check),
        )
        for standard, clause, name, uses, scope, inputs, check in rows
    )


def rules_for(model: file, graph: Callable[[], SpaceGraph] | None = None) -> tuple[NormRule, ...]:
    shared = graph or cache(partial(build_graph, model))
    return _rules(lambda _space: shared())


RULES = _rules(lambda space: build_graph(space.file))
