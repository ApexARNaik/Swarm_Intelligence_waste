import { RefreshCw, Route } from "lucide-react";
import type { RouteCurrentResponse } from "../types/api";
import { formatUtcTime } from "../utils/format";

interface RoutePanelProps {
  route: RouteCurrentResponse | null;
  busy: boolean;
  onRecalculate: () => void;
}

export function RoutePanel({ route, busy, onRecalculate }: RoutePanelProps) {
  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <Route size={17} color="#15803d" />
            Route Optimization (ACO)
          </h2>
          <span className="panel-subtitle">
            {route
              ? `Snapshot ${route.snapshot_id} · Trigger: ${route.trigger_reason}`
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
          Recalculate Route
        </button>
      </div>

      {!route ? (
        <p className="muted-note">
          Click <strong>Recalculate Route</strong> or load a simulation scenario to
          compute an Ant Colony Optimization collection plan.
        </p>
      ) : (
        <>
          <div className="route-stops" aria-label="Recommended route">
            {route.route.length === 0 ? (
              <span>Idle route — no eligible bins require collection.</span>
            ) : (
              route.route.map((stop, idx) => (
                <span key={`${stop}-${idx}`} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <span
                    className={`route-stop-chip ${stop === "DEPOT" ? "depot" : ""}`}
                  >
                    {stop}
                  </span>
                  {idx < route.route.length - 1 && <span>→</span>}
                </span>
              ))
            )}
          </div>

          <div className="metrics-mini-grid">
            <div className="mini-stat">
              <span>Total Distance (Synthetic)</span>
              <strong>{route.distance_km.toFixed(2)} km</strong>
            </div>
            <div className="mini-stat">
              <span>Estimated Travel Time</span>
              <strong>{route.estimated_time_min.toFixed(1)} min</strong>
            </div>
            <div className="mini-stat">
              <span>Eligible Bins Served</span>
              <strong>
                {route.visited_bins} / {route.eligible_bins}
              </strong>
            </div>
            <div className="mini-stat">
              <span>Objective Cost (U={route.urgency_delay_score.toFixed(3)})</span>
              <strong>{route.objective_cost.toFixed(4)}</strong>
            </div>
          </div>

          <p className="muted-note">
            Generated at {formatUtcTime(route.created_at)} · Compute time:{" "}
            {route.computation_ms.toFixed(2)} ms ({route.distance_basis})
          </p>

          {route.excluded_bins.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <span
                style={{
                  fontSize: "0.75rem",
                  fontWeight: 700,
                  color: "#526356",
                }}
              >
                Excluded Bins
              </span>
              <ul
                style={{
                  margin: "4px 0 0",
                  paddingLeft: 18,
                  fontSize: "0.77rem",
                  color: "#526356",
                }}
              >
                {route.excluded_bins.map((ex) => (
                  <li key={ex.bin_id}>
                    <strong>{ex.bin_id}</strong> ({ex.status}): {ex.reason}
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
