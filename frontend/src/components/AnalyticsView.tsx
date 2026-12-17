import { useState } from "react";
import { BarChart3, Play } from "lucide-react";
import type { RouteComparisonResponse } from "../types/api";
import { algorithmLabel } from "../utils/format";

interface AnalyticsViewProps {
  comparison: RouteComparisonResponse | null;
  busy: boolean;
  onOptimizeWithSeed: (seed?: number) => void;
}

export function AnalyticsView({
  comparison,
  busy,
  onOptimizeWithSeed,
}: AnalyticsViewProps) {
  const [seedInput, setSeedInput] = useState<string>("42");

  const handleRun = () => {
    const parsed = Number.parseInt(seedInput, 10);
    onOptimizeWithSeed(Number.isNaN(parsed) ? undefined : parsed);
  };

  if (!comparison) {
    return (
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <BarChart3 size={17} color="#15803d" />
              Algorithm Analytics
            </h2>
            <span className="panel-subtitle">
              Run an optimization snapshot to compare Fixed Order, Nearest Neighbor, and ACO.
            </span>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={handleRun}
          >
            <Play size={14} />
            Run Comparison
          </button>
        </div>
        <p className="muted-note">
          No route snapshot recorded yet. Click <strong>Run Comparison</strong> or
          apply a simulation scenario first.
        </p>
      </div>
    );
  }

  const algos = comparison.algorithms;
  const maxCost = Math.max(...algos.map((a) => a.objective_cost), 0.01);
  const maxDist = Math.max(...algos.map((a) => a.distance_km), 0.01);
  const maxUrgency = Math.max(...algos.map((a) => a.urgency_delay_score), 0.01);

  const conv = comparison.aco_convergence_history;
  const chartW = 540;
  const chartH = 210;
  const padL = 48;
  const padR = 16;
  const padT = 18;
  const padB = 30;

  let minCost = 0;
  let maxConvCost = 1;
  if (conv.length > 0) {
    const allVals = conv.flatMap((c) => [c.best_cost, c.iteration_best_cost]);
    minCost = Math.min(...allVals);
    maxConvCost = Math.max(...allVals);
    if (maxConvCost - minCost < 1e-5) {
      minCost = Math.max(0, minCost - 0.05);
      maxConvCost = maxConvCost + 0.05;
    }
  }

  const mapX = (idx: number) =>
    conv.length <= 1
      ? padL
      : padL + (idx / (conv.length - 1)) * (chartW - padL - padR);
  const mapY = (val: number) =>
    padT +
    ((maxConvCost - val) / Math.max(maxConvCost - minCost, 1e-6)) *
      (chartH - padT - padB);

  const bestLinePoints = conv
    .map((pt, idx) => `${mapX(idx)},${mapY(pt.best_cost)}`)
    .join(" ");
  const iterLinePoints = conv
    .map((pt, idx) => `${mapX(idx)},${mapY(pt.iteration_best_cost)}`)
    .join(" ");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <BarChart3 size={17} color="#15803d" />
              Identical-Snapshot Routing Comparison
            </h2>
            <span className="panel-subtitle">
              Snapshot {comparison.snapshot_id} · Eligible bins:{" "}
              {comparison.eligible_bin_ids.length > 0
                ? comparison.eligible_bin_ids.join(", ")
                : "None (idle)"}
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <label
              htmlFor="aco-seed-input"
              style={{ fontSize: "0.78rem", fontWeight: 600, color: "#526356" }}
            >
              ACO Seed:
            </label>
            <input
              id="aco-seed-input"
              type="number"
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              style={{
                width: 74,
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
              <Play size={14} />
              Re-run Snapshot
            </button>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Algorithm</th>
                <th>Route Sequence</th>
                <th>Distance (km)</th>
                <th>Est. Time (min)</th>
                <th>Urgency Delay (U)</th>
                <th>Objective Cost</th>
                <th>Compute Time (ms)</th>
              </tr>
            </thead>
            <tbody>
              {algos.map((item) => (
                <tr
                  key={item.algorithm}
                  className={item.algorithm === "ACO" ? "selected-row" : undefined}
                >
                  <td>
                    <strong>{algorithmLabel(item.algorithm)}</strong>
                  </td>
                  <td style={{ fontSize: "0.78rem" }}>
                    {item.route.length > 0 ? item.route.join(" → ") : "IDLE"}
                  </td>
                  <td>{item.distance_km.toFixed(2)}</td>
                  <td>{item.estimated_time_min.toFixed(1)}</td>
                  <td>{item.urgency_delay_score.toFixed(4)}</td>
                  <td>
                    <strong>{item.objective_cost.toFixed(4)}</strong>
                  </td>
                  <td>{item.computation_ms.toFixed(2)}</td>
                </tr>
              ))}
              {comparison.exact_optimal && (
                <tr>
                  <td>{algorithmLabel(comparison.exact_optimal.algorithm)}</td>
                  <td style={{ fontSize: "0.78rem" }}>
                    {comparison.exact_optimal.route.length > 0
                      ? comparison.exact_optimal.route.join(" → ")
                      : "IDLE"}
                  </td>
                  <td>{comparison.exact_optimal.distance_km.toFixed(2)}</td>
                  <td>{comparison.exact_optimal.estimated_time_min.toFixed(1)}</td>
                  <td>{comparison.exact_optimal.urgency_delay_score.toFixed(4)}</td>
                  <td>{comparison.exact_optimal.objective_cost.toFixed(4)}</td>
                  <td>{comparison.exact_optimal.computation_ms.toFixed(2)}</td>
                </tr>
              )}
              {comparison.all_bin_reference && (
                <tr style={{ color: "#526356" }}>
                  <td>{algorithmLabel(comparison.all_bin_reference.algorithm)}</td>
                  <td style={{ fontSize: "0.78rem" }}>
                    {comparison.all_bin_reference.route.join(" → ")}
                  </td>
                  <td>{comparison.all_bin_reference.distance_km.toFixed(2)}</td>
                  <td>{comparison.all_bin_reference.estimated_time_min.toFixed(1)}</td>
                  <td>{comparison.all_bin_reference.urgency_delay_score.toFixed(4)}</td>
                  <td>{comparison.all_bin_reference.objective_cost.toFixed(4)}</td>
                  <td>{comparison.all_bin_reference.computation_ms.toFixed(2)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Metric Trade-off Comparison</h3>
              <span className="panel-subtitle">
                Lower distance, urgency delay, and objective cost are better
              </span>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {algos.map((item) => (
              <div
                key={item.algorithm}
                style={{
                  padding: "10px 12px",
                  borderRadius: 8,
                  background: "var(--surface-alt)",
                  border: "1px solid var(--border)",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: "0.82rem",
                    fontWeight: 700,
                    marginBottom: 6,
                  }}
                >
                  <span>{algorithmLabel(item.algorithm)}</span>
                  <span>Cost {item.objective_cost.toFixed(4)}</span>
                </div>
                <div style={{ display: "grid", gap: 5, fontSize: "0.74rem" }}>
                  <div className="fill-bar-wrap">
                    <span style={{ width: 64, color: "#526356" }}>Distance</span>
                    <div className="fill-track">
                      <div
                        className="fill-bar"
                        style={{
                          width: `${(item.distance_km / maxDist) * 100}%`,
                          background: "#0284c7",
                        }}
                      />
                    </div>
                    <span style={{ width: 58, textAlign: "right" }}>
                      {item.distance_km.toFixed(2)} km
                    </span>
                  </div>
                  <div className="fill-bar-wrap">
                    <span style={{ width: 64, color: "#526356" }}>Urgency</span>
                    <div className="fill-track">
                      <div
                        className="fill-bar"
                        style={{
                          width: `${(item.urgency_delay_score / maxUrgency) * 100}%`,
                          background: "#d97706",
                        }}
                      />
                    </div>
                    <span style={{ width: 58, textAlign: "right" }}>
                      {item.urgency_delay_score.toFixed(3)}
                    </span>
                  </div>
                  <div className="fill-bar-wrap">
                    <span style={{ width: 64, color: "#526356" }}>Objective</span>
                    <div className="fill-track">
                      <div
                        className="fill-bar"
                        style={{
                          width: `${(item.objective_cost / maxCost) * 100}%`,
                          background: "#15803d",
                        }}
                      />
                    </div>
                    <span style={{ width: 58, textAlign: "right" }}>
                      {item.objective_cost.toFixed(4)}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">ACO Convergence History</h3>
              <span className="panel-subtitle">
                Objective cost across {conv.length} iteration(s)
              </span>
            </div>
          </div>

          {conv.length === 0 ? (
            <p className="muted-note">
              Convergence trace available when 1 or more bins are eligible.
            </p>
          ) : (
            <>
              <svg
                className="chart-svg"
                viewBox={`0 0 ${chartW} ${chartH}`}
                role="img"
                aria-label="ACO convergence chart"
              >
                <line
                  x1={padL}
                  y1={padT}
                  x2={padL}
                  y2={chartH - padB}
                  stroke="#cbd5e1"
                />
                <line
                  x1={padL}
                  y1={chartH - padB}
                  x2={chartW - padR}
                  y2={chartH - padB}
                  stroke="#cbd5e1"
                />
                <text x={6} y={padT + 8} fontSize={10} fill="#526356">
                  {maxConvCost.toFixed(3)}
                </text>
                <text x={6} y={chartH - padB} fontSize={10} fill="#526356">
                  {minCost.toFixed(3)}
                </text>
                <text
                  x={padL}
                  y={chartH - 10}
                  fontSize={10}
                  fill="#526356"
                >
                  Iter 1
                </text>
                <text
                  x={chartW - padR}
                  y={chartH - 10}
                  textAnchor="end"
                  fontSize={10}
                  fill="#526356"
                >
                  Iter {conv[conv.length - 1].iteration}
                </text>
                {conv.length > 1 && (
                  <>
                    <polyline
                      fill="none"
                      stroke="#94a3b8"
                      strokeWidth={1.6}
                      strokeDasharray="4 3"
                      points={iterLinePoints}
                    />
                    <polyline
                      fill="none"
                      stroke="#15803d"
                      strokeWidth={2.5}
                      points={bestLinePoints}
                    />
                  </>
                )}
              </svg>
              <div className="map-legend">
                <span className="legend-item">
                  <span className="dot" style={{ background: "#15803d" }} />
                  Global Best Cost
                </span>
                <span className="legend-item">
                  <span className="dot" style={{ background: "#94a3b8" }} />
                  Iteration Best Cost
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
