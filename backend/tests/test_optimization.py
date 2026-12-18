"""Tests for routing graph, baselines, custom ACO, dynamic triggers, and route APIs."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import (
    ACOParametersConfig,
    ObjectiveWeightsConfig,
    RoutingGraphConfig,
    Settings,
)
from backend.main import create_app
from backend.models.telemetry import BinSource, TelemetryIngest
from backend.optimization.aco import solve_aco
from backend.optimization.baseline import (
    solve_exact_enumeration,
    solve_fixed_order,
    solve_nearest_neighbor,
)
from backend.optimization.cost import GraphNode, RoutingGraph, validate_tour


def _sample_graph() -> RoutingGraph:
    depot = GraphNode("DEPOT", 0.0, 0.0)
    bins = [
        GraphNode("BIN_01", 1.2, 0.8),
        GraphNode("BIN_02", 2.4, 2.1),
        GraphNode("BIN_03", 3.5, 1.1),
        GraphNode("BIN_04", 2.8, -1.4),
        GraphNode("BIN_05", 0.9, -1.9),
    ]
    return RoutingGraph(depot=depot, bins=bins, graph_config=RoutingGraphConfig())


def test_graph_positive_symmetric_distances_and_validation() -> None:
    graph = _sample_graph()
    assert len(graph.node_ids()) == 6  # DEPOT + 5 bins
    for u in graph.node_ids():
        assert graph.distance(u, u) == 0.0
        for v in graph.node_ids():
            if u != v:
                assert graph.distance(u, v) > 0.0
                assert graph.distance(u, v) == pytest.approx(graph.distance(v, u))

    with pytest.raises(ValueError, match="symmetric"):
        RoutingGraph(
            depot=GraphNode("DEPOT", 0.0, 0.0),
            bins=[GraphNode("BIN_01", 1.0, 0.0)],
            graph_config=RoutingGraphConfig(
                explicit_distance_matrix_km={
                    "DEPOT": {"DEPOT": 0.0, "BIN_01": 1.0},
                    "BIN_01": {"DEPOT": 2.0, "BIN_01": 0.0},
                }
            ),
        )


def test_zero_and_single_eligible_bin_edge_cases() -> None:
    graph = _sample_graph()
    obj = ObjectiveWeightsConfig()
    aco_cfg = ACOParametersConfig()

    # Zero eligible bins
    fixed_zero = solve_fixed_order(
        graph=graph,
        eligible_ids=[],
        priorities={},
        snapshot_id="s0",
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    )
    aco_zero = solve_aco(
        graph=graph,
        eligible_ids=[],
        priorities={},
        snapshot_id="s0",
        reference_distance_km=fixed_zero.distance_km,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
    )
    assert fixed_zero.route == []
    assert aco_zero.result.route == []
    assert aco_zero.result.distance_km == 0.0
    assert aco_zero.result.objective_cost == 0.0
    assert aco_zero.convergence_history == []

    # One eligible bin
    fixed_one = solve_fixed_order(
        graph=graph,
        eligible_ids=["BIN_03"],
        priorities={"BIN_03": 0.72},
        snapshot_id="s1",
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    )
    aco_one = solve_aco(
        graph=graph,
        eligible_ids=["BIN_03"],
        priorities={"BIN_03": 0.72},
        snapshot_id="s1",
        reference_distance_km=fixed_one.distance_km,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
    )
    assert aco_one.result.route == ["DEPOT", "BIN_03", "DEPOT"]
    assert aco_one.result.visited_bins == 1
    assert aco_one.result.distance_km == fixed_one.distance_km


def test_aco_convergence_seed_reproducibility_and_exact_comparison() -> None:
    graph = _sample_graph()
    eligible = ["BIN_01", "BIN_02", "BIN_03", "BIN_04", "BIN_05"]
    priorities = {
        "BIN_01": 0.85,
        "BIN_02": 0.52,
        "BIN_03": 0.96,
        "BIN_04": 0.74,
        "BIN_05": 0.61,
    }
    obj = ObjectiveWeightsConfig()
    aco_cfg = ACOParametersConfig()

    fixed = solve_fixed_order(
        graph=graph,
        eligible_ids=eligible,
        priorities=priorities,
        snapshot_id="s5",
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    )
    nn = solve_nearest_neighbor(
        graph=graph,
        eligible_ids=eligible,
        priorities=priorities,
        snapshot_id="s5",
        reference_distance_km=fixed.distance_km,
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    )
    exact = solve_exact_enumeration(
        graph=graph,
        eligible_ids=eligible,
        priorities=priorities,
        snapshot_id="s5",
        reference_distance_km=fixed.distance_km,
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    )

    run1 = solve_aco(
        graph=graph,
        eligible_ids=eligible,
        priorities=priorities,
        snapshot_id="s5",
        reference_distance_km=fixed.distance_km,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
        seed=42,
    )
    run2 = solve_aco(
        graph=graph,
        eligible_ids=eligible,
        priorities=priorities,
        snapshot_id="s5",
        reference_distance_km=fixed.distance_km,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
        seed=42,
    )
    assert run1.result.route == run2.result.route
    assert run1.result.objective_cost == run2.result.objective_cost
    assert run1.convergence_history == run2.convergence_history
    assert len(run1.convergence_history) == 50

    # Global best cost monotonically non-increasing across iterations
    best_costs = [pt.best_cost for pt in run1.convergence_history]
    assert best_costs == sorted(best_costs, reverse=True)

    # Bounded optimization trace contains real ant tours & pheromone matrices
    assert run1.trace.node_ids == ["DEPOT", *eligible]
    assert run1.trace.candidate_routes_evaluated == 20 * 50
    assert len(run1.trace.sampled_iterations) == 20
    assert run1.trace.sampled_iterations[0].iteration == 1
    assert run1.trace.sampled_iterations[-1].iteration == 50
    for step in run1.trace.sampled_iterations:
        assert len(step.sampled_ant_tours) >= 1
        assert len(step.pheromone_matrix) == len(run1.trace.node_ids)
        assert step.min_pheromone >= aco_cfg.min_pheromone - 1e-4
        assert step.max_pheromone <= aco_cfg.max_pheromone + 1e-4
        for tour in step.sampled_ant_tours:
            validate_tour(tour, depot_id="DEPOT", eligible_ids=eligible)

    for res in (fixed, nn, exact, run1.result):
        validate_tour(res.route, depot_id="DEPOT", eligible_ids=eligible)

    # Multi-seed check against exact optimal (120 permutations)
    for seed in (7, 21, 42, 84, 128):
        out = solve_aco(
            graph=graph,
            eligible_ids=eligible,
            priorities=priorities,
            snapshot_id="s5",
            reference_distance_km=fixed.distance_km,
            objective_config=obj,
            aco_config=aco_cfg,
            vehicle_speed_kmh=18.0,
            seed=seed,
        )
        assert out.result.objective_cost >= exact.objective_cost - 1e-6
        assert out.result.objective_cost <= exact.objective_cost * 1.05


def test_priority_change_alters_selected_route_order() -> None:
    # Symmetric distance choices where BIN_A and BIN_B are equidistant from DEPOT
    # and have symmetric distance between them, isolating urgency-delay ordering.
    graph = RoutingGraph(
        depot=GraphNode("DEPOT", 0.0, 0.0),
        bins=[
            GraphNode("BIN_A", 2.0, 1.0),
            GraphNode("BIN_B", 2.0, -1.0),
        ],
        graph_config=RoutingGraphConfig(),
    )
    obj = ObjectiveWeightsConfig()
    aco_cfg = ACOParametersConfig(ants=20, iterations=30)

    # Case 1: BIN_B much higher priority -> DEPOT -> BIN_B -> BIN_A -> DEPOT
    p1 = {"BIN_A": 0.50, "BIN_B": 0.95}
    d_ref = solve_fixed_order(
        graph=graph,
        eligible_ids=["BIN_A", "BIN_B"],
        priorities=p1,
        snapshot_id="p1",
        objective_config=obj,
        vehicle_speed_kmh=18.0,
    ).distance_km
    res1 = solve_aco(
        graph=graph,
        eligible_ids=["BIN_A", "BIN_B"],
        priorities=p1,
        snapshot_id="p1",
        reference_distance_km=d_ref,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
        seed=42,
    ).result
    assert res1.route == ["DEPOT", "BIN_B", "BIN_A", "DEPOT"]

    # Case 2: Flip priorities so BIN_A is critical -> DEPOT -> BIN_A -> BIN_B -> DEPOT
    p2 = {"BIN_A": 0.95, "BIN_B": 0.50}
    res2 = solve_aco(
        graph=graph,
        eligible_ids=["BIN_A", "BIN_B"],
        priorities=p2,
        snapshot_id="p2",
        reference_distance_km=d_ref,
        objective_config=obj,
        aco_config=aco_cfg,
        vehicle_speed_kmh=18.0,
        seed=42,
    ).result
    assert res2.route == ["DEPOT", "BIN_A", "BIN_B", "DEPOT"]


def test_route_api_endpoints_and_offline_exclusion(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "route_api.db"),
        serial_port="",
        optimizer_debounce_sec=0.0,
    )
    with TestClient(create_app(settings_override=settings)) as client:
        # Before optimization -> 404
        assert client.get("/api/route/current").status_code == 404

        # Apply offline_bin scenario (BIN_03 offline, BIN_02 & BIN_04 eligible, BIN_05 low)
        scen_resp = client.post(
            "/api/simulation/scenario", json={"scenario": "offline_bin"}
        )
        assert scen_resp.status_code == 200

        # Also make physical BIN_01 critical
        client.app.state.telemetry_service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="R1",
                packet_id=1,
                distance_cm=8.5,  # 90.0% fill
                mq2_raw=710,
                rssi_dbm=-69.0,
            )
        )

        opt_resp = client.post("/api/route/optimize", json={"seed": 42})
        assert opt_resp.status_code == 200
        opt_data = opt_resp.json()
        assert opt_data["algorithm"] == "ACO"
        assert set(opt_data["eligible_bin_ids"]) == {"BIN_01", "BIN_02", "BIN_04"}
        assert opt_data["visited_bins"] == 3
        assert opt_data["route"][0] == "DEPOT" and opt_data["route"][-1] == "DEPOT"
        assert "BIN_03" not in opt_data["route"]
        assert "BIN_05" not in opt_data["route"]
        assert len(opt_data["convergence_history"]) == 50
        assert opt_data["candidate_routes_evaluated"] == 1000
        assert opt_data["aco_trace"] is not None
        assert len(opt_data["aco_trace"]["sampled_iterations"]) == 20

        excluded_map = {e["bin_id"]: e for e in opt_data["excluded_bins"]}
        assert excluded_map["BIN_03"]["status"] == "OFFLINE"
        assert excluded_map["BIN_05"]["status"] == "LOW"

        # GET /api/route/current matches
        curr_resp = client.get("/api/route/current")
        assert curr_resp.status_code == 200
        assert curr_resp.json()["snapshot_id"] == opt_data["snapshot_id"]

        # GET /api/route/comparison returns identical-snapshot algorithms + exact
        comp_resp = client.get("/api/route/comparison")
        assert comp_resp.status_code == 200
        comp = comp_resp.json()
        assert comp["snapshot_id"] == opt_data["snapshot_id"]
        assert [a["algorithm"] for a in comp["algorithms"]] == [
            "FIXED_ORDER",
            "NEAREST_NEIGHBOR",
            "ACO",
        ]
        assert comp["exact_optimal"]["algorithm"] == "EXACT_OPTIMAL"
        assert comp["all_bin_reference"]["algorithm"] == "ALL_BIN_FIXED"
        assert comp["all_bin_reference"]["visited_bins"] == 5
        assert comp["candidate_routes_evaluated"] == 1000
        assert comp["aco_trace"] is not None

        # Collection event on BIN_04 triggers recalculation & removes BIN_04 from eligible route
        col_resp = client.post("/api/collection/events", json={"bin_id": "BIN_04"})
        assert col_resp.status_code == 200
        updated = client.get("/api/route/current").json()
        assert "BIN_04" not in updated["eligible_bin_ids"]
        assert set(updated["eligible_bin_ids"]) == {"BIN_01", "BIN_02"}


def test_dynamic_debouncing_and_concurrent_run_serialization(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "debounce.db"),
        serial_port="",
        optimizer_debounce_sec=1.0,
    )
    with TestClient(create_app(settings_override=settings)) as client:
        routing = client.app.state.routing_service

        # Trigger initial optimization
        client.post("/api/simulation/scenario", json={"scenario": "normal_operation"})
        count_after_first = routing.optimization_count
        assert count_after_first == 1

        # Wait for debounce timer from normal_operation's remaining bins to flush if scheduled
        time.sleep(1.15)
        base_count = routing.optimization_count

        # Rapid burst of material changes inside 1.0s debounce window
        client.patch("/api/simulation/bins/BIN_02", json={"fill_percent": 82.0})
        client.patch("/api/simulation/bins/BIN_03", json={"fill_percent": 88.0})
        client.patch("/api/simulation/bins/BIN_04", json={"fill_percent": 91.0})

        # Should not have executed 3 separate synchronous optimizations yet
        assert routing.optimization_count == base_count
        time.sleep(1.15)
        # Debounced timer coalesced the burst into a single recalculation
        assert routing.optimization_count == base_count + 1
        curr = client.get("/api/route/current").json()
        assert set(curr["eligible_bin_ids"]) == {"BIN_02", "BIN_03", "BIN_04"}

        # Concurrent manual optimize calls serialize cleanly under _run_lock
        errors: list[Exception] = []

        def worker() -> None:
            try:
                routing.optimize_now(reason="concurrent_test")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors
        assert routing.optimization_count == base_count + 5
