"""Synthetic routing graph, objective cost, baseline routes, and ACO (PRD Sections 10–12)."""

from backend.optimization.aco import ACORunOutput, ConvergencePoint, solve_aco
from backend.optimization.baseline import (
    solve_exact_enumeration,
    solve_fixed_order,
    solve_nearest_neighbor,
)
from backend.optimization.cost import (
    GraphNode,
    RouteEvaluation,
    RoutingGraph,
    compute_tour_distance,
    evaluate_route_cost,
    validate_tour,
)
from backend.optimization.service import (
    ExcludedBinInfo,
    NoRouteAvailableError,
    RouteComparisonResponse,
    RouteCurrentResponse,
    RouteOptimizeRequest,
    RoutingService,
)

__all__ = [
    "ACORunOutput",
    "ConvergencePoint",
    "ExcludedBinInfo",
    "GraphNode",
    "NoRouteAvailableError",
    "RouteComparisonResponse",
    "RouteCurrentResponse",
    "RouteEvaluation",
    "RouteOptimizeRequest",
    "RoutingGraph",
    "RoutingService",
    "compute_tour_distance",
    "evaluate_route_cost",
    "solve_aco",
    "solve_exact_enumeration",
    "solve_fixed_order",
    "solve_nearest_neighbor",
    "validate_tour",
]
