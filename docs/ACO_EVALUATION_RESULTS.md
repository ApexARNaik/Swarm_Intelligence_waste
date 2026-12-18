# Measured SD-ACO vs. ACO & Baseline Evaluation Results

Generated from actual solver runs (`python -m backend.optimization.benchmark`) on 2026-12-18 04:49:24Z.
Configuration: `ants=20`, `iterations=50`, `alpha=1.0`, `beta=2.0`, `rho=0.3`, `tau_base=0.1`, `lambda=1.0`, `gamma=1.0`, `w_distance=0.7`, `w_urgency=0.3`, seeds=`[7, 21, 42, 84, 128]`.

| Scenario | Eligible | Conv. All-Bin Dist km | Fixed Cost (Dist) | NN Cost (Dist) | Exact Cost | Original ACO Mean Cost (Time ms) | SD-ACO Mean Cost (Min–Max, Time ms) | SD-ACO Opt Gap % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `all_critical_5_bins` | 5 | 14.46 | 0.8418 (14.46) | 0.8321 (14.26) | 0.8110 | 0.8110 (22.11) | 0.8110 (0.8110–0.8110, 22.55) | 0.00% |
| `distant_urgent_vs_nearby_medium` | 4 | 14.46 | 0.8487 (11.43) | 0.9539 (12.81) | 0.8487 | 0.8487 (18.34) | 0.8487 (0.8487–0.8487, 18.46) | 0.00% |
| `all_bins_requiring_collection` | 5 | 14.46 | 0.8459 (14.46) | 0.8346 (14.26) | 0.8164 | 0.8164 (22.48) | 0.8164 (0.8164–0.8164, 23.25) | 0.00% |
| `offline_bin_with_physical_eligible` | 3 | 14.46 | 0.8330 (10.30) | 0.8407 (10.44) | 0.8330 | 0.8330 (14.55) | 0.8330 (0.8330–0.8330, 14.43) | 0.00% |
| `elevated_gas_demand_driven` | 1 | 14.46 | 0.8500 (4.53) | 0.8500 (4.53) | 0.8500 | 0.8500 (0.01) | 0.8500 (0.8500–0.8500, 0.01) | 0.00% |

> Note: Conventional All-Bin Fixed visits all 5 bins regardless of fill status and is shown separately to illustrate demand-driven distance savings. Fair algorithm comparisons use identical eligible-bin snapshots and synthetic `SIMULATED_GRAPH` distances.
