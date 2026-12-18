import { RefreshCw, Route } from "lucide-react";
import type { RouteComparisonResponse, RouteCurrentResponse } from "../types/api";
import { formatUtcTime, percentImprovement } from "../utils/format";

interface RoutePanelProps {
  route: RouteCurrentResponse | null;
  comparison: RouteComparisonResponse | null;
  busy: boolean;
  onRecalculate: () => void;
}

export function RoutePanel({
  route,
  comparison,
  busy,
  onRecalculate,
}: RoutePanelProps) {
  const convAllBin = comparison?.all_bin_reference ?? null;
  const origAco =
    comparison?.algorithms.find((a) => a.algorithm === "ACO") ?? null;
  const sdAco =
    comparison?.algorithms.find((a) => a.algorithm === "SD_ACO") ?? null;

  const distSavedVsConv =
    convAllBin && route && convAllBin.distance_km > 0
      ? percentImprovement(convAllBin.distance_km, route.distance_km)
      : null;

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <Route size={17} color="#15803d" />
            Recommended Collection Sequence
          </h2>
          <span className="panel-subtitle">
            {route
              ? `SD-ACO · Updated ${formatUtcTime(route.created_at)}`
              : "No route calculated yet"}
          </span>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={onRecalculate}
        >
          <RefreshCw size={14} />
          Recalculate
        </button>
      </div>

      {!route ? (
        <p className="muted-note">
          Click <strong>Recalculate</strong> or load a scenario to generate a
          Sensor-Driven ACO route.
        </p>
      ) : (
        <>
          <div className="route-stops" aria-label="Recommended route">
            {route.route.length === 0 ? (
              <span>No bins currently meet collection thresholds (idle route).</span>
            ) : (
              route.route.map((stop, idx) => (
                <span
                  key={`${stop}-${idx}`}
                  style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                >
                  <span
                    className={`route-stop-chip ${stop === "DEPOT" ? "depot" : ""}`}
                  >
                    {stop !== "DEPOT" && idx > 0 && idx < route.route.length - 1
                      ? `${idx}. ${stop}`
                      : stop}
                  </span>
                  {idx < route.route.length - 1 && <span>→</span>}
                </span>
              ))
            )}
          </div>

          <div className="metrics-mini-grid">
            <div className="mini-stat">
              <span>Optimized Distance</span>
              <strong>{route.distance_km.toFixed(2)} km</strong>
            </div>
            <div className="mini-stat">
              <span>Estimated Time</span>
              <strong>{route.estimated_time_min.toFixed(1)} min</strong>
            </div>
            <div className="mini-stat">
              <span>Eligible Bins Served</span>
              <strong>
                {route.visited_bins} / {route.eligible_bins}
              </strong>
            </div>
            <div className="mini-stat">
              <span>Objective Cost</span>
              <strong>{route.objective_cost.toFixed(4)}</strong>
            </div>
          </div>

          {convAllBin && (
            <div className="mini-compare-box">
              <div>
                <span>Conventional All-Bin Route:</span>{" "}
                <strong>{convAllBin.distance_km.toFixed(2)} km</strong>{" "}
                ({convAllBin.visited_bins} bins)
                {distSavedVsConv !== null && (
                  <em className="best-tag" style={{ marginLeft: 6 }}>
                    {distSavedVsConv >= 0
                      ? `${distSavedVsConv.toFixed(1)}% shorter`
                      : `${Math.abs(distSavedVsConv).toFixed(1)}% longer`}
                  </em>
                )}
              </div>
              {origAco && sdAco && (
                <div style={{ marginTop: 4 }}>
                  <span>Original ACO Cost:</span>{" "}
                  <strong>{origAco.objective_cost.toFixed(4)}</strong> vs{" "}
                  <span>SD-ACO Cost:</span>{" "}
                  <strong>{sdAco.objective_cost.toFixed(4)}</strong>
                </div>
              )}
            </div>
          )}

          {route.excluded_bins.length > 0 && (
            <div className="excluded-list">
              <span className="excluded-title">Skipped Bins</span>
              <ul>
                {route.excluded_bins.map((ex) => (
                  <li key={ex.bin_id}>
                    <strong>{ex.bin_id}</strong> ({ex.status}) — {ex.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}
