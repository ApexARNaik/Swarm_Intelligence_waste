# Measured SD-ACO vs. ACO & Baseline Evaluation Results

Generated from actual solver runs (`python -m backend.optimization.benchmark`) on 2026-12-18 04:39:12Z.
Configuration: `ants=20`, `iterations=50`, `alpha=1.0`, `beta=2.0`, `rho=0.3`, `tau_base=0.1`, `lambda=1.0`, `gamma=1.0`, `w_distance=0.7`, `w_urgency=0.3`, seeds=`[7, 21, 42, 84, 128]`.

| Scenario | Eligible | Conv. All-Bin Dist km | Fixed Cost (Dist) | NN Cost (Dist) | Exact Cost | Original ACO Mean Cost (Time ms) | SD-ACO Mean Cost (Min–Max, Time ms) | SD-ACO Opt Gap % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `all_critical_5_bins` | 5 | 11.36 | 0.8361 (11.36) | 0.8361 (11.36) | 0.8361 | 0.8361 (27.44) | 0.8361 (0.8361–0.8361, 27.35) | 0.00% |
| `distant_urgent_vs_nearby_medium` | 4 | 11.36 | 0.8222 (10.42) | 0.8222 (10.42) | 0.8222 | 0.8222 (24.00) | 0.8222 (0.8222–0.8222, 25.98) | 0.00% |
| `all_bins_requiring_collection` | 5 | 11.36 | 0.8407 (11.36) | 0.8407 (11.36) | 0.8407 | 0.8407 (46.56) | 0.8407 (0.8407–0.8407, 54.85) | 0.00% |
| `offline_bin_with_physical_eligible` | 3 | 11.36 | 0.8112 (9.86) | 0.8112 (9.86) | 0.8112 | 0.8112 (23.70) | 0.8112 (0.8112–0.8112, 28.53) | 0.00% |
| `elevated_gas_demand_driven` | 1 | 11.36 | 0.8500 (6.26) | 0.8500 (6.26) | 0.8500 | 0.8500 (0.01) | 0.8500 (0.8500–0.8500, 0.01) | 0.00% |

> Note: Conventional All-Bin Fixed visits all 5 bins regardless of fill status and is shown separately to illustrate demand-driven distance savings. Fair algorithm comparisons use identical eligible-bin snapshots and synthetic `SIMULATED_GRAPH` distances.
