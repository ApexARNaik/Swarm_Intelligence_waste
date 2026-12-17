"""Synthetic routing graph, validation, and shared objective cost (PRD Sections 10, 12.4)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional

from backend.config import ObjectiveWeightsConfig, RoutingGraphConfig


@dataclass(frozen=True)
class GraphNode:
    """Node in the collection routing graph (depot or smart bin)."""

    node_id: str
    location_x: float
    location_y: float


@dataclass(frozen=True)
class RouteEvaluation:
    """Objective metrics computed for a candidate tour on a fixed snapshot."""

    route: list[str]
    distance_km: float
    estimated_time_min: float
    urgency_delay_score: float
    objective_cost: float


class RoutingGraph:
    """Symmetric positive-distance graph connecting the depot and configured bins."""

    def __init__(
        self,
        *,
        depot: GraphNode,
        bins: list[GraphNode],
        graph_config: RoutingGraphConfig,
    ) -> None:
        self.depot_id = depot.node_id
        self.graph_config = graph_config
        self.nodes: dict[str, GraphNode] = {depot.node_id: depot}
        for node in bins:
            self.nodes[node.node_id] = node

        self._distances: dict[tuple[str, str], float] = {}
        self._build_distances(graph_config)

    def _build_distances(self, graph_config: RoutingGraphConfig) -> None:
        node_ids = sorted(self.nodes.keys())
        explicit = graph_config.explicit_distance_matrix_km

        if explicit is not None:
            for u in node_ids:
                if u not in explicit:
                    raise ValueError(f"Explicit distance matrix missing row '{u}'.")
                for v in node_ids:
                    if v not in explicit[u]:
                        raise ValueError(
                            f"Explicit distance matrix missing entry ({u}, {v})."
                        )
                    d_uv = float(explicit[u][v])
                    d_vu = float(explicit[v][u])
                    if not math.isclose(d_uv, d_vu, rel_tol=1e-9, abs_tol=1e-9):
                        raise ValueError(
                            f"Distance matrix must be symmetric: ({u},{v})={d_uv} != ({v},{u})={d_vu}"
                        )
                    if u == v:
                        if d_uv != 0.0:
                            raise ValueError(f"Self-distance for '{u}' must be 0.0.")
                    elif d_uv <= 0.0:
                        raise ValueError(
                            f"Distance between distinct nodes ({u}, {v}) must be positive."
                        )
                    self._distances[(u, v)] = d_uv
            return

        scale = graph_config.coordinate_scale_to_km
        for u in node_ids:
            nu = self.nodes[u]
            for v in node_ids:
                if u == v:
                    self._distances[(u, v)] = 0.0
                    continue
                nv = self.nodes[v]
                dist = math.hypot(nu.location_x - nv.location_x, nu.location_y - nv.location_y) * scale
                if dist <= 0.0:
                    raise ValueError(
                        f"Nodes '{u}' and '{v}' share identical coordinates; "
                        "distinct nodes must have positive distance."
                    )
                self._distances[(u, v)] = round(dist, 6)

    def distance(self, u: str, v: str) -> float:
        """Return configured positive distance in km between two graph nodes."""
        try:
            return self._distances[(u, v)]
        except KeyError as exc:
            raise KeyError(f"Unknown graph edge ({u}, {v}).") from exc

    def node_ids(self) -> list[str]:
        """Return sorted node IDs present in the graph."""
        return sorted(self.nodes.keys())


def validate_tour(
    route: list[str],
    *,
    depot_id: str,
    eligible_ids: list[str],
) -> None:
    """Assert tour starts/ends at depot and visits each eligible bin exactly once."""
    if not eligible_ids:
        if route != []:
            raise ValueError(f"Idle route must be empty [], got {route}.")
        return

    if len(route) != len(eligible_ids) + 2:
        raise ValueError(
            f"Tour length {len(route)} does not match depot + {len(eligible_ids)} bins + depot."
        )
    if route[0] != depot_id or route[-1] != depot_id:
        raise ValueError(f"Tour must start and end at '{depot_id}', got {route}.")

    visited = route[1:-1]
    if len(set(visited)) != len(eligible_ids) or set(visited) != set(eligible_ids):
        raise ValueError(
            f"Tour stops {visited} do not match exact eligible set {eligible_ids}."
        )


def compute_tour_distance(graph: RoutingGraph, route: list[str]) -> float:
    """Compute total edge distance along a tour."""
    if len(route) < 2:
        return 0.0
    total = 0.0
    for idx in range(len(route) - 1):
        total += graph.distance(route[idx], route[idx + 1])
    return total


def evaluate_route_cost(
    *,
    graph: RoutingGraph,
    route: list[str],
    priorities: Mapping[str, float],
    reference_distance_km: float,
    objective_config: ObjectiveWeightsConfig,
    vehicle_speed_kmh: float,
) -> RouteEvaluation:
    """Evaluate distance, travel time, urgency delay U, and shared objective cost."""
    if not route:
        return RouteEvaluation(
            route=[],
            distance_km=0.0,
            estimated_time_min=0.0,
            urgency_delay_score=0.0,
            objective_cost=0.0,
        )

    eps = objective_config.epsilon
    d_ref = max(reference_distance_km, eps)

    total_distance = 0.0
    weighted_arrival_sum = 0.0
    priority_sum = 0.0

    for idx in range(len(route) - 1):
        u = route[idx]
        v = route[idx + 1]
        total_distance += graph.distance(u, v)
        if v != graph.depot_id:
            p_v = max(0.0, float(priorities.get(v, 0.0)))
            weighted_arrival_sum += p_v * total_distance
            priority_sum += p_v

    urgency_delay = weighted_arrival_sum / (d_ref * max(priority_sum, eps))
    cost = (
        objective_config.w_distance * (total_distance / d_ref)
        + objective_config.w_urgency * urgency_delay
    )
    est_time_min = 60.0 * total_distance / max(vehicle_speed_kmh, eps)

    return RouteEvaluation(
        route=list(route),
        distance_km=round(total_distance, 4),
        estimated_time_min=round(est_time_min, 2),
        urgency_delay_score=round(urgency_delay, 6),
        objective_cost=round(cost, 6),
    )
