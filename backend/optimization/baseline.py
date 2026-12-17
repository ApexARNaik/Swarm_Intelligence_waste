"""Deterministic baseline routes and small-N exact permutation solver (PRD Section 11 & 18.3)."""

from __future__ import annotations

import itertools
import time
from typing import Mapping

from backend.config import ObjectiveWeightsConfig
from backend.models.telemetry import RouteAlgorithm, RouteResult
from backend.optimization.cost import (
    RoutingGraph,
    compute_tour_distance,
    evaluate_route_cost,
    validate_tour,
)


def solve_fixed_order(
    *,
    graph: RoutingGraph,
    eligible_ids: list[str],
    priorities: Mapping[str, float],
    snapshot_id: str,
    objective_config: ObjectiveWeightsConfig,
    vehicle_speed_kmh: float,
    distance_basis: str = "SIMULATED_GRAPH",
    algorithm: RouteAlgorithm = RouteAlgorithm.FIXED_ORDER,
    reference_distance_km: float | None = None,
) -> RouteResult:
    """Visit eligible bins in deterministic ascending bin_id order."""
    t0 = time.perf_counter()
    ordered = sorted(eligible_ids)
    route = (
        [graph.depot_id, *ordered, graph.depot_id]
        if ordered
        else []
    )
    validate_tour(route, depot_id=graph.depot_id, eligible_ids=ordered)

    d_ref = (
        reference_distance_km
        if reference_distance_km is not None
        else compute_tour_distance(graph, route)
    )
    eval_res = evaluate_route_cost(
        graph=graph,
        route=route,
        priorities=priorities,
        reference_distance_km=d_ref,
        objective_config=objective_config,
        vehicle_speed_kmh=vehicle_speed_kmh,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

    return RouteResult(
        algorithm=algorithm,
        snapshot_id=snapshot_id,
        route=eval_res.route,
        eligible_bins=len(ordered),
        visited_bins=len(ordered),
        distance_km=eval_res.distance_km,
        estimated_time_min=eval_res.estimated_time_min,
        urgency_delay_score=eval_res.urgency_delay_score,
        objective_cost=eval_res.objective_cost,
        computation_ms=elapsed_ms,
        distance_basis=distance_basis,
    )


def solve_nearest_neighbor(
    *,
    graph: RoutingGraph,
    eligible_ids: list[str],
    priorities: Mapping[str, float],
    snapshot_id: str,
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    vehicle_speed_kmh: float,
    distance_basis: str = "SIMULATED_GRAPH",
) -> RouteResult:
    """Greedily select nearest unvisited eligible bin starting from the depot."""
    t0 = time.perf_counter()
    unvisited = sorted(eligible_ids)
    if not unvisited:
        route: list[str] = []
    else:
        route = [graph.depot_id]
        current = graph.depot_id
        remaining = set(unvisited)
        while remaining:
            next_node = min(
                remaining,
                key=lambda candidate: (graph.distance(current, candidate), candidate),
            )
            route.append(next_node)
            remaining.remove(next_node)
            current = next_node
        route.append(graph.depot_id)

    validate_tour(route, depot_id=graph.depot_id, eligible_ids=unvisited)
    eval_res = evaluate_route_cost(
        graph=graph,
        route=route,
        priorities=priorities,
        reference_distance_km=reference_distance_km,
        objective_config=objective_config,
        vehicle_speed_kmh=vehicle_speed_kmh,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

    return RouteResult(
        algorithm=RouteAlgorithm.NEAREST_NEIGHBOR,
        snapshot_id=snapshot_id,
        route=eval_res.route,
        eligible_bins=len(unvisited),
        visited_bins=len(unvisited),
        distance_km=eval_res.distance_km,
        estimated_time_min=eval_res.estimated_time_min,
        urgency_delay_score=eval_res.urgency_delay_score,
        objective_cost=eval_res.objective_cost,
        computation_ms=elapsed_ms,
        distance_basis=distance_basis,
    )


def solve_exact_enumeration(
    *,
    graph: RoutingGraph,
    eligible_ids: list[str],
    priorities: Mapping[str, float],
    snapshot_id: str,
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    vehicle_speed_kmh: float,
    distance_basis: str = "SIMULATED_GRAPH",
    max_bins: int = 7,
) -> RouteResult:
    """Exhaustively enumerate all permutations for small N as an exact reference."""
    ordered = sorted(eligible_ids)
    if len(ordered) > max_bins:
        raise ValueError(
            f"Exact enumeration limited to <= {max_bins} eligible bins (got {len(ordered)})."
        )

    t0 = time.perf_counter()
    if not ordered:
        best_eval = evaluate_route_cost(
            graph=graph,
            route=[],
            priorities=priorities,
            reference_distance_km=reference_distance_km,
            objective_config=objective_config,
            vehicle_speed_kmh=vehicle_speed_kmh,
        )
    else:
        best_eval = None
        for perm in itertools.permutations(ordered):
            candidate_route = [graph.depot_id, *perm, graph.depot_id]
            candidate_eval = evaluate_route_cost(
                graph=graph,
                route=candidate_route,
                priorities=priorities,
                reference_distance_km=reference_distance_km,
                objective_config=objective_config,
                vehicle_speed_kmh=vehicle_speed_kmh,
            )
            if best_eval is None or (
                candidate_eval.objective_cost,
                candidate_eval.distance_km,
                candidate_eval.route,
            ) < (
                best_eval.objective_cost,
                best_eval.distance_km,
                best_eval.route,
            ):
                best_eval = candidate_eval

    assert best_eval is not None
    validate_tour(best_eval.route, depot_id=graph.depot_id, eligible_ids=ordered)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

    return RouteResult(
        algorithm=RouteAlgorithm.EXACT_OPTIMAL,
        snapshot_id=snapshot_id,
        route=best_eval.route,
        eligible_bins=len(ordered),
        visited_bins=len(ordered),
        distance_km=best_eval.distance_km,
        estimated_time_min=best_eval.estimated_time_min,
        urgency_delay_score=best_eval.urgency_delay_score,
        objective_cost=best_eval.objective_cost,
        computation_ms=elapsed_ms,
        distance_basis=distance_basis,
    )
