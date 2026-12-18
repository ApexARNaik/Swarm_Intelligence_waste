"""Priority-Aware ACO and Sensor-Driven Pheromone ACO (SD-ACO) solvers.

No external TSP/VRP solver library is used. Preserves the original
priority-aware ACO (`solve_aco`) for baseline comparison and implements the
Sensor-Driven Pheromone ACO variant (`solve_sd_aco`) where:
  - Sensor-generated bin attraction: S_j = Priority_j ^ gamma
  - Initial directed edge pheromone:
      tau_initial(i, j) = tau_base + lambda * S_j   (to bin j)
      tau_initial(i, 0) = tau_base                  (return to depot)
  - Pure distance heuristic (avoiding priority double-counting):
      eta(i, j) = 1 / (distance(i, j) + epsilon)
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Mapping, Optional

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from backend.config import (
    ACOParametersConfig,
    ObjectiveWeightsConfig,
    SDACOParametersConfig,
)
from backend.models.telemetry import RouteAlgorithm, RouteResult
from backend.optimization.cost import (
    RouteEvaluation,
    RoutingGraph,
    evaluate_route_cost,
    validate_tour,
)
from backend.services.priority import compute_sensor_attraction


class ConvergencePoint(BaseModel):
    """Per-iteration convergence telemetry emitted by ACO / SD-ACO."""

    model_config = ConfigDict(allow_inf_nan=False)

    iteration: int
    iteration_best_cost: float
    best_cost: float
    best_distance_km: float
    best_urgency_delay: float


class ACOTraceIteration(BaseModel):
    """Bounded snapshot of one real iteration for visualization replay."""

    model_config = ConfigDict(allow_inf_nan=False)

    iteration: int
    iteration_best_route: list[str]
    iteration_best_cost: float
    global_best_route: list[str]
    global_best_cost: float
    global_best_distance_km: float
    global_best_urgency_delay: float
    sampled_ant_tours: list[list[str]] = Field(default_factory=list)
    pheromone_matrix: list[list[float]] = Field(default_factory=list)
    min_pheromone: float
    max_pheromone: float


class OptimizationTrace(BaseModel):
    """Bounded trace of attractions, initial pheromones, tours, and reinforced matrices."""

    model_config = ConfigDict(allow_inf_nan=False)

    algorithm: RouteAlgorithm = RouteAlgorithm.ACO
    node_ids: list[str] = Field(default_factory=list)
    sensor_attractions: dict[str, float] = Field(default_factory=dict)
    initial_pheromone_matrix: list[list[float]] = Field(default_factory=list)
    candidate_routes_evaluated: int = 0
    sampled_iterations: list[ACOTraceIteration] = Field(default_factory=list)


@dataclass(frozen=True)
class ACORunOutput:
    """Complete output from an ACO or SD-ACO optimization run."""

    result: RouteResult
    convergence_history: list[ConvergencePoint]
    parameters: dict[str, Any]
    trace: OptimizationTrace


def _select_trace_iterations(total_iterations: int, max_samples: int = 20) -> set[int]:
    """Select bounded iteration indices including early exploration and final step."""
    if total_iterations <= max_samples:
        return set(range(1, total_iterations + 1))

    selected: set[int] = {1, 2, 3, 4, total_iterations}
    remaining = max_samples - len(selected)
    for k in range(1, remaining + 1):
        idx = round(4 + k * (total_iterations - 4) / (remaining + 1))
        if 1 <= idx <= total_iterations:
            selected.add(idx)
    return selected


def _sample_ant_tours(
    ant_solutions: list[tuple[list[int], RouteEvaluation]], limit: int = 6
) -> list[list[str]]:
    """Select up to `limit` real candidate tours, prioritizing distinct routes first."""
    sampled: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    for _indices, eval_res in ant_solutions:
        key = tuple(eval_res.route)
        if key not in seen:
            seen.add(key)
            sampled.append(list(eval_res.route))
            if len(sampled) >= limit:
                return sampled
    for _indices, eval_res in ant_solutions:
        if len(sampled) >= limit:
            break
        sampled.append(list(eval_res.route))
    return sampled


def _execute_aco_core(
    *,
    algorithm: RouteAlgorithm,
    graph: RoutingGraph,
    ordered_bins: list[str],
    priorities: Mapping[str, float],
    sensor_attractions: dict[str, float],
    snapshot_id: str,
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    aco_config: ACOParametersConfig,
    vehicle_speed_kmh: float,
    tau_initial: np.ndarray,
    eta: np.ndarray,
    params: dict[str, Any],
    effective_seed: int,
    num_ants: int,
    num_iterations: int,
    eff_alpha: float,
    eff_beta: float,
    eff_rho: float,
    distance_basis: str,
) -> ACORunOutput:
    """Shared iterative ACO execution engine parameterized by initial tau and eta."""
    t0 = time.perf_counter()
    eps = objective_config.epsilon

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
                algorithm=algorithm,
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
            trace=OptimizationTrace(
                algorithm=algorithm,
                node_ids=[graph.depot_id],
                sensor_attractions=sensor_attractions,
                initial_pheromone_matrix=[[0.0]],
                candidate_routes_evaluated=0,
                sampled_iterations=[],
            ),
        )

    sub_nodes = [graph.depot_id, *ordered_bins]
    initial_matrix_list = [
        [round(float(val), 4) for val in row] for row in tau_initial.tolist()
    ]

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
        off_diag = tau_initial[~np.eye(2, dtype=bool)]
        return ACORunOutput(
            result=RouteResult(
                algorithm=algorithm,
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
            trace=OptimizationTrace(
                algorithm=algorithm,
                node_ids=sub_nodes,
                sensor_attractions=sensor_attractions,
                initial_pheromone_matrix=initial_matrix_list,
                candidate_routes_evaluated=1,
                sampled_iterations=[
                    ACOTraceIteration(
                        iteration=1,
                        iteration_best_route=eval_res.route,
                        iteration_best_cost=eval_res.objective_cost,
                        global_best_route=eval_res.route,
                        global_best_cost=eval_res.objective_cost,
                        global_best_distance_km=eval_res.distance_km,
                        global_best_urgency_delay=eval_res.urgency_delay_score,
                        sampled_ant_tours=[eval_res.route],
                        pheromone_matrix=initial_matrix_list,
                        min_pheromone=round(float(np.min(off_diag)), 4),
                        max_pheromone=round(float(np.max(off_diag)), 4),
                    )
                ],
            ),
        )

    rng = random.Random(effective_seed)
    n_nodes = len(sub_nodes)
    tau = tau_initial.copy()

    global_best: Optional[RouteEvaluation] = None
    convergence_history: list[ConvergencePoint] = []
    trace_iterations = _select_trace_iterations(num_iterations, max_samples=20)
    sampled_trace: list[ACOTraceIteration] = []

    for iteration in range(1, num_iterations + 1):
        ant_solutions: list[tuple[list[int], RouteEvaluation]] = []
        iter_best: Optional[RouteEvaluation] = None

        for _ant in range(num_ants):
            current_idx = 0
            unvisited = list(range(1, n_nodes))
            tour_indices = [0]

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

            tour_indices.append(0)
            candidate_route = [sub_nodes[idx] for idx in tour_indices]
            validate_tour(
                candidate_route,
                depot_id=graph.depot_id,
                eligible_ids=ordered_bins,
            )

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

        # Evaporation
        tau *= 1.0 - eff_rho

        # Directed reinforcement inversely proportional to objective cost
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
        convergence_history.append(
            ConvergencePoint(
                iteration=iteration,
                iteration_best_cost=iter_best.objective_cost,
                best_cost=global_best.objective_cost,
                best_distance_km=global_best.distance_km,
                best_urgency_delay=global_best.urgency_delay_score,
            )
        )

        if iteration in trace_iterations:
            off_diag = tau[~np.eye(n_nodes, dtype=bool)]
            tau_min_obs = round(float(np.min(off_diag)), 4) if off_diag.size else 0.0
            tau_max_obs = round(float(np.max(off_diag)), 4) if off_diag.size else 0.0
            sampled_trace.append(
                ACOTraceIteration(
                    iteration=iteration,
                    iteration_best_route=iter_best.route,
                    iteration_best_cost=iter_best.objective_cost,
                    global_best_route=global_best.route,
                    global_best_cost=global_best.objective_cost,
                    global_best_distance_km=global_best.distance_km,
                    global_best_urgency_delay=global_best.urgency_delay_score,
                    sampled_ant_tours=_sample_ant_tours(ant_solutions, limit=6),
                    pheromone_matrix=[
                        [round(float(val), 4) for val in row]
                        for row in tau.tolist()
                    ],
                    min_pheromone=tau_min_obs,
                    max_pheromone=tau_max_obs,
                )
            )

    assert global_best is not None
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)

    result = RouteResult(
        algorithm=algorithm,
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
    trace = OptimizationTrace(
        algorithm=algorithm,
        node_ids=sub_nodes,
        sensor_attractions=sensor_attractions,
        initial_pheromone_matrix=initial_matrix_list,
        candidate_routes_evaluated=num_ants * num_iterations,
        sampled_iterations=sampled_trace,
    )
    return ACORunOutput(
        result=result,
        convergence_history=convergence_history,
        parameters=params,
        trace=trace,
    )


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
    """Original Priority-Aware ACO (uniform initial pheromone, priority in eta)."""
    ordered_bins = sorted(eligible_ids)
    effective_seed = aco_config.default_seed if seed is None else seed
    num_ants = aco_config.ants if ants is None else ants
    num_iterations = aco_config.iterations if iterations is None else iterations
    eff_alpha = aco_config.alpha if alpha is None else alpha
    eff_beta = aco_config.beta if beta is None else beta
    eff_rho = aco_config.evaporation_rho if evaporation_rho is None else evaporation_rho
    eps = objective_config.epsilon

    params: dict[str, Any] = {
        "algorithm": RouteAlgorithm.ACO.value,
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

    sub_nodes = [graph.depot_id, *ordered_bins]
    n_nodes = len(sub_nodes)
    tau_initial = np.full((n_nodes, n_nodes), aco_config.initial_pheromone, dtype=float)
    np.fill_diagonal(tau_initial, 0.0)

    eta = np.zeros((n_nodes, n_nodes), dtype=float)
    for i, u in enumerate(sub_nodes):
        for j, v in enumerate(sub_nodes):
            if i == j or j == 0:
                continue
            d_ij = graph.distance(u, v)
            p_j = max(0.0, float(priorities.get(v, 0.0)))
            eta[i, j] = (eps + p_j) / (d_ij + eps)

    return _execute_aco_core(
        algorithm=RouteAlgorithm.ACO,
        graph=graph,
        ordered_bins=ordered_bins,
        priorities=priorities,
        sensor_attractions={},
        snapshot_id=snapshot_id,
        reference_distance_km=reference_distance_km,
        objective_config=objective_config,
        aco_config=aco_config,
        vehicle_speed_kmh=vehicle_speed_kmh,
        tau_initial=tau_initial,
        eta=eta,
        params=params,
        effective_seed=effective_seed,
        num_ants=num_ants,
        num_iterations=num_iterations,
        eff_alpha=eff_alpha,
        eff_beta=eff_beta,
        eff_rho=eff_rho,
        distance_basis=distance_basis,
    )


def solve_sd_aco(
    *,
    graph: RoutingGraph,
    eligible_ids: list[str],
    priorities: Mapping[str, float],
    snapshot_id: str,
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    aco_config: ACOParametersConfig,
    sd_aco_config: SDACOParametersConfig,
    vehicle_speed_kmh: float,
    seed: Optional[int] = None,
    ants: Optional[int] = None,
    iterations: Optional[int] = None,
    alpha: Optional[float] = None,
    beta: Optional[float] = None,
    evaporation_rho: Optional[float] = None,
    tau_base: Optional[float] = None,
    lambda_sensor: Optional[float] = None,
    gamma: Optional[float] = None,
    distance_basis: str = "SIMULATED_GRAPH",
) -> ACORunOutput:
    """Sensor-Driven Pheromone ACO (SD-ACO) variant.

    - Destination attraction S_j = Priority_j ^ gamma
    - Initial pheromone:
        tau_initial(i, j) = tau_base + lambda * S_j   (to bin j)
        tau_initial(i, 0) = tau_base                  (return to depot)
    - Pure distance heuristic: eta(i, j) = 1 / (distance(i, j) + epsilon)
    """
    ordered_bins = sorted(eligible_ids)
    effective_seed = aco_config.default_seed if seed is None else seed
    num_ants = aco_config.ants if ants is None else ants
    num_iterations = aco_config.iterations if iterations is None else iterations
    eff_alpha = aco_config.alpha if alpha is None else alpha
    eff_beta = aco_config.beta if beta is None else beta
    eff_rho = aco_config.evaporation_rho if evaporation_rho is None else evaporation_rho
    eff_tau_base = sd_aco_config.tau_base if tau_base is None else tau_base
    eff_lambda = sd_aco_config.lambda_sensor if lambda_sensor is None else lambda_sensor
    eff_gamma = sd_aco_config.gamma if gamma is None else gamma
    eps = objective_config.epsilon

    attractions: dict[str, float] = {
        bin_id: compute_sensor_attraction(priorities.get(bin_id, 0.0), eff_gamma)
        for bin_id in ordered_bins
    }

    params: dict[str, Any] = {
        "algorithm": RouteAlgorithm.SD_ACO.value,
        "ants": num_ants,
        "iterations": num_iterations,
        "alpha": eff_alpha,
        "beta": eff_beta,
        "evaporation_rho": eff_rho,
        "q": aco_config.q,
        "tau_base": eff_tau_base,
        "lambda_sensor": eff_lambda,
        "gamma": eff_gamma,
        "min_pheromone": aco_config.min_pheromone,
        "max_pheromone": aco_config.max_pheromone,
        "seed": effective_seed,
        "w_distance": objective_config.w_distance,
        "w_urgency": objective_config.w_urgency,
    }

    sub_nodes = [graph.depot_id, *ordered_bins]
    n_nodes = len(sub_nodes)
    tau_initial = np.zeros((n_nodes, n_nodes), dtype=float)
    eta = np.zeros((n_nodes, n_nodes), dtype=float)

    for i, u in enumerate(sub_nodes):
        for j, v in enumerate(sub_nodes):
            if i == j:
                continue
            if j == 0:
                # Return-to-depot edges initialized with tau_base
                tau_initial[i, j] = eff_tau_base
            else:
                s_j = attractions[v]
                tau_initial[i, j] = eff_tau_base + eff_lambda * s_j
                d_ij = graph.distance(u, v)
                # Pure distance heuristic (avoids double-counting priority)
                eta[i, j] = 1.0 / (d_ij + eps)

    np.clip(
        tau_initial,
        aco_config.min_pheromone,
        aco_config.max_pheromone,
        out=tau_initial,
    )
    np.fill_diagonal(tau_initial, 0.0)

    return _execute_aco_core(
        algorithm=RouteAlgorithm.SD_ACO,
        graph=graph,
        ordered_bins=ordered_bins,
        priorities=priorities,
        sensor_attractions=attractions,
        snapshot_id=snapshot_id,
        reference_distance_km=reference_distance_km,
        objective_config=objective_config,
        aco_config=aco_config,
        vehicle_speed_kmh=vehicle_speed_kmh,
        tau_initial=tau_initial,
        eta=eta,
        params=params,
        effective_seed=effective_seed,
        num_ants=num_ants,
        num_iterations=num_iterations,
        eff_alpha=eff_alpha,
        eff_beta=eff_beta,
        eff_rho=eff_rho,
        distance_basis=distance_basis,
    )
