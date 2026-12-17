"""Custom priority-aware Ant Colony Optimization solver (PRD Section 12).

No external TSP/VRP solver library is used. Implements directed pheromone
matrices, priority-weighted heuristic desirability, probabilistic roulette-wheel
transition, evaporation, reinforcement, bounded pheromones, and convergence
tracking across iterations.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Mapping, Optional

import numpy as np
from pydantic import BaseModel, ConfigDict

from backend.config import ACOParametersConfig, ObjectiveWeightsConfig
from backend.models.telemetry import RouteAlgorithm, RouteResult
from backend.optimization.cost import (
    RouteEvaluation,
    RoutingGraph,
    evaluate_route_cost,
    validate_tour,
)


class ConvergencePoint(BaseModel):
    """Per-iteration convergence telemetry emitted by the ACO solver."""

    model_config = ConfigDict(allow_inf_nan=False)

    iteration: int
    iteration_best_cost: float
    best_cost: float
    best_distance_km: float
    best_urgency_delay: float


@dataclass(frozen=True)
class ACORunOutput:
    """Complete output from an ACO optimization run."""

    result: RouteResult
    convergence_history: list[ConvergencePoint]
    parameters: dict[str, Any]


def solve_aco(
    *,
    graph: RoutingGraph,
    eligible_ids: list[str],
    priorities: Mapping[str, float],
    snapshot_id: str,
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    aco_config: ACOParametersConfig,
    vehicle_speed_kmh: float,
    seed: Optional[int] = None,
    ants: Optional[int] = None,
    iterations: Optional[int] = None,
    alpha: Optional[float] = None,
    beta: Optional[float] = None,
    evaporation_rho: Optional[float] = None,
    distance_basis: str = "SIMULATED_GRAPH",
) -> ACORunOutput:
    """Run custom Ant Colony Optimization on the current eligible-bin snapshot."""
    t0 = time.perf_counter()

    ordered_bins = sorted(eligible_ids)
    effective_seed = aco_config.default_seed if seed is None else seed
    num_ants = aco_config.ants if ants is None else ants
    num_iterations = aco_config.iterations if iterations is None else iterations
    eff_alpha = aco_config.alpha if alpha is None else alpha
    eff_beta = aco_config.beta if beta is None else beta
    eff_rho = aco_config.evaporation_rho if evaporation_rho is None else evaporation_rho

    params: dict[str, Any] = {
        "ants": num_ants,
        "iterations": num_iterations,
        "alpha": eff_alpha,
        "beta": eff_beta,
        "evaporation_rho": eff_rho,
        "q": aco_config.q,
        "initial_pheromone": aco_config.initial_pheromone,
        "min_pheromone": aco_config.min_pheromone,
        "max_pheromone": aco_config.max_pheromone,
        "seed": effective_seed,
        "w_distance": objective_config.w_distance,
        "w_urgency": objective_config.w_urgency,
    }

    # Handle 0 or 1 eligible bin edge cases deterministically
    if not ordered_bins:
        eval_res = evaluate_route_cost(
            graph=graph,
            route=[],
            priorities=priorities,
            reference_distance_km=reference_distance_km,
            objective_config=objective_config,
            vehicle_speed_kmh=vehicle_speed_kmh,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        return ACORunOutput(
            result=RouteResult(
                algorithm=RouteAlgorithm.ACO,
                snapshot_id=snapshot_id,
                route=[],
                eligible_bins=0,
                visited_bins=0,
                distance_km=eval_res.distance_km,
                estimated_time_min=eval_res.estimated_time_min,
                urgency_delay_score=eval_res.urgency_delay_score,
                objective_cost=eval_res.objective_cost,
                computation_ms=elapsed_ms,
                distance_basis=distance_basis,
            ),
            convergence_history=[],
            parameters=params,
        )

    if len(ordered_bins) == 1:
        single_route = [graph.depot_id, ordered_bins[0], graph.depot_id]
        validate_tour(single_route, depot_id=graph.depot_id, eligible_ids=ordered_bins)
        eval_res = evaluate_route_cost(
            graph=graph,
            route=single_route,
            priorities=priorities,
            reference_distance_km=reference_distance_km,
            objective_config=objective_config,
            vehicle_speed_kmh=vehicle_speed_kmh,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        return ACORunOutput(
            result=RouteResult(
                algorithm=RouteAlgorithm.ACO,
                snapshot_id=snapshot_id,
                route=eval_res.route,
                eligible_bins=1,
                visited_bins=1,
                distance_km=eval_res.distance_km,
                estimated_time_min=eval_res.estimated_time_min,
                urgency_delay_score=eval_res.urgency_delay_score,
                objective_cost=eval_res.objective_cost,
                computation_ms=elapsed_ms,
                distance_basis=distance_basis,
            ),
            convergence_history=[
                ConvergencePoint(
                    iteration=1,
                    iteration_best_cost=eval_res.objective_cost,
                    best_cost=eval_res.objective_cost,
                    best_distance_km=eval_res.distance_km,
                    best_urgency_delay=eval_res.urgency_delay_score,
                )
            ],
            parameters=params,
        )

    rng = random.Random(effective_seed)
    eps = objective_config.epsilon

    # Index 0 is depot; indices 1..N are eligible bins
    sub_nodes = [graph.depot_id, *ordered_bins]
    n_nodes = len(sub_nodes)
    node_to_idx = {node_id: idx for idx, node_id in enumerate(sub_nodes)}

    # 1. Pheromone matrix initialization (directed so priority order is learnable)
    tau = np.full((n_nodes, n_nodes), aco_config.initial_pheromone, dtype=float)
    np.fill_diagonal(tau, 0.0)

    # 2. Priority-aware heuristic matrix: eta(i, j) = (eps + priority[j]) / (dist(i, j) + eps)
    eta = np.zeros((n_nodes, n_nodes), dtype=float)
    for i, u in enumerate(sub_nodes):
        for j, v in enumerate(sub_nodes):
            if i == j or j == 0:
                continue
            d_ij = graph.distance(u, v)
            p_j = max(0.0, float(priorities.get(v, 0.0)))
            eta[i, j] = (eps + p_j) / (d_ij + eps)

    global_best: Optional[RouteEvaluation] = None
    convergence_history: list[ConvergencePoint] = []

    for iteration in range(1, num_iterations + 1):
        ant_solutions: list[tuple[list[int], RouteEvaluation]] = []
        iter_best: Optional[RouteEvaluation] = None

        for _ant in range(num_ants):
            current_idx = 0  # Start at DEPOT
            unvisited = list(range(1, n_nodes))
            tour_indices = [0]

            # 3-5. Probabilistic transition & complete tour construction
            while unvisited:
                weights = [
                    (tau[current_idx, cand] ** eff_alpha)
                    * (eta[current_idx, cand] ** eff_beta)
                    for cand in unvisited
                ]
                total_weight = sum(weights)
                if total_weight <= 0.0:
                    next_idx = rng.choice(unvisited)
                else:
                    next_idx = rng.choices(unvisited, weights=weights, k=1)[0]

                tour_indices.append(next_idx)
                unvisited.remove(next_idx)
                current_idx = next_idx

            tour_indices.append(0)  # Return to DEPOT
            candidate_route = [sub_nodes[idx] for idx in tour_indices]
            validate_tour(
                candidate_route,
                depot_id=graph.depot_id,
                eligible_ids=ordered_bins,
            )

            # 6. Shared objective evaluation
            eval_res = evaluate_route_cost(
                graph=graph,
                route=candidate_route,
                priorities=priorities,
                reference_distance_km=reference_distance_km,
                objective_config=objective_config,
                vehicle_speed_kmh=vehicle_speed_kmh,
            )
            ant_solutions.append((tour_indices, eval_res))

            if iter_best is None or eval_res.objective_cost < iter_best.objective_cost:
                iter_best = eval_res
            if (
                global_best is None
                or eval_res.objective_cost < global_best.objective_cost
            ):
                global_best = eval_res

        # 7. Pheromone evaporation
        tau *= 1.0 - eff_rho

        # 8. Pheromone reinforcement across all ant tours
        for tour_indices, eval_res in ant_solutions:
            delta_tau = aco_config.q / max(eval_res.objective_cost, eps)
            for k in range(len(tour_indices) - 1):
                u_idx = tour_indices[k]
                v_idx = tour_indices[k + 1]
                tau[u_idx, v_idx] += delta_tau

        np.clip(
            tau,
            aco_config.min_pheromone,
            aco_config.max_pheromone,
            out=tau,
        )
        np.fill_diagonal(tau, 0.0)

        assert iter_best is not None and global_best is not None
        # 9. Track convergence across iterations
        convergence_history.append(
            ConvergencePoint(
                iteration=iteration,
                iteration_best_cost=iter_best.objective_cost,
                best_cost=global_best.objective_cost,
                best_distance_km=global_best.distance_km,
                best_urgency_delay=global_best.urgency_delay_score,
            )
        )

    assert global_best is not None
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

    result = RouteResult(
        algorithm=RouteAlgorithm.ACO,
        snapshot_id=snapshot_id,
        route=global_best.route,
        eligible_bins=len(ordered_bins),
        visited_bins=len(ordered_bins),
        distance_km=global_best.distance_km,
        estimated_time_min=global_best.estimated_time_min,
        urgency_delay_score=global_best.urgency_delay_score,
        objective_cost=global_best.objective_cost,
        computation_ms=elapsed_ms,
        distance_basis=distance_basis,
    )
    return ACORunOutput(
        result=result,
        convergence_history=convergence_history,
        parameters=params,
    )
