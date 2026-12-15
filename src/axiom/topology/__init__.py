"""Egress topology: a tri-state space graph for route-tracing norm rules."""

from .egress import (
    OUTSIDE,
    UNKNOWN,
    Edge,
    ExitCount,
    Reach,
    RouteResult,
    SpaceGraph,
    build_graph,
    independent_exits,
    route_to_outside,
    routes_to_outside,
    separate_from,
)

__all__ = [
    "OUTSIDE",
    "UNKNOWN",
    "Edge",
    "ExitCount",
    "Reach",
    "RouteResult",
    "SpaceGraph",
    "build_graph",
    "independent_exits",
    "route_to_outside",
    "routes_to_outside",
    "separate_from",
]
