"""Reproducible multi-seed benchmark comparing Conventional All-Bin, Fixed Order, Nearest Neighbor, Original ACO, SD-ACO, and Exact Optimal."""

from __future__ import annotations

import statistics
from datetime import datetime, timezone

from backend.config import (
    PROJECT_ROOT,
    Settings,
    load_bins_config,
    load_routing_config,
    load_scenarios_config,
)
from backend.models.telemetry import BinSource, GasIndicator
from backend.optimization.aco import solve_aco, solve_sd_aco
from backend.optimization.baseline import (
    solve_exact_enumeration,
    solve_fixed_order,
    solve_nearest_neighbor,
)
from backend.optimization.cost import GraphNode, RoutingGraph
from backend.services.priority import evaluate_bin_priority

SEEDS = [7, 21, 42, 84, 128]


def run_benchmark() -> str:
    """Evaluate all algorithms across scenarios and seeds using real solver outputs."""
    settings = Settings()
    bins_cfg = load_bins_config(settings)
    routing_cfg = load_routing_config(settings)
    scenarios_cfg = load_scenarios_config(settings)

    depot = GraphNode(
        node_id=str(bins_cfg.depot.get("id", "DEPOT")),
        location_x=float(bins_cfg.depot.get("location_x", 0.0)),
        location_y=float(bins_cfg.depot.get("location_y", 0.0)),
    )
    bin_nodes = [
        GraphNode(node_id=b.bin_id, location_x=b.location_x, location_y=b.location_y)
        for b in bins_cfg.bins
    ]
    graph = RoutingGraph(
        depot=depot,
        bins=bin_nodes,
        graph_config=routing_cfg.graph,
    )

    now = datetime.now(timezone.utc)
    speed = routing_cfg.graph.demo_vehicle_speed_kmh
    obj_cfg = routing_cfg.objective
    aco_cfg = routing_cfg.aco
    sd_cfg = routing_cfg.sd_aco

    case_specs = [
        (
            "all_critical_5_bins",
            {"fill": 90.0, "gas": GasIndicator.ELEVATED, "online": True},
            "all_critical",
        ),
        (
            "distant_urgent_vs_nearby_medium",
            {"fill": 65.0, "gas": GasIndicator.NORMAL, "online": True},
            "distant_urgent_vs_nearby_medium",
        ),
        (
            "all_bins_requiring_collection",
            {"fill": 88.0, "gas": GasIndicator.NORMAL, "online": True},
            "all_bins_requiring_collection",
        ),
        (
            "offline_bin_with_physical_eligible",
            {"fill": 76.0, "gas": GasIndicator.NORMAL, "online": True},
            "offline_bin",
        ),
        (
            "elevated_gas_demand_driven",
            {"fill": 35.0, "gas": GasIndicator.NORMAL, "online": True},
            "elevated_gas_response",
        ),
    ]

    lines: list[str] = [
        "# Measured SD-ACO vs. ACO & Baseline Evaluation Results",
        "",
        f"Generated from actual solver runs (`python -m backend.optimization.benchmark`) on {now.strftime('%Y-%m-%d %H:%M:%SZ')}.",
        f"Configuration: `ants={aco_cfg.ants}`, `iterations={aco_cfg.iterations}`, "
        f"`alpha={aco_cfg.alpha}`, `beta={aco_cfg.beta}`, `rho={aco_cfg.evaporation_rho}`, "
        f"`tau_base={sd_cfg.tau_base}`, `lambda={sd_cfg.lambda_sensor}`, `gamma={sd_cfg.gamma}`, "
        f"`w_distance={obj_cfg.w_distance}`, `w_urgency={obj_cfg.w_urgency}`, seeds=`{SEEDS}`.",
        "",
        "| Scenario | Eligible | Conv. All-Bin Dist km | Fixed Cost (Dist) | NN Cost (Dist) | Exact Cost | Original ACO Mean Cost (Time ms) | SD-ACO Mean Cost (Min–Max, Time ms) | SD-ACO Opt Gap % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    all_ids = sorted(b.bin_id for b in bins_cfg.bins)

    for case_name, phys_state, scen_name in case_specs:
        scen = scenarios_cfg.scenarios[scen_name]
        eligible_ids: list[str] = []
        priorities: dict[str, float] = {}
        all_priorities: dict[str, float] = {}

        p_eval = evaluate_bin_priority(
            fill_percent=phys_state["fill"],
            fill_valid=True,
            gas_indicator=phys_state["gas"],
            mq2_valid=True,
            last_seen=now,
            last_service_at=None,
            now=now,
            is_stale=not phys_state["online"],
            is_online=phys_state["online"],
            thresholds=bins_cfg.status_thresholds,
            priority_config=bins_cfg.eligibility_and_priority,
            attraction_gamma=sd_cfg.gamma,
        )
        all_priorities["BIN_01"] = p_eval.priority
        if p_eval.eligible:
            eligible_ids.append("BIN_01")
            priorities["BIN_01"] = p_eval.priority

        for b_cfg in bins_cfg.bins:
            if b_cfg.source != BinSource.SIMULATED.value:
                continue
            ovr = scen.bins[b_cfg.bin_id]
            online = True if ovr.online is None else ovr.online
            fill = ovr.fill_percent if ovr.fill_percent is not None else b_cfg.initial_fill_percent
            gas = GasIndicator(ovr.gas_indicator) if ovr.gas_indicator else GasIndicator.NORMAL
            ev = evaluate_bin_priority(
                fill_percent=fill,
                fill_valid=True,
                gas_indicator=gas,
                mq2_valid=True,
                last_seen=now,
                last_service_at=None,
                now=now,
                is_stale=False,
                is_online=online,
                thresholds=bins_cfg.status_thresholds,
                priority_config=bins_cfg.eligibility_and_priority,
                attraction_gamma=sd_cfg.gamma,
            )
            all_priorities[b_cfg.bin_id] = ev.priority
            if ev.eligible:
                eligible_ids.append(b_cfg.bin_id)
                priorities[b_cfg.bin_id] = ev.priority

        eligible_ids.sort()
        snap_id = f"bench-{case_name}"
        fixed = solve_fixed_order(
            graph=graph,
            eligible_ids=eligible_ids,
            priorities=priorities,
            snapshot_id=snap_id,
            objective_config=obj_cfg,
            vehicle_speed_kmh=speed,
        )
        d_ref = fixed.distance_km
        conv_all = solve_fixed_order(
            graph=graph,
            eligible_ids=all_ids,
            priorities=all_priorities,
            snapshot_id=snap_id,
            objective_config=obj_cfg,
            vehicle_speed_kmh=speed,
            reference_distance_km=d_ref if d_ref > 0 else None,
        )
        nn = solve_nearest_neighbor(
            graph=graph,
            eligible_ids=eligible_ids,
            priorities=priorities,
            snapshot_id=snap_id,
            reference_distance_km=d_ref,
            objective_config=obj_cfg,
            vehicle_speed_kmh=speed,
        )
        exact = solve_exact_enumeration(
            graph=graph,
            eligible_ids=eligible_ids,
            priorities=priorities,
            snapshot_id=snap_id,
            reference_distance_km=d_ref,
            objective_config=obj_cfg,
            vehicle_speed_kmh=speed,
        )

        orig_runs = [
            solve_aco(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snap_id,
                reference_distance_km=d_ref,
                objective_config=obj_cfg,
                aco_config=aco_cfg,
                vehicle_speed_kmh=speed,
                seed=seed,
            ).result
            for seed in SEEDS
        ]
        sd_runs = [
            solve_sd_aco(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snap_id,
                reference_distance_km=d_ref,
                objective_config=obj_cfg,
                aco_config=aco_cfg,
                sd_aco_config=sd_cfg,
                vehicle_speed_kmh=speed,
                seed=seed,
            ).result
            for seed in SEEDS
        ]

        orig_mean = statistics.mean(r.objective_cost for r in orig_runs)
        orig_ms = statistics.mean(r.computation_ms for r in orig_runs)

        sd_costs = [r.objective_cost for r in sd_runs]
        sd_mean = statistics.mean(sd_costs)
        sd_ms = statistics.mean(r.computation_ms for r in sd_runs)
        opt_gap = (
            100.0 * (sd_mean - exact.objective_cost) / max(exact.objective_cost, 1e-9)
        )

        lines.append(
            f"| `{case_name}` | {len(eligible_ids)} | "
            f"{conv_all.distance_km:.2f} | "
            f"{fixed.objective_cost:.4f} ({fixed.distance_km:.2f}) | "
            f"{nn.objective_cost:.4f} ({nn.distance_km:.2f}) | "
            f"{exact.objective_cost:.4f} | "
            f"{orig_mean:.4f} ({orig_ms:.2f}) | "
            f"{sd_mean:.4f} ({min(sd_costs):.4f}–{max(sd_costs):.4f}, {sd_ms:.2f}) | "
            f"{opt_gap:.2f}% |"
        )

    lines.extend(
        [
            "",
            "> Note: Conventional All-Bin Fixed visits all 5 bins regardless of fill status and is shown separately to illustrate demand-driven distance savings. Fair algorithm comparisons use identical eligible-bin snapshots and synthetic `SIMULATED_GRAPH` distances.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    report = run_benchmark()
    out_path = PROJECT_ROOT / "docs" / "ACO_EVALUATION_RESULTS.md"
    out_path.write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
