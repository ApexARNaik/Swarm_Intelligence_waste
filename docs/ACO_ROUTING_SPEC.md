# Ant Colony Optimization & Sensor-Driven Pheromone ACO (SD-ACO) Specification

Single source of truth: [Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md](../Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md) (Sections 10–12, 18.3, 19).  
Measured experimental runs: [ACO_EVALUATION_RESULTS.md](ACO_EVALUATION_RESULTS.md).

---

## 1. Graph Formulation & Scope

- **Graph $G = (V, E)$**: One depot node (`DEPOT`) and $N$ registered smart-bin nodes (`BIN_01`–`BIN_05` by default).
- **Eligible Set $E_{\text{elig}} \subseteq V \setminus \{\text{DEPOT}\}$**: Bins that are online/fresh, have valid fill readings, and satisfy collection eligibility (`fill_percent >= 60%` or valid elevated gas response). Offline, stale, unknown, and low-fill bins receive zero sensor attraction ($S_j = 0$) in routing and are excluded from the tour with explicit exclusion reasons.
- **Distance Matrix**: Symmetric positive distances $d(u, v) = d(v, u) > 0$ for $u \neq v$ (`SIMULATED_GRAPH` Euclidean planar coordinates scaled to `km`, or explicit distance matrix in `configs/routing.yaml`).
- **Tour Validity**: Every non-empty tour starts and ends at `DEPOT`, visiting each node in $E_{\text{elig}}$ **exactly once**. For $|E_{\text{elig}}| = 0$, solvers return an idle route (`[]`, zero distance, zero cost).
- **No Weight / Capacity Constraints**: Per PRD Section 12.8, no load cell is present; no fabricated waste weight or vehicle capacity constraint is applied.

---

## 2. Shared Objective Function

To evaluate **Eligible Fixed Order**, **Nearest Neighbor**, **Original Priority-Aware ACO**, **SD-ACO**, and **Exact Enumeration** fairly on the identical snapshot (with **Conventional All-Bin Fixed** reported separately):

1. **Reference Distance $D_{\text{ref}}$**: Total tour distance of the deterministic Fixed-Order tour over $E_{\text{elig}}$ (guarded by $\epsilon = 10^{-6}$).
2. **Total Tour Distance $D$**:
   $$D(R) = \sum_{k=0}^{|R|-2} d(R_k, R_{k+1})$$
3. **Cumulative Arrival Distance $L_j$**: Distance travelled from `DEPOT` along tour $R$ upon arriving at bin $j \in E_{\text{elig}}$.
4. **Priority-Weighted Arrival Delay $U$**:
   $$U(R) = \frac{\sum_{j \in E_{\text{elig}}} \text{priority}[j] \cdot L_j}{D_{\text{ref}} \cdot \max\left(\sum_{j \in E_{\text{elig}}} \text{priority}[j], \, \epsilon\right)}$$
   $U$ penalizes servicing high-priority bins late in the tour, distinguishing urgent ordering even when every eligible bin must be visited.
5. **Combined Normalized Objective Cost**:
   $$\text{cost}(R) = w_{\text{distance}} \cdot \frac{D(R)}{D_{\text{ref}}} + w_{\text{urgency}} \cdot U(R)$$
   Default weights: $w_{\text{distance}} = 0.70$, $w_{\text{urgency}} = 0.30$.
6. **Estimated Travel Time**:
   $$T_{\text{min}}(R) = \frac{60 \cdot D(R)}{v_{\text{demo}}}$$
   where $v_{\text{demo}} = 18.0\text{ km/h}$ by default.

---

## 3. Sensor-Driven Pheromone ACO (SD-ACO) vs. Original ACO

**SD-ACO** is a project-specific ACO variant designed so smart bins act as digital pheromone emitters driven by live sensor urgency:

1. **Priority Score & Sensor Attraction ($S_j$)**:
   $$\text{Priority}_j = 0.80 F_j + 0.15 G_j + 0.05 A_j$$
   $$S_j = \text{Priority}_j^\gamma \qquad (\gamma = 1.0\text{ default, configurable})$$
   where $F_j = \text{fill}_j / 100$, $G_j$ is the elevated relative gas factor, and $A_j$ is normalized time since last collection.

2. **Pheromone Matrix Initialization ($\tau_{\text{initial}}$)**:
   - **Original ACO (`ACO`)**: Uniform initialization $\tau_{\text{initial}}(i, j) = \tau_0 = 1.0$ for $i \neq j$.
   - **Proposed SD-ACO (`SD_ACO`)**: Destination-priority-dependent initialization for every allowed directed edge:
     $$\tau_{\text{initial}}(i, j) = \tau_{\text{base}} + \lambda \cdot S_j \quad (\text{for bin } j \in E_{\text{elig}}), \qquad \tau_{\text{initial}}(i, 0) = \tau_{\text{base}} \quad (\text{return to DEPOT})$$
     Defaults in `configs/routing.yaml`: $\tau_{\text{base}} = 0.1$, $\lambda = 1.0$, $\gamma = 1.0$. Sensor attraction sets initial edge pheromone (not historical vehicle visit count) and is distinct from subsequent pheromone reinforcement across iterations.

