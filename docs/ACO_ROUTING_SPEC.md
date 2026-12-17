# Ant Colony Optimization & Routing Specification

Single source of truth: [Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md](../Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md) (Sections 10–12, 18.3, 19).

---

## 1. Graph Formulation & Scope

- **Graph $G = (V, E)$**: One depot node (`DEPOT`) and $N$ registered smart-bin nodes (`BIN_01`–`BIN_05` by default).
- **Eligible Set $E_{\text{elig}} \subseteq V \setminus \{\text{DEPOT}\}$**: Bins that are online/fresh, have valid fill readings, and satisfy collection eligibility (`fill_percent >= 60%` or valid elevated MQ2 response). Offline, stale, unknown, and low-fill bins are excluded from the tour and reported with explicit exclusion reasons.
- **Distance Matrix**: Symmetric positive distances $d(u, v) = d(v, u) > 0$ for $u \neq v$ (`SIMULATED_GRAPH` Euclidean planar coordinates scaled to `km`, or explicit distance matrix in `configs/routing.yaml`).
- **Tour Validity**: Every non-empty tour starts and ends at `DEPOT`, visiting each node in $E_{\text{elig}}$ **exactly once**. For $|E_{\text{elig}}| = 0$, the solver returns an idle route (`[]`, zero distance, zero cost).
- **No Weight / Capacity Constraints**: Per PRD Section 12.8, no load cell is present; no fabricated waste weight or vehicle capacity constraint is applied.

---

## 2. Shared Objective Function

To evaluate **Fixed Order**, **Nearest Neighbor**, **ACO**, and **Exact Enumeration** fairly on the identical snapshot:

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

## 3. Custom Priority-Aware ACO Mathematics

Let sub-graph nodes be indexed $0$ (`DEPOT`) and $1 \dots m$ ($E_{\text{elig}}$).

1. **Directed Pheromone Matrix $\tau$**:
   Initialized to $\tau(i, j) = \tau_0 = 1.0$ for $i \neq j$. Directed edges $(i \to j)$ allow pheromones to learn priority-sensitive visit order rather than undirected cycle symmetry alone.
2. **Priority-Aware Heuristic $\eta$**:
   $$\eta(i, j) = \frac{\epsilon + \text{priority}[j]}{d(i, j) + \epsilon}$$
3. **Probabilistic State Transition**:
   At node $i$, an ant chooses unvisited eligible node $j \in \mathcal{U}$ with probability:
   $$P(i, j) = \frac{\tau(i, j)^\alpha \cdot \eta(i, j)^\beta}{\sum_{k \in \mathcal{U}} \tau(i, k)^\alpha \cdot \eta(i, k)^\beta}$$
   Default parameters: $\text{ants} = 20$, $\text{iterations} = 50$, $\alpha = 1.0$, $\beta = 2.0$.
4. **Evaporation & Reinforcement**:
   After all $M$ ants construct complete tours $\{R^{(1)}, \dots, R^{(M)}\}$ in an iteration:
   $$\tau(i, j) \leftarrow (1 - \rho) \cdot \tau(i, j) + \sum_{a=1}^{M} \Delta\tau^{(a)}(i, j)$$
   $$\Delta\tau^{(a)}(i, j) = \begin{cases} \dfrac{Q}{\max(\text{cost}(R^{(a)}), \, \epsilon)} & \text{if directed edge } (i, j) \in R^{(a)} \\ 0 & \text{otherwise} \end{cases}$$
   with $\rho = 0.3$, $Q = 1.0$, clamped to $[\tau_{\min}, \tau_{\max}] = [0.01, 10.0]$.

---

## 4. Pseudocode

```text
ALGORITHM PriorityAwareACO(graph, eligible_bins, priorities, params, seed):
  if |eligible_bins| == 0: return IDLE_ROUTE([], cost=0)
  if |eligible_bins| == 1: return [DEPOT, eligible_bins[0], DEPOT]

  rng <- Random(seed)
  tau[i, j] <- initial_pheromone for all i != j
  eta[i, j] <- (eps + priorities[j]) / (graph.dist(i, j) + eps)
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

  return global_best, history
```

---

## 5. Experimental Methodology

1. **Identical Snapshots**: Fixed Order, Nearest Neighbor, ACO, and Exact Permutation Enumeration ($|E_{\text{elig}}| \le 7$) all receive the exact same `eligible_bins`, `priorities`, `RoutingGraph`, and $D_{\text{ref}}$.
2. **Multi-Seed Evaluation**: Execute ACO across multiple deterministic seeds (e.g., `7, 21, 42, 84, 128`) and report mean, min, max, standard deviation of `objective_cost`, mean `distance_km`, mean `urgency_delay_score`, mean `computation_ms`, and optimality gap relative to `EXACT_OPTIMAL`.
3. **Honest Trade-Off Reporting**: A route with slightly longer distance can achieve a lower total objective cost by servicing critical/high-priority bins earlier. No assumption is made that ACO strictly beats every baseline on every snapshot.
4. **Dynamic Triggers & Debouncing**: Routes automatically recalculate when eligibility changes, criticality is reached, priority changes by $\ge 0.05$, connectivity changes (`OFFLINE`/`STALE` vs. online), a collection event occurs, or the operator requests optimization, serialized under a lock and debounced over `debounce_sec`.
