import { useEffect, useState } from "react";
import { Pause, Play, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import type { BinDetail, RouteCurrentResponse } from "../types/api";
import { formatNumber, statusColor } from "../utils/format";

export type MapMode = "sensor" | "swarm" | "route";

interface CampusMapProps {
  bins: BinDetail[];
  currentRoute: RouteCurrentResponse | null;
  selectedBinId: string | null;
  onSelectBin: (binId: string) => void;
  defaultMode?: MapMode;
}

export function CampusMap({
  bins,
  currentRoute,
  selectedBinId,
  onSelectBin,
  defaultMode = "route",
}: CampusMapProps) {
  const [mode, setMode] = useState<MapMode>(defaultMode);
  const [zoom, setZoom] = useState<number>(1);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  // Mode B (Swarm Optimization) playback state
  const [stepIdx, setStepIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speed, setSpeed] = useState<number>(1);
  const [antPhase, setAntPhase] = useState<number>(0);

  const trace = currentRoute?.aco_trace ?? null;
  const sampled = trace?.sampled_iterations ?? [];
  // Step 0 = Initial Sensor-Driven Pheromone Matrix; Steps 1..sampled.length = sampled iterations
  const totalSteps = trace ? 1 + sampled.length : 0;
  const safeStepIdx = totalSteps > 0 ? Math.min(stepIdx, totalSteps - 1) : 0;
  const isInitialStep = safeStepIdx === 0;
  const activeIteration = !isInitialStep ? sampled[safeStepIdx - 1] ?? null : null;

  useEffect(() => {
    if (mode !== "swarm" || !playing || totalSteps <= 1) return;
    const stepMs = Math.max(250, 900 / speed);
    const id = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev >= totalSteps - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, stepMs);
    return () => window.clearInterval(id);
  }, [mode, playing, totalSteps, speed]);

  useEffect(() => {
    if (mode !== "swarm" || !activeIteration || activeIteration.sampled_ant_tours.length === 0) {
      return;
    }
    if (!playing) {
      setAntPhase(0.45);
      return;
    }
    let rafId = 0;
    const startTs = performance.now();
    const cycleMs = Math.max(300, 900 / speed);
    const tick = (now: number) => {
      setAntPhase(((now - startTs) % cycleMs) / cycleMs);
      rafId = window.requestAnimationFrame(tick);
    };
    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [mode, playing, speed, activeIteration]);

  const width = 680;
  const height = 390;
  const pad = 56;

  const allPoints = [
    { id: "DEPOT", x: 0, y: 0 },
    ...bins.map((b) => ({ id: b.bin_id, x: b.location_x, y: b.location_y })),
  ];

  const halfX = Math.max(2.6, ...allPoints.map((p) => Math.abs(p.x) + 0.5));
  const halfY = Math.max(2.4, ...allPoints.map((p) => Math.abs(p.y) + 0.5));
  const minX = -halfX;
  const maxX = halfX;
  const minY = -halfY;
  const maxY = halfY;
  const spanX = Math.max(maxX - minX, 1);
  const spanY = Math.max(maxY - minY, 1);

  const project = (x: number, y: number) => ({
    px: pad + ((x - minX) / spanX) * (width - 2 * pad),
    py: height - pad - ((y - minY) / spanY) * (height - 2 * pad),
  });

  const coordById = new Map<string, { px: number; py: number }>();
  coordById.set("DEPOT", project(0, 0));
  for (const b of bins) {
    coordById.set(b.bin_id, project(b.location_x, b.location_y));
  }

  const routeStops = currentRoute?.route ?? [];
  const visitIndexByBin = new Map<string, number>();
  if (routeStops.length >= 2) {
    routeStops.slice(1, -1).forEach((id, idx) => {
      visitIndexByBin.set(id, idx + 1);
    });
  }

  const depotPos = coordById.get("DEPOT")!;
  const inspectedBin =
    bins.find((b) => b.bin_id === (hoveredId ?? selectedBinId)) ?? null;

  const vw = width / zoom;
  const vh = height / zoom;
  const vx = (width - vw) / 2;
  const vy = (height - vh) / 2;

  // Determine pheromone matrix to render in Mode B
  const activeMatrix: number[][] | null =
    mode === "swarm" && trace
      ? isInitialStep
        ? trace.initial_pheromone_matrix ?? null
        : activeIteration?.pheromone_matrix ?? null
      : null;

  let tauMin = 0.05;
  let tauMax = 1.1;
  if (activeMatrix && activeMatrix.length > 1) {
    const vals: number[] = [];
    for (let i = 0; i < activeMatrix.length; i++) {
      for (let j = 0; j < activeMatrix[i].length; j++) {
        if (i !== j) vals.push(activeMatrix[i][j]);
      }
    }
    if (vals.length > 0) {
      tauMin = Math.min(...vals);
      tauMax = Math.max(...vals);
    }
  }

  return (
    <div className="panel map-panel">
      <div className="panel-header" style={{ flexWrap: "wrap" }}>
        <div>
          <h2 className="panel-title">Campus Swarm Collection Map</h2>
          <span className="panel-subtitle">
            {mode === "sensor"
              ? "Mode A: Digital pheromone attraction S_j = Priority^γ (not gas dispersion or LoRa RSSI)"
              : mode === "swarm"
                ? "Mode B: Real SD-ACO pheromone evolution & ant exploration trace"
                : "Mode C: Final SD-ACO route · Illustrative campus layout (not GPS)"}
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <div className="mode-pills" role="group" aria-label="Visualization mode">
            <button
              type="button"
              className={`mode-pill ${mode === "sensor" ? "active" : ""}`}
              onClick={() => {
                setPlaying(false);
                setMode("sensor");
              }}
            >
              Sensor Pheromone
            </button>
            <button
              type="button"
              className={`mode-pill ${mode === "swarm" ? "active" : ""}`}
              onClick={() => setMode("swarm")}
            >
              Swarm Optimization
            </button>
            <button
              type="button"
              className={`mode-pill ${mode === "route" ? "active" : ""}`}
              onClick={() => {
                setPlaying(false);
                setMode("route");
              }}
            >
              Final Route
            </button>
          </div>

          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              className="btn btn-icon"
              aria-label="Zoom in map"
              onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.25).toFixed(2))))}
            >
              <ZoomIn size={14} />
            </button>
            <button
              type="button"
              className="btn btn-icon"
              aria-label="Zoom out map"
              onClick={() => setZoom((z) => Math.max(0.85, Number((z - 0.25).toFixed(2))))}
            >
              <ZoomOut size={14} />
            </button>
            <button
              type="button"
              className="btn btn-icon"
              aria-label="Reset map view"
              onClick={() => setZoom(1)}
            >
              <RotateCcw size={14} />
            </button>
          </div>
        </div>
      </div>

      <div style={{ position: "relative" }}>
        <svg
          className="campus-svg"
          viewBox={`${vx} ${vy} ${vw} ${vh}`}
          role="img"
          aria-label="Campus waste collection map"
        >
          <defs>
            <marker
              id="campus-route-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#15803d" />
            </marker>
            <marker
              id="campus-return-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#65a30d" />
            </marker>
          </defs>

          {/* Soft Campus Grounds */}
          <rect x={0} y={0} width={width} height={height} fill="#f2f6f2" />

          {/* Green Spaces & Campus Lawns */}
          <ellipse cx={340} cy={195} rx={126} ry={66} fill="#e0efe1" />
          <ellipse cx={545} cy={118} rx={78} ry={48} fill="#e3f1e4" />
          <ellipse cx={165} cy={272} rx={92} ry={48} fill="#e3f1e4" />

          {/* Decorative Campus Pathways */}
          <g fill="none" stroke="#e4eae4" strokeLinecap="round">
            <path d="M 70 165 Q 245 190 420 186 T 615 148" strokeWidth={14} />
            <path d="M 332 52 Q 338 195 495 315" strokeWidth={11} />
            <path d="M 155 315 Q 250 250 340 195" strokeWidth={11} />
          </g>

          {/* Stylized Campus Buildings */}
          <g fill="#e6ece6" stroke="#d1dcd2" strokeWidth={1.2}>
            <rect x={304} y={148} width={72} height={26} rx={5} />
            <rect x={96} y={114} width={72} height={24} rx={5} />
            <rect x={275} y={42} width={86} height={26} rx={5} />
            <rect x={531} y={102} width={76} height={26} rx={5} />
            <rect x={471} y={245} width={88} height={26} rx={5} />
            <rect x={139} y={245} width={74} height={26} rx={5} />
          </g>
          <g fill="#738477" fontSize={9.5} fontWeight={600} textAnchor="middle">
            <text x={340} y={165}>Depot Yard</text>
            <text x={132} y={130}>Engg. Block</text>
            <text x={318} y={59}>North Quad</text>
            <text x={569} y={119}>Library</text>
            <text x={515} y={262}>Cafeteria</text>
            <text x={176} y={262}>Hostel Gate</text>
          </g>

          {/* MODE A: Sensor-Generated Pheromone Attraction Circles */}
          {mode === "sensor" &&
            bins.map((bin) => {
              const pos = coordById.get(bin.bin_id);
              if (!pos || bin.sensor_attraction <= 0) return null;
              const color = statusColor(bin.status);
              const radius = 22 + bin.sensor_attraction * 38;
              const opacity = 0.1 + bin.sensor_attraction * 0.25;
              return (
                <g key={`attr-${bin.bin_id}`} transform={`translate(${pos.px}, ${pos.py})`}>
                  <circle
                    r={radius}
                    fill={color}
                    fillOpacity={opacity}
                    stroke={color}
                    strokeOpacity={0.45}
                    strokeDasharray="4 3"
                  />
                  <text
                    x={0}
                    y={-radius - 4}
                    textAnchor="middle"
                    fontSize={9}
                    fontWeight={700}
                    fill={color}
                  >
                    S={bin.sensor_attraction.toFixed(2)}
                  </text>
                </g>
              );
            })}

          {/* MODE B: Actual SD-ACO Pheromone Edges & Ant Particles */}
          {mode === "swarm" && trace && activeMatrix && (
            <>
              {trace.node_ids.map((uId, i) =>
                trace.node_ids.map((vId, j) => {
                  if (i >= j) return null;
                  const pU = coordById.get(uId);
                  const pV = coordById.get(vId);
                  if (!pU || !pV) return null;
                  const strength = Math.max(
                    activeMatrix[i]?.[j] ?? 0,
                    activeMatrix[j]?.[i] ?? 0
                  );
                  const span = Math.max(tauMax - tauMin, 0.05);
                  const norm = Math.max(0, Math.min((strength - tauMin) / span, 1));
                  return (
                    <line
                      key={`swarm-edge-${uId}-${vId}`}
                      x1={pU.px}
                      y1={pU.py}
                      x2={pV.px}
                      y2={pV.py}
                      stroke="#16a34a"
                      strokeWidth={1.1 + norm * 5.2}
                      strokeOpacity={0.12 + norm * 0.72}
                      strokeLinecap="round"
                    />
                  );
                })
              )}

              {activeIteration &&
                activeIteration.global_best_route.length >= 2 &&
                activeIteration.global_best_route.slice(0, -1).map((uId, idx) => {
                  const vId = activeIteration.global_best_route[idx + 1];
                  const pU = coordById.get(uId);
                  const pV = coordById.get(vId);
                  if (!pU || !pV) return null;
                  return (
                    <line
                      key={`swarm-best-${uId}-${vId}-${idx}`}
                      x1={pU.px}
                      y1={pU.py}
                      x2={pV.px}
                      y2={pV.py}
                      stroke="#14532d"
                      strokeWidth={2.2}
                      strokeDasharray="5 4"
                    />
                  );
                })}

              {activeIteration &&
                activeIteration.sampled_ant_tours.map((tour, antIdx) => {
                  if (tour.length < 2) return null;
                  const totalSegs = tour.length - 1;
                  const progress = (antPhase + antIdx * 0.16) % 1;
                  const scaled = progress * totalSegs;
                  const segIdx = Math.min(Math.floor(scaled), totalSegs - 1);
                  const localT = scaled - segIdx;
                  const fromPos = coordById.get(tour[segIdx]);
                  const toPos = coordById.get(tour[segIdx + 1]);
                  if (!fromPos || !toPos) return null;
                  const cx = fromPos.px + (toPos.px - fromPos.px) * localT;
                  const cy = fromPos.py + (toPos.py - fromPos.py) * localT;
                  return (
                    <circle
                      key={`ant-particle-${antIdx}`}
                      cx={cx}
                      cy={cy}
                      r={4.5}
                      fill={antIdx === 0 ? "#ea580c" : "#0284c7"}
                      stroke="#ffffff"
                      strokeWidth={1.3}
                    />
                  );
                })}
            </>
          )}

          {/* MODE C: Final Collection Route Edges */}
          {mode === "route" &&
            routeStops.length >= 2 &&
            routeStops.slice(0, -1).map((fromId, idx) => {
              const toId = routeStops[idx + 1];
              const from = coordById.get(fromId);
              const to = coordById.get(toId);
              if (!from || !to) return null;
              const isReturn = toId === "DEPOT";
              const dx = to.px - from.px;
              const dy = to.py - from.py;
              const len = Math.hypot(dx, dy) || 1;
              const ux = dx / len;
              const uy = dy / len;
              return (
                <line
                  key={`route-${fromId}-${toId}-${idx}`}
                  x1={from.px + ux * 16}
                  y1={from.py + uy * 16}
                  x2={to.px - ux * 18}
                  y2={to.py - uy * 18}
                  stroke={isReturn ? "#65a30d" : "#15803d"}
                  strokeWidth={3}
                  strokeDasharray={isReturn ? "7 5" : undefined}
                  markerEnd={
                    isReturn
                      ? "url(#campus-return-arrow)"
                      : "url(#campus-route-arrow)"
                  }
                />
              );
            })}

          {/* Depot Hub Icon */}
          <g transform={`translate(${depotPos.px}, ${depotPos.py})`}>
            <circle r={18} fill="#dcfce7" stroke="#15803d" strokeWidth={2} />
            <path d="M -9 4 L -9 -3 L 0 -9 L 9 -3 L 9 4 Z" fill="#15803d" />
            <rect x={-3} y={-1} width={6} height={5} fill="#ffffff" />
            <text
              x={0}
              y={30}
              textAnchor="middle"
              fontSize={10.5}
              fontWeight={700}
              fill="#142218"
            >
              DEPOT
            </text>
          </g>

          {/* Waste Bin Markers */}
          {bins.map((bin) => {
            const pos = coordById.get(bin.bin_id);
            if (!pos) return null;
            const color = statusColor(bin.status);
            const visitNum = visitIndexByBin.get(bin.bin_id);
            const isSelected = selectedBinId === bin.bin_id;
            const isHovered = hoveredId === bin.bin_id;
            const isPhysical = bin.source === "PHYSICAL";
            const dimmedInRoute = mode === "route" && !bin.eligible;

            return (
              <g
                key={bin.bin_id}
                transform={`translate(${pos.px}, ${pos.py})`}
                onClick={() => onSelectBin(bin.bin_id)}
                onMouseEnter={() => setHoveredId(bin.bin_id)}
                onMouseLeave={() => setHoveredId(null)}
                style={{ cursor: "pointer", opacity: dimmedInRoute ? 0.55 : 1 }}
              >
                {(isSelected || isHovered) && (
                  <circle
                    r={22}
                    fill="rgba(21, 128, 61, 0.1)"
                    stroke="#15803d"
                    strokeWidth={1.8}
                  />
                )}
                <circle
                  r={15}
                  fill="#ffffff"
                  stroke={isPhysical ? "#142218" : color}
                  strokeWidth={isPhysical ? 2.6 : 2}
                />
                <g transform="translate(0, 1)">
                  <rect x={-6} y={-5} width={12} height={11} rx={2} fill={color} />
                  <rect x={-7.5} y={-8} width={15} height={2.5} rx={1} fill={color} />
                  <rect x={-2.5} y={-10} width={5} height={2} rx={0.8} fill={color} />
                  <line x1={-2.2} y1={-3} x2={-2.2} y2={3.5} stroke="#ffffff" strokeWidth={1.1} />
                  <line x1={2.2} y1={-3} x2={2.2} y2={3.5} stroke="#ffffff" strokeWidth={1.1} />
                </g>

                {mode === "route" && visitNum !== undefined && (
                  <g transform="translate(13, -13)">
                    <circle r={9.5} fill="#142218" stroke="#ffffff" strokeWidth={1.6} />
                    <text
                      x={0}
                      y={3.5}
                      textAnchor="middle"
                      fontSize={10}
                      fontWeight={700}
                      fill="#ffffff"
                    >
                      {visitNum}
                    </text>
                  </g>
                )}

                <text
                  x={0}
                  y={27}
                  textAnchor="middle"
                  fontSize={10.5}
                  fontWeight={700}
                  fill="#142218"
                >
                  {bin.bin_id} · {isPhysical ? "PHY" : "SIM"}
                </text>
                <text
                  x={0}
                  y={38}
                  textAnchor="middle"
                  fontSize={9.5}
                  fontWeight={600}
                  fill={color}
                >
                  {bin.current_fill_percent !== null
                    ? `${bin.current_fill_percent.toFixed(0)}%`
                    : bin.status}
                  {mode === "route" && !bin.eligible ? " (Skip)" : ""}
                </text>
              </g>
            );
          })}
        </svg>

        {inspectedBin && (
          <div className="map-inspector" aria-label="Selected bin details">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <strong>{inspectedBin.bin_id}</strong>
              <span className={`source-tag ${inspectedBin.source}`}>
                {inspectedBin.source === "PHYSICAL" ? "Physical" : "Virtual"}
              </span>
            </div>
            <div className="map-inspector-grid">
              <span>Fill: {formatNumber(inspectedBin.current_fill_percent, 1, "%")}</span>
              <span>Status: {inspectedBin.status}</span>
              <span>Attraction S: {inspectedBin.sensor_attraction.toFixed(2)}</span>
              <span>Gas: {inspectedBin.gas_status_label}</span>
            </div>
          </div>
        )}
      </div>

      {/* Mode B Playback Controls */}
      {mode === "swarm" && (
        <div className="swarm-replay-bar">
          {totalSteps > 0 ? (
            <>
              <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => setPlaying((p) => !p)}
                >
                  {playing ? <Pause size={13} /> : <Play size={13} />}
                  {playing ? "Pause" : "Play"}
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setStepIdx(0);
                    setPlaying(true);
                  }}
                >
                  <RotateCcw size={13} />
                  Replay
                </button>
                <select
                  aria-label="Map playback speed"
                  value={speed}
                  onChange={(e) => setSpeed(Number(e.target.value))}
                  className="speed-select"
                >
                  <option value={0.5}>0.5×</option>
                  <option value={1}>1×</option>
                  <option value={2}>2×</option>
                  <option value={4}>4×</option>
                </select>
                <span style={{ fontSize: "0.78rem", fontWeight: 600 }}>
                  {isInitialStep
                    ? "Step 0: Initial Sensor-Driven Pheromone"
                    : `Iteration ${activeIteration?.iteration} · Best Cost ${activeIteration?.global_best_cost.toFixed(4)}`}
                </span>
              </div>
              <input
                aria-label="Map iteration slider"
                type="range"
                min={0}
                max={totalSteps - 1}
                value={safeStepIdx}
                onChange={(e) => {
                  setPlaying(false);
                  setStepIdx(Number(e.target.value));
                }}
              />
            </>
          ) : (
            <span className="muted-note" style={{ margin: 0 }}>
              Run optimization with eligible bins to replay SD-ACO pheromone trace.
            </span>
          )}
        </div>
      )}

      <div className="map-legend">
        <span className="legend-item">
          <span className="dot" style={{ background: "#16a34a" }} />
          Low (&lt;40%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#d97706" }} />
          Medium (40–59%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#ea580c" }} />
          High (60–79%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#dc2626" }} />
          Critical (&ge;80%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#64748b" }} />
          Offline / Stale
        </span>
      </div>
    </div>
  );
}