3. **Heuristic Function ($\eta$) — Avoiding Priority Double-Counting**:
   - **Original ACO (`ACO`)**: $\eta_{\text{orig}}(i, j) = \dfrac{\epsilon + \text{priority}[j]}{d(i, j) + \epsilon}$.
   - **Proposed SD-ACO (`SD_ACO`)**: Pure inverse-distance heuristic so priority urgency is injected cleanly via $\tau_{\text{initial}}$ and evaluated in the objective without being counted twice inside the local transition:
     $$\eta_{\text{sd}}(i, j) = \frac{1}{d(i, j) + \epsilon}$$

4. **Probabilistic State Transition**:
   At node $i$, an ant chooses unvisited eligible node $j \in \mathcal{U}$ with probability:
   $$P(i, j) = \frac{\tau(i, j)^\alpha \cdot \eta(i, j)^\beta}{\sum_{k \in \mathcal{U}} \tau(i, k)^\alpha \cdot \eta(i, k)^\beta}$$
   Default parameters: $\text{ants} = 20$, $\text{iterations} = 50$, $\alpha = 1.0$, $\beta = 2.0$.

5. **Evaporation & Reinforcement**:
   After all $M$ ants construct complete tours $\{R^{(1)}, \dots, R^{(M)}\}$ in an iteration:
   $$\tau(i, j) \leftarrow (1 - \rho) \cdot \tau(i, j) + \sum_{a=1}^{M} \Delta\tau^{(a)}(i, j)$$
   $$\Delta\tau^{(a)}(i, j) = \begin{cases} \dfrac{Q}{\max(\text{cost}(R^{(a)}), \, \epsilon)} & \text{if directed edge } (i, j) \in R^{(a)} \\ 0 & \text{otherwise} \end{cases}$$
   with $\rho = 0.3$, $Q = 1.0$, clamped to $[\tau_{\min}, \tau_{\max}] = [0.01, 10.0]$.

---

## 4. SD-ACO Pseudocode

```text
ALGORITHM SensorDrivenACO(graph, eligible_bins, priorities, params, seed):
  if |eligible_bins| == 0: return IDLE_ROUTE([], cost=0)
  for b in eligible_bins:
    S[b] <- priorities[b] ^ params.gamma
  if |eligible_bins| == 1:
    return EvaluateObjective(graph, [DEPOT, eligible_bins[0], DEPOT])

  rng <- Random(seed)
  for each node pair (i, j), i != j:
    if j == DEPOT:
      tau[i, j] <- params.tau_base
    else:
      tau[i, j] <- params.tau_base + params.lambda_sensor * S[j]
      eta[i, j] <- 1.0 / (graph.dist(i, j) + eps)
  tau <- clip(tau, tau_min, tau_max) with zero diagonal
  global_best <- null
  history <- []

  for iter in 1 .. params.iterations:
    ant_tours <- []
    iter_best <- null
    for ant in 1 .. params.ants:
      curr <- DEPOT
      unvisited <- set(eligible_bins)
      tour <- [DEPOT]
      while unvisited not empty:
        weights <- [tau[curr, j]^alpha * eta[curr, j]^beta for j in unvisited]
        next_node <- sample_proportional(unvisited, weights, rng)
        tour.append(next_node)
        unvisited.remove(next_node)
        curr <- next_node
      tour.append(DEPOT)

      eval <- EvaluateObjective(graph, tour, priorities, D_ref)
      ant_tours.append((tour, eval))
      iter_best <- min_by_cost(iter_best, eval)
      global_best <- min_by_cost(global_best, eval)

    tau <- (1 - rho) * tau
    for (tour, eval) in ant_tours:
      delta <- Q / max(eval.cost, eps)
      for edge (u, v) in tour:
        tau[u, v] <- tau[u, v] + delta
    tau <- clip(tau, tau_min, tau_max)
    history.append((iter, iter_best.cost, global_best.cost))

  return global_best, history, S, tau_initial
```

---

## 5. System Data Flow & Experimental Methodology

1. **Dynamic Sensor Feedback**: Sensor updates (physical LoRa serial or simulated) recompute priority & attraction $S_j$ -> update eligibility -> debounce & serialize a routing run initialized from current $S_j$ -> persist `SD_ACO`, `ACO`, `FIXED_ORDER`, `NEAREST_NEIGHBOR`, `ALL_BIN_FIXED`, and `EXACT_OPTIMAL` snapshots -> surface trace and route to React dashboard.
2. **5-Algorithm Snapshot Benchmark**: Compare Conventional Fixed (All Bins, separate reference), Eligible-Only Fixed Order, Nearest Neighbor, Original Priority-Aware ACO, SD-ACO, and Exact Permutation Enumeration ($|E_{\text{elig}}| \le 7$) over deterministic seeds `[7, 21, 42, 84, 128]`.
3. **Honest Reporting**: Measured outputs are recorded in [`docs/ACO_EVALUATION_RESULTS.md`](ACO_EVALUATION_RESULTS.md) without assuming SD-ACO strictly outperforms original ACO on every scenario.
