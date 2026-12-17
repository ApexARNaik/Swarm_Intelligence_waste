# Measured ACO vs. Baseline Evaluation Results

Generated from actual solver runs (`python -m backend.optimization.benchmark`) on 2026-12-17 19:34:59Z.
Configuration: `ants=20`, `iterations=50`, `alpha=1.0`, `beta=2.0`, `rho=0.3`, `w_distance=0.7`, `w_urgency=0.3`, seeds=`[7, 21, 42, 84, 128]`.

| Scenario | Eligible Bins | Fixed Cost (Dist km) | Nearest Neighbor Cost (Dist km) | Exact Optimal Cost (Route) | ACO Mean Cost (Min–Max) | ACO Mean Dist km | ACO Mean Time ms | Opt Gap % |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| `all_critical_5_bins` | 5 | 0.8361 (11.36) | 0.8361 (11.36) | 0.8361 (`DEPOT -> BIN_01 -> BIN_02 -> BIN_03 -> BIN_04 -> BIN_05 -> DEPOT`) | 0.8361 (0.8361–0.8361) | 11.36 | 44.54 | 0.00% |
| `distant_urgent_vs_nearby_medium` | 4 | 0.8222 (10.42) | 0.8222 (10.42) | 0.8222 (`DEPOT -> BIN_01 -> BIN_02 -> BIN_03 -> BIN_04 -> DEPOT`) | 0.8222 (0.8222–0.8222) | 10.42 | 30.54 | 0.00% |
| `all_bins_requiring_collection` | 5 | 0.8407 (11.36) | 0.8407 (11.36) | 0.8407 (`DEPOT -> BIN_01 -> BIN_02 -> BIN_03 -> BIN_04 -> BIN_05 -> DEPOT`) | 0.8407 (0.8407–0.8407) | 11.36 | 27.02 | 0.00% |
| `offline_bin_with_physical_eligible` | 3 | 0.8112 (9.86) | 0.8112 (9.86) | 0.8112 (`DEPOT -> BIN_01 -> BIN_02 -> BIN_04 -> DEPOT`) | 0.8112 (0.8112–0.8112) | 9.86 | 15.70 | 0.00% |

> Note: All distances are synthetic `SIMULATED_GRAPH` distances for comparative algorithm evaluation only.
