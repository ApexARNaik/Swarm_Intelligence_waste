import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, ShieldCheck } from "lucide-react";
import type { BinDetail, BinHistoryResponse } from "../types/api";
import {
  formatNumber,
  formatUtcTime,
  gasToneFromLabel,
  statusColor,
} from "../utils/format";

interface BinCardsGridProps {
  bins: BinDetail[];
  selectedBinId: string | null;
  selectedHistory: BinHistoryResponse | null;
  busy: boolean;
  onSelectBin: (binId: string) => void;
  onCollectBin: (binId: string) => void;
  onSetNormalBaseline: (binId: string) => void;
}

export function BinCardsGrid({
  bins,
  selectedBinId,
  selectedHistory,
  busy,
  onSelectBin,
  onCollectBin,
  onSetNormalBaseline,
}: BinCardsGridProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const toggleExpand = (binId: string) => {
    const next = expandedId === binId ? null : binId;
    setExpandedId(next);
    if (next) {
      onSelectBin(binId);
    }
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Bin Monitoring</h2>
          <span className="panel-subtitle">
            Expand any card for raw sensor ADC readings and history
          </span>
        </div>
      </div>

      <div className="bin-cards-grid">
        {bins.map((bin) => {
          const isExpanded = expandedId === bin.bin_id;
          const isPhysical = bin.source === "PHYSICAL";
          const fill = bin.current_fill_percent;
          const color = statusColor(bin.status);
          const gTone = gasToneFromLabel(bin.gas_status_label);
          const gasLabel =
            isPhysical ? `${bin.gas_sensor_type}: ${bin.gas_status_label}` : bin.gas_status_label;

          return (
            <div
              key={bin.bin_id}
              className={`bin-card ${selectedBinId === bin.bin_id ? "active" : ""}`}
            >
              <div className="bin-card-top">
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <strong>{bin.bin_id}</strong>
                  <span className={`source-tag ${bin.source}`}>
                    {isPhysical ? "Physical" : "Virtual"}
                  </span>
                </div>
                <span className="status-tag" style={{ background: color }}>
                  {bin.status}
                </span>
              </div>

              <div className="bin-fill-block">
                <div className="bin-fill-row">
                  <span>Fill Level</span>
                  <strong>{formatNumber(fill, 1, "%")}</strong>
                </div>
                <div className="fill-track">
                  <div
                    className="fill-bar"
                    style={{
                      width: `${fill !== null ? Math.min(fill, 100) : 0}%`,
                      background: color,
                    }}
                  />
                </div>
              </div>

              <div className="bin-metrics-row">
                <div>
                  <span>Temp</span>
                  <strong>{formatNumber(bin.current_temperature_c, 1, " °C")}</strong>
                </div>
                <div>
                  <span>Humidity</span>
                  <strong>{formatNumber(bin.current_humidity_percent, 0, "%")}</strong>
                </div>
                <div>
                  <span>Attraction S</span>
                  <strong>{bin.sensor_attraction.toFixed(2)}</strong>
                </div>
              </div>

              <div className="bin-gas-row">
                <span
                  className={`pill ${
                    gTone === "elevated"
                      ? "err"
                      : gTone === "normal"
                        ? "ok"
                        : "warn"
                  }`}
                >
                  {gasLabel}
                </span>
              </div>

              <div className="bin-card-actions">
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={busy}
                  onClick={() => onCollectBin(bin.bin_id)}
                >
                  <CheckCircle2 size={13} color="#15803d" />
                  Collect
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => toggleExpand(bin.bin_id)}
                  aria-expanded={isExpanded}
                >
                  {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                  {isExpanded ? "Hide" : "Details"}
                </button>
              </div>

              {isExpanded && (
                <div className="bin-expanded">
                  <div className="bin-expanded-grid">
                    <span>
                      Priority: <strong>{bin.priority.toFixed(3)}</strong>
                    </span>
                    <span>
                      {isPhysical ? "MQ135 RAW" : "Gas RAW"}:{" "}
                      <strong>{bin.gas_raw ?? "—"}</strong>
                    </span>
                    <span>
                      Distance:{" "}
                      <strong>
                        {formatNumber(bin.current_distance_cm, 1, " cm")}
                      </strong>
                    </span>
                    {isPhysical && (
                      <>
                        <span>
                          Baseline:{" "}
                          <strong>
                            {bin.gas_baseline_raw !== null
                              ? bin.gas_baseline_raw.toFixed(0)
                              : "Not set"}
                          </strong>
                        </span>
                        <span>
                          Deviation:{" "}
                          <strong>
                            {bin.gas_deviation_percent !== null
                              ? `${bin.gas_deviation_percent >= 0 ? "+" : ""}${bin.gas_deviation_percent.toFixed(1)}%`
                              : "—"}
                          </strong>
                        </span>
                      </>
                    )}
                    <span>
                      Updated: <strong>{formatUtcTime(bin.last_seen)}</strong>
                    </span>
                  </div>

                  {isPhysical && (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      style={{ marginTop: 8, width: "100%" }}
                      disabled={busy || bin.gas_raw === null}
                      onClick={() => onSetNormalBaseline(bin.bin_id)}
                    >
                      <ShieldCheck size={13} />
                      Set Normal Baseline
                    </button>
                  )}

                  {selectedBinId === bin.bin_id &&
                    selectedHistory &&
                    selectedHistory.readings.length > 0 && (
                      <div className="mini-history">
                        <span>Recent Readings ({selectedHistory.total} total)</span>
                        {selectedHistory.readings.slice(0, 3).map((r) => (
                          <div key={r.reading_id} className="mini-history-row">
                            <span>{formatUtcTime(r.received_at)}</span>
                            <span>{formatNumber(r.fill_percent, 0, "%")}</span>
                            <span>ADC {r.gas_raw ?? "—"}</span>
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
