import { useEffect, useMemo, useState } from "react";
import { Pause, Play, RotateCcw, Sparkles } from "lucide-react";
import type {
  BinDetail,
  RouteComparisonResponse,
  RouteCurrentResponse,
} from "../types/api";
import { algorithmLabel, percentImprovement } from "../utils/format";

interface SwarmIntelligenceViewProps {
  bins: BinDetail[];
  currentRoute: RouteCurrentResponse | null;
  comparison: RouteComparisonResponse | null;
  busy: boolean;
  onOptimizeWithSeed: (seed?: number) => void;
}

export function SwarmIntelligenceView({
  bins,
  currentRoute,
  comparison,
  busy,
  onOptimizeWithSeed,
}: SwarmIntelligenceViewProps) {
  const [seedInput, setSeedInput] = useState<string>("42");
  // stepIdx === -1 shows Step 0 initial sensor-driven pheromone matrix when available
  const [stepIdx, setStepIdx] = useState<number>(-1);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [antPhase, setAntPhase] = useState<number>(0);

  const trace = comparison?.aco_trace ?? currentRoute?.aco_trace ?? null;
  const sampled = trace?.sampled_iterations ?? [];
  const hasInitialMatrix = Boolean(trace?.initial_pheromone_matrix?.length);

  const minSliderIdx = hasInitialMatrix ? -1 : 0;
  const safeStepIdx =
    sampled.length > 0
      ? Math.max(minSliderIdx, Math.min(stepIdx, sampled.length - 1))
      : minSliderIdx;
  const isInitialStep = safeStepIdx === -1 && hasInitialMatrix;
  const activeStep = safeStepIdx >= 0 ? (sampled[safeStepIdx] ?? null) : null;

  const sdParams =
    comparison?.sd_aco_parameters ?? currentRoute?.parameters ?? {};
  const antsCount = Number(sdParams.ants ?? comparison?.aco_parameters?.ants ?? 20);
  const iterationsCount = Number(
    sdParams.iterations ?? comparison?.aco_parameters?.iterations ?? 50
  );
  const tauBase = Number(sdParams.tau_base ?? 0.1);
  const lambdaSensor = Number(sdParams.lambda_sensor ?? 1.0);
  const gammaVal = Number(sdParams.gamma ?? 1.0);
  const alphaVal = Number(sdParams.alpha ?? 1.0);
  const betaVal = Number(sdParams.beta ?? 2.0);
  const rhoVal = Number(sdParams.evaporation_rate ?? 0.3);

  const evaluatedCount =
    comparison?.candidate_routes_evaluated ??
    currentRoute?.candidate_routes_evaluated ??
    0;

  // Advance iteration playback automatically when playing
  useEffect(() => {
    if (!playing || sampled.length === 0) return;
    const stepDurationMs = Math.max(250, 950 / speed);
    const id = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev >= sampled.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, stepDurationMs);
    return () => window.clearInterval(id);
  }, [playing, sampled.length, speed]);

  // Smoothly animate ant particles along real sampled candidate tours
  useEffect(() => {
    if (!activeStep || activeStep.sampled_ant_tours.length === 0) return;
    if (!playing) {
      setAntPhase(0.45);
      return;
    }
    let rafId = 0;
    const startTs = performance.now();
    const cycleMs = Math.max(300, 900 / speed);

    const tick = (now: number) => {
      const elapsed = (now - startTs) % cycleMs;
      setAntPhase(elapsed / cycleMs);
      rafId = window.requestAnimationFrame(tick);
    };
    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [playing, speed, activeStep]);

  const handleRun = () => {
    const parsed = Number.parseInt(seedInput, 10);
    setStepIdx(hasInitialMatrix ? -1 : 0);
    setPlaying(false);
    onOptimizeWithSeed(Number.isNaN(parsed) ? undefined : parsed);
  };

  const handleReplay = () => {
    setStepIdx(hasInitialMatrix ? -1 : 0);
    setPlaying(true);
  };

  // Spatial layout for SD-ACO pheromone & ant-particle canvas
  const vizWidth = 620;
  const vizHeight = 320;
  const vizPad = 54;

  const nodePositions = useMemo(() => {
    const coords = new Map<string, { x: number; y: number }>();
    const pts = [
      { id: "DEPOT", x: 0, y: 0 },
      ...bins.map((b) => ({ id: b.bin_id, x: b.location_x, y: b.location_y })),
    ];
    const halfX = Math.max(2.6, ...pts.map((p) => Math.abs(p.x) + 0.5));
    const halfY = Math.max(2.4, ...pts.map((p) => Math.abs(p.y) + 0.5));
    const minX = -halfX;
    const maxX = halfX;
    const minY = -halfY;
    const maxY = halfY;
    const spanX = Math.max(maxX - minX, 1);
    const spanY = Math.max(maxY - minY, 1);

    for (const p of pts) {
      coords.set(p.id, {
        x: vizPad + ((p.x - minX) / spanX) * (vizWidth - 2 * vizPad),
        y: vizHeight - vizPad - ((p.y - minY) / spanY) * (vizHeight - 2 * vizPad),
      });
    }
    return coords;
  }, [bins]);

  if (!comparison && !currentRoute) {
    return (
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <Sparkles size={17} color="#15803d" />
              Swarm Intelligence — Sensor-Driven ACO (SD-ACO)
            </h2>
            <span className="panel-subtitle">
              Run an optimization snapshot to inspect sensor attractions, initial pheromone matrices, ant exploration, and convergence.
            </span>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={handleRun}
          >
            <Play size={14} />
            Run SD-ACO Optimization
          </button>
        </div>
        <p className="muted-note">
          No optimization run recorded yet. Click <strong>Run SD-ACO Optimization</strong> or
          apply a simulation scenario first.
        </p>
      </div>
    );
  }

  const algos = comparison?.algorithms ?? [];
  const convRef = comparison?.all_bin_reference ?? null;
  const exactRef = comparison?.exact_optimal ?? null;

  const fixedAlgo = algos.find((a) => a.algorithm === "FIXED_ORDER") ?? null;
  const nnAlgo = algos.find((a) => a.algorithm === "NEAREST_NEIGHBOR") ?? null;
  const origAcoAlgo = algos.find((a) => a.algorithm === "ACO") ?? null;
  const sdAcoAlgo = algos.find((a) => a.algorithm === "SD_ACO") ?? null;
  const activeAco = sdAcoAlgo ?? origAcoAlgo;

  const bestDist = algos.length > 0 ? Math.min(...algos.map((a) => a.distance_km)) : 0;
  const bestDelay =
    algos.length > 0 ? Math.min(...algos.map((a) => a.urgency_delay_score)) : 0;
  const bestCost = algos.length > 0 ? Math.min(...algos.map((a) => a.objective_cost)) : 0;

  const maxDist = Math.max(...algos.map((a) => a.distance_km), 0.01);
  const maxDelay = Math.max(...algos.map((a) => a.urgency_delay_score), 0.01);
  const maxObjCost = Math.max(...algos.map((a) => a.objective_cost), 0.01);

  const hasEligible = (comparison?.eligible_bin_ids.length ?? 0) > 0;
  const costImpVsFixed =
    fixedAlgo && activeAco && hasEligible
      ? percentImprovement(fixedAlgo.objective_cost, activeAco.objective_cost)
      : null;
  const costImpVsNn =
    nnAlgo && activeAco && hasEligible
      ? percentImprovement(nnAlgo.objective_cost, activeAco.objective_cost)
      : null;
  const costImpVsOrigAco =
    origAcoAlgo && sdAcoAlgo && hasEligible
      ? percentImprovement(origAcoAlgo.objective_cost, sdAcoAlgo.objective_cost)
      : null;
  const distSavedVsConventional =
    convRef && activeAco && convRef.distance_km > 0
      ? percentImprovement(convRef.distance_km, activeAco.distance_km)
      : null;

  // Displayed pheromone matrix (Step 0 initial sensor-driven OR active iteration)
  const displayedMatrix = isInitialStep
    ? trace?.initial_pheromone_matrix ?? null
    : activeStep?.pheromone_matrix ?? null;

  let dispMinTau = activeStep?.min_pheromone ?? tauBase;
  let dispMaxTau = activeStep?.max_pheromone ?? tauBase + lambdaSensor;
  if (displayedMatrix) {
    const vals: number[] = [];
    displayedMatrix.forEach((row, i) =>
      row.forEach((val, j) => {
        if (i !== j) vals.push(val);
      })
    );
    if (vals.length > 0) {
      dispMinTau = Math.min(...vals);
      dispMaxTau = Math.max(...vals);
    }
  }

  // Dual Convergence Chart prep: SD-ACO vs Original ACO
  const sdConv =
    comparison?.sd_aco_convergence_history ?? currentRoute?.convergence_history ?? [];
  const origConv = comparison?.aco_convergence_history ?? [];
  const primaryConv = sdConv.length > 0 ? sdConv : origConv;

  const chartW = 540;
  const chartH = 220;
  const padL = 48;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  let minConv = 0;
  let maxConv = 1;
  const allConvVals = [
    ...sdConv.flatMap((c) => [c.best_cost, c.iteration_best_cost]),
    ...origConv.map((c) => c.best_cost),
  ];
  if (allConvVals.length > 0) {
    minConv = Math.min(...allConvVals);
    maxConv = Math.max(...allConvVals);
    if (maxConv - minConv < 1e-5) {
      minConv = Math.max(0, minConv - 0.05);
      maxConv = maxConv + 0.05;
    }
  }
  const convLen = Math.max(sdConv.length, origConv.length);
  const mapConvX = (idx: number) =>
    convLen <= 1 ? padL : padL + (idx / (convLen - 1)) * (chartW - padL - padR);
  const mapConvY = (val: number) =>
    padT +
    ((maxConv - val) / Math.max(maxConv - minConv, 1e-6)) * (chartH - padT - padB);

  const sdBestPts = sdConv.map((pt, i) => `${mapConvX(i)},${mapConvY(pt.best_cost)}`).join(" ");
  const sdIterPts = sdConv
    .map((pt, i) => `${mapConvX(i)},${mapConvY(pt.iteration_best_cost)}`)
    .join(" ");
  const origBestPts = origConv
    .map((pt, i) => `${mapConvX(i)},${mapConvY(pt.best_cost)}`)
    .join(" ");

  const sensorAttractions =
    comparison?.sensor_attractions ??
    currentRoute?.sensor_attractions ??
    trace?.sensor_attractions ??
    {};

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Top Swarm Metrics Strip */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <Sparkles size={17} color="#15803d" />
              Swarm Intelligence — Sensor-Driven ACO (SD-ACO)
            </h2>
            <span className="panel-subtitle">
              Real-time trace of sensor-driven pheromone initialization (τ₀ = {tauBase} + {lambdaSensor}·S_j, γ = {gammaVal}), evaporation (ρ = {rhoVal}), and ant convergence
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <label
              htmlFor="swarm-seed-input"
              style={{ fontSize: "0.78rem", fontWeight: 600, color: "#526356" }}
            >
              Seed:
            </label>
            <input
              id="swarm-seed-input"
              type="number"
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              style={{
                width: 72,
                padding: "6px 8px",
                borderRadius: 6,
                border: "1px solid var(--border)",
              }}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              onClick={handleRun}
            >
              Re-run SD-ACO
            </button>
          </div>
        </div>

        <div className="swarm-kpi-strip">
          <div className="mini-stat">
            <span>Active Algorithm</span>
            <strong>{algorithmLabel(currentRoute?.algorithm ?? "SD_ACO")}</strong>
          </div>
          <div className="mini-stat">
            <span>Ants × Iterations (α / β / ρ)</span>
            <strong>
              {antsCount} × {iterationsCount} ({alphaVal}/{betaVal}/{rhoVal})
            </strong>
          </div>
          <div className="mini-stat">
            <span>Candidate Routes Evaluated</span>
            <strong>{evaluatedCount.toLocaleString()}</strong>
          </div>
          <div className="mini-stat">
            <span>Best Objective Cost</span>
            <strong>
              {(activeAco?.objective_cost ?? currentRoute?.objective_cost ?? 0).toFixed(4)}
            </strong>
          </div>
          <div className="mini-stat">
            <span>Execution Time</span>
            <strong>
              {(activeAco?.computation_ms ?? currentRoute?.computation_ms ?? 0).toFixed(2)} ms
            </strong>
          </div>
          <div className="mini-stat">
            <span>Best SD-ACO Route</span>
            <strong style={{ fontSize: "0.82rem" }}>
              {(activeAco?.route ?? currentRoute?.route ?? []).length > 0
                ? (activeAco?.route ?? currentRoute?.route ?? []).join(" → ")
                : "IDLE"}
            </strong>
          </div>
        </div>
      </div>

      {/* Sensor-Driven Attraction & Initial Edge Pheromone Breakdown */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">
              Digital Pheromone Sources — Sensor Attraction (S_j) &amp; Initial Matrix
            </h3>
            <span className="panel-subtitle">
              S_j = Priority_j^{gammaVal.toFixed(1)} determines initial incoming edge pheromone τ_initial(i→j) = {tauBase} + {lambdaSensor}·S_j; return-to-depot edges start at τ_base = {tauBase}
            </span>
          </div>
        </div>

        <div className="attraction-grid">
          {bins.map((bin) => {
            const sj = sensorAttractions[bin.bin_id] ?? bin.sensor_attraction;
            const tauIn = tauBase + lambdaSensor * sj;
            const isOffline = bin.status === "OFFLINE";
            const excluded = isOffline || !bin.eligible;
            return (
              <div
                key={bin.bin_id}
                className={`attraction-chip ${excluded ? "excluded" : ""}`}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{bin.bin_id}</strong>
                  <span
                    className={`badge ${
                      isOffline
                        ? "badge-offline"
                        : bin.eligible
                          ? "badge-normal"
                          : ""
                    }`}
                  >
                    {isOffline ? "Offline" : bin.eligible ? "Eligible" : "Skipped"}
                  </span>
                </div>
                <div style={{ marginTop: 6, color: "#526356", display: "grid", gap: 2 }}>
                  <span>
                    Fill:{" "}
                    <strong>
                      {bin.current_fill_percent != null
                        ? `${bin.current_fill_percent.toFixed(0)}%`
                        : "N/A"}
                    </strong>{" "}
                    · Priority: <strong>{bin.priority.toFixed(3)}</strong>
                  </span>
                  <span>
                    Attraction S_j: <strong style={{ color: "#15803d" }}>{sj.toFixed(3)}</strong>
                  </span>
                  <span>
                    τ_init(i→{bin.bin_id.replace("BIN_", "")}):{" "}
                    <strong>{bin.eligible && !isOffline ? tauIn.toFixed(3) : "—"}</strong>
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Interactive SD-ACO Pheromone & Ant Particle Visualization */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Pheromone Trail &amp; Ant Exploration Replay</h3>
            <span className="panel-subtitle">
              {isInitialStep
                ? `Step 0: Initial Sensor-Driven Pheromone Matrix (τ_initial = ${tauBase} + ${lambdaSensor}·S_j)`
                : activeStep
                  ? `Iteration ${activeStep.iteration} / ${iterationsCount} · Iteration Best: ${activeStep.iteration_best_cost.toFixed(4)} · Global Best: ${activeStep.global_best_cost.toFixed(4)}`
                  : "Idle snapshot (0 eligible bins)"}
            </span>
          </div>

          {sampled.length > 0 && (
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => setPlaying((p) => !p)}
              >
                {playing ? <Pause size={14} /> : <Play size={14} />}
                {playing ? "Pause" : "Play"}
              </button>
              <button type="button" className="btn" onClick={handleReplay}>
                <RotateCcw size={14} />
                Replay Optimization
              </button>
              <select
                aria-label="Animation speed"
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="speed-select"
              >
                <option value={0.5}>0.5× Speed</option>
                <option value={1}>1× Speed</option>
                <option value={2}>2× Speed</option>
                <option value={4}>4× Speed</option>
              </select>
            </div>
          )}
        </div>

        {(sampled.length > 0 || hasInitialMatrix) && trace && displayedMatrix ? (
          <>
            <svg
              className="campus-svg"
              viewBox={`0 0 ${vizWidth} ${vizHeight}`}
              role="img"
              aria-label="SD-ACO pheromone and ant exploration visualization"
            >
              <rect x={0} y={0} width={vizWidth} height={vizHeight} fill="#f7faf7" />

              {/* Real Pheromone Edges (Step 0 initial OR iteration matrix) */}
              {trace.node_ids.map((uId, i) =>
                trace.node_ids.map((vId, j) => {
                  if (i >= j) return null;
                  const pU = nodePositions.get(uId);
                  const pV = nodePositions.get(vId);
                  if (!pU || !pV) return null;

                  const tauUV = displayedMatrix[i]?.[j] ?? 0;
                  const tauVU = displayedMatrix[j]?.[i] ?? 0;
                  const strength = Math.max(tauUV, tauVU);
                  const range = Math.max(dispMaxTau - dispMinTau, 0.05);
                  const norm = Math.max(0, Math.min((strength - dispMinTau) / range, 1));
                  const strokeWidth = 1.0 + norm * 5.5;
                  const opacity = 0.14 + norm * 0.72;

                  return (
                    <line
                      key={`tau-${uId}-${vId}`}
                      x1={pU.x}
                      y1={pU.y}
                      x2={pV.x}
                      y2={pV.y}
                      stroke={isInitialStep ? "#0284c7" : "#16a34a"}
                      strokeWidth={strokeWidth}
                      strokeOpacity={opacity}
                      strokeLinecap="round"
                    />
                  );
                })
              )}

              {/* Global Best Route Emergent Path (iterations >= 1) */}
              {activeStep &&
                activeStep.global_best_route.length >= 2 &&
                activeStep.global_best_route.slice(0, -1).map((uId, idx) => {
                  const vId = activeStep.global_best_route[idx + 1];
                  const pU = nodePositions.get(uId);
                  const pV = nodePositions.get(vId);
                  if (!pU || !pV) return null;
                  return (
                    <line
                      key={`best-${uId}-${vId}-${idx}`}
                      x1={pU.x}
                      y1={pU.y}
                      x2={pV.x}
                      y2={pV.y}
                      stroke="#14532d"
                      strokeWidth={2.2}
                      strokeDasharray="5 4"
                    />
                  );
                })}

              {/* Animated Artificial Ant Particles on real sampled tours */}
              {activeStep?.sampled_ant_tours.map((tour, antIdx) => {
                if (tour.length < 2) return null;
                const totalSegs = tour.length - 1;
                const progress = (antPhase + antIdx * 0.16) % 1;
                const scaled = progress * totalSegs;
                const segIdx = Math.min(Math.floor(scaled), totalSegs - 1);
                const localT = scaled - segIdx;
                const fromPos = nodePositions.get(tour[segIdx]);
                const toPos = nodePositions.get(tour[segIdx + 1]);
                if (!fromPos || !toPos) return null;
                const cx = fromPos.x + (toPos.x - fromPos.x) * localT;
                const cy = fromPos.y + (toPos.y - fromPos.y) * localT;

                return (
                  <circle
                    key={`ant-${antIdx}`}
                    cx={cx}
                    cy={cy}
                    r={4.5}
                    fill={antIdx === 0 ? "#ea580c" : "#0284c7"}
                    stroke="#ffffff"
                    strokeWidth={1.2}
                  />
                );
              })}

              {/* Nodes + Digital Attraction Halos */}
              {trace.node_ids.map((id) => {
                const pos = nodePositions.get(id);
                if (!pos) return null;
                const isDepot = id === "DEPOT";
                const sj = sensorAttractions[id] ?? 0;
                return (
                  <g key={id} transform={`translate(${pos.x}, ${pos.y})`}>
                    {!isDepot && sj > 0 && (
                      <circle
                        r={15 + sj * 18}
                        fill="#16a34a"
                        fillOpacity={0.08 + sj * 0.14}
                        stroke="#16a34a"
                        strokeOpacity={0.28}
                        strokeDasharray="3 3"
                      />
                    )}
                    <circle
                      r={isDepot ? 16 : 13}
                      fill={isDepot ? "#15803d" : "#ffffff"}
                      stroke={isDepot ? "#ffffff" : "#14532d"}
                      strokeWidth={2.2}
                    />
                    <text
                      x={0}
                      y={4}
                      textAnchor="middle"
                      fontSize={10}
                      fontWeight={700}
                      fill={isDepot ? "#ffffff" : "#142218"}
                    >
                      {isDepot ? "D" : id.replace("BIN_", "")}
                    </text>
                    <text
                      x={0}
                      y={27}
                      textAnchor="middle"
                      fontSize={10}
                      fontWeight={700}
                      fill="#142218"
                    >
                      {id}
                    </text>
                  </g>
                );
              })}
            </svg>

            <div className="iteration-slider-row">
              <label htmlFor="aco-iter-slider">
                {isInitialStep
                  ? "Step 0 (Initial τ)"
                  : `Iteration ${activeStep?.iteration ?? 1} / ${iterationsCount}`}
              </label>
              <input
                id="aco-iter-slider"
                type="range"
                min={minSliderIdx}
                max={Math.max(minSliderIdx, sampled.length - 1)}
                value={safeStepIdx}
                onChange={(e) => {
                  setPlaying(false);
                  setStepIdx(Number(e.target.value));
                }}
              />
              <span className="muted-note" style={{ margin: 0 }}>
                Pheromone τ range: {dispMinTau.toFixed(2)} – {dispMaxTau.toFixed(2)}
              </span>
            </div>

            <div className="map-legend">
              <span className="legend-item">
                <span
                  className="dot"
                  style={{ background: isInitialStep ? "#0284c7" : "#16a34a" }}
                />
                {isInitialStep
                  ? "Blue edge intensity = initial sensor-driven τ₀(i,j)"
                  : "Green edge intensity = reinforced pheromone τ(i,j)"}
              </span>
              <span className="legend-item">
                <span className="dot" style={{ background: "#0284c7" }} />
                Sampled artificial ants exploring tours
              </span>
              {activeStep && (
                <span className="legend-item">
                  --- Emerging best route ({activeStep.global_best_route.join(" → ")})
                </span>
              )}
            </div>
          </>
        ) : (
          <p className="muted-note">
            No eligible bins in the current snapshot to visualize ant tours.
          </p>
        )}
      </div>

      {/* Algorithm Comparison & Dual Convergence */}
      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">5-Algorithm Comparison (Same Snapshot)</h3>
              <span className="panel-subtitle">
                Fair eligible-only benchmark separated from all-bin conventional collection
              </span>
            </div>
          </div>

          {convRef && (
            <div className="mini-compare-box" style={{ marginTop: 0, marginBottom: 12 }}>
              <div>
                <strong>Conventional Fixed Route (All {bins.length} Bins)</strong>
                <span>{convRef.distance_km.toFixed(2)} km</span>
              </div>
              <span className="muted-note" style={{ margin: 0 }}>
                Route: {convRef.route.join(" → ")} · Objective: {convRef.objective_cost.toFixed(4)}
                {distSavedVsConventional !== null &&
                  ` · SD-ACO distance change vs visiting all bins: ${distSavedVsConventional >= 0 ? "-" : "+"}${Math.abs(distSavedVsConventional).toFixed(1)}%`}
              </span>
            </div>
          )}

          <div className="comparison-bars">
            {algos.map((item) => (
              <div
                key={item.algorithm}
                className={`comp-card ${item.algorithm === "SD_ACO" ? "aco-highlight" : ""}`}
              >
                <div className="comp-card-head">
                  <strong>{algorithmLabel(item.algorithm)}</strong>
                  <span style={{ fontSize: "0.75rem", color: "#526356" }}>
                    {item.computation_ms.toFixed(2)} ms
                  </span>
                </div>

                <div className="comp-metric-row">
                  <span>Distance</span>
                  <div className="fill-track">
                    <div
                      className="fill-bar"
                      style={{
                        width: `${(item.distance_km / maxDist) * 100}%`,
                        background: "#0284c7",
                      }}
                    />
                  </div>
                  <strong>
                    {item.distance_km.toFixed(2)} km
                    {item.distance_km <= bestDist + 1e-6 && algos.length > 1 && (
                      <em className="best-tag">Best</em>
                    )}
                  </strong>
                </div>

                <div className="comp-metric-row">
                  <span>Urgency Delay</span>
                  <div className="fill-track">
                    <div
                      className="fill-bar"
                      style={{
                        width: `${(item.urgency_delay_score / maxDelay) * 100}%`,
                        background: "#d97706",
                      }}
                    />
                  </div>
                  <strong>
                    {item.urgency_delay_score.toFixed(3)}
                    {item.urgency_delay_score <= bestDelay + 1e-6 &&
                      algos.length > 1 && <em className="best-tag">Best</em>}
                  </strong>
                </div>

                <div className="comp-metric-row">
                  <span>Objective Cost</span>
                  <div className="fill-track">
                    <div
                      className="fill-bar"
                      style={{
                        width: `${(item.objective_cost / maxObjCost) * 100}%`,
                        background: "#15803d",
                      }}
                    />
                  </div>
                  <strong>
                    {item.objective_cost.toFixed(4)}
                    {item.objective_cost <= bestCost + 1e-6 &&
                      algos.length > 1 && <em className="best-tag">Best</em>}
                  </strong>
                </div>
              </div>
            ))}
          </div>

          {exactRef && exactRef.route.length > 0 && (
            <p className="muted-note">
              Exact Exhaustive Reference: <strong>{exactRef.route.join(" → ")}</strong> ·{" "}
              {exactRef.distance_km.toFixed(2)} km · Objective {exactRef.objective_cost.toFixed(4)}
            </p>
          )}

          {activeAco &&
            (costImpVsFixed !== null ||
              costImpVsNn !== null ||
              costImpVsOrigAco !== null) && (
              <div className="improvement-strip">
                {costImpVsFixed !== null && (
                  <span>
                    SD-ACO vs Eligible Fixed:{" "}
                    <strong>
                      {costImpVsFixed >= 0 ? "+" : ""}
                      {costImpVsFixed.toFixed(2)}%
                    </strong>
                  </span>
                )}
                {costImpVsNn !== null && (
                  <span>
                    SD-ACO vs Nearest Neighbor:{" "}
                    <strong>
                      {costImpVsNn >= 0 ? "+" : ""}
                      {costImpVsNn.toFixed(2)}%
                    </strong>
                  </span>
                )}
                {costImpVsOrigAco !== null && (
                  <span>
                    SD-ACO vs Original ACO:{" "}
                    <strong>
                      {costImpVsOrigAco >= 0 ? "+" : ""}
                      {costImpVsOrigAco.toFixed(2)}%
                    </strong>
                  </span>
                )}
              </div>
            )}
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">SD-ACO vs Original ACO Convergence</h3>
              <span className="panel-subtitle">
                Objective cost across {primaryConv.length} iteration(s) (identical snapshot &amp; seed)
              </span>
            </div>
          </div>

          {primaryConv.length === 0 ? (
            <p className="muted-note">
              Convergence chart available when 1 or more bins are eligible.
            </p>
          ) : (
            <>
              <svg
                className="chart-svg"
                viewBox={`0 0 ${chartW} ${chartH}`}
                role="img"
                aria-label="SD-ACO vs Original ACO convergence chart"
              >
                <line x1={padL} y1={padT} x2={padL} y2={chartH - padB} stroke="#cbd5e1" />
                <line
                  x1={padL}
                  y1={chartH - padB}
                  x2={chartW - padR}
                  y2={chartH - padB}
                  stroke="#cbd5e1"
                />
                <text x={6} y={padT + 8} fontSize={10} fill="#526356">
                  {maxConv.toFixed(3)}
                </text>
                <text x={6} y={chartH - padB} fontSize={10} fill="#526356">
                  {minConv.toFixed(3)}
                </text>
                <text x={padL} y={chartH - 10} fontSize={10} fill="#526356">
                  Iter 1
                </text>
                <text
                  x={chartW - padR}
                  y={chartH - 10}
                  textAnchor="end"
                  fontSize={10}
                  fill="#526356"
                >
                  Iter {primaryConv[primaryConv.length - 1].iteration}
                </text>
                {convLen > 1 && (
                  <>
                    {sdConv.length > 1 && (
                      <polyline
                        fill="none"
                        stroke="#94a3b8"
                        strokeWidth={1.4}
                        strokeDasharray="3 3"
                        points={sdIterPts}
                      />
                    )}
                    {origConv.length > 1 && (
                      <polyline
                        fill="none"
                        stroke="#0284c7"
                        strokeWidth={2.0}
                        strokeDasharray="5 3"
                        points={origBestPts}
                      />
                    )}
                    {sdConv.length > 1 && (
                      <polyline
                        fill="none"
                        stroke="#15803d"
                        strokeWidth={2.6}
                        points={sdBestPts}
                      />
                    )}
                  </>
                )}
              </svg>
              <div className="map-legend">
                <span className="legend-item">
                  <span className="dot" style={{ background: "#15803d" }} />
                  SD-ACO Global Best
                </span>
                {origConv.length > 0 && (
                  <span className="legend-item">
                    <span className="dot" style={{ background: "#0284c7" }} />
                    Original ACO Global Best
                  </span>
                )}
                <span className="legend-item">
                  <span className="dot" style={{ background: "#94a3b8" }} />
                  SD-ACO Iteration Best
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
