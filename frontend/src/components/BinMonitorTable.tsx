import { CheckCircle2 } from "lucide-react";
import type { BinDetail, BinHistoryResponse } from "../types/api";
import {
  formatNumber,
  formatUtcTime,
  gasTone,
  statusColor,
} from "../utils/format";

interface BinMonitorTableProps {
  bins: BinDetail[];
  selectedBinId: string | null;
  selectedHistory: BinHistoryResponse | null;
  busy: boolean;
  onSelectBin: (binId: string) => void;
  onCollectBin: (binId: string) => void;
}

export function BinMonitorTable({
  bins,
  selectedBinId,
  selectedHistory,
  busy,
  onSelectBin,
  onCollectBin,
}: BinMonitorTableProps) {
  const selectedBin = bins.find((b) => b.bin_id === selectedBinId) ?? null;

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Bin Telemetry Monitor</h2>
          <span className="panel-subtitle">
            Click any bin row to inspect recent observations. Physical and simulated sources remain isolated.
          </span>
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Bin ID</th>
              <th>Source</th>
              <th>Status</th>
              <th>Fill Level</th>
              <th>MQ2 Raw</th>
              <th>Gas Indicator</th>
              <th>Temp</th>
              <th>Humidity</th>
              <th>Priority</th>
              <th>Last Updated</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {bins.map((bin) => {
              const fill = bin.current_fill_percent;
              const tone = gasTone(bin.gas_indicator);
              const color = statusColor(bin.status);
              return (
                <tr
                  key={bin.bin_id}
                  className={`clickable ${
                    selectedBinId === bin.bin_id ? "selected-row" : ""
                  }`}
                  onClick={() => onSelectBin(bin.bin_id)}
                >
                  <td>
                    <strong>{bin.bin_id}</strong>
                  </td>
                  <td>
                    <span className={`source-tag ${bin.source}`}>
                      {bin.source}
                    </span>
                  </td>
                  <td>
                    <span
                      className="status-tag"
                      style={{ background: color }}
                    >
                      {bin.status}
                    </span>
                  </td>
                  <td>
                    <div className="fill-bar-wrap">
                      <div className="fill-track">
                        <div
                          className="fill-bar"
                          style={{
                            width: `${fill !== null ? Math.min(fill, 100) : 0}%`,
                            background: color,
                          }}
                        />
                      </div>
                      <span style={{ minWidth: 42 }}>
                        {formatNumber(fill, 1, "%")}
                      </span>
                    </div>
                  </td>
                  <td>
                    {bin.current_mq2_raw !== null ? bin.current_mq2_raw : "—"}
                  </td>
                  <td>
                    <span
                      className={`pill ${
                        tone === "elevated"
                          ? "err"
                          : tone === "normal"
                            ? "ok"
                            : ""
                      }`}
                    >
                      {bin.gas_indicator}
                    </span>
                  </td>
                  <td>{formatNumber(bin.current_temperature_c, 1, " °C")}</td>
                  <td>{formatNumber(bin.current_humidity_percent, 1, "%")}</td>
                  <td>{bin.priority.toFixed(3)}</td>
                  <td>{formatUtcTime(bin.last_seen)}</td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() => onCollectBin(bin.bin_id)}
                      title="Record operator-confirmed collection"
                    >
                      <CheckCircle2 size={13} color="#15803d" />
                      Collect
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {selectedBin && (
        <div
          style={{
            marginTop: 14,
            paddingTop: 12,
            borderTop: "1px solid var(--border)",
          }}
        >
          <div className="panel-header" style={{ marginBottom: 8 }}>
            <h3 style={{ margin: 0, fontSize: "0.88rem" }}>
              {selectedBin.bin_id} Detail ({selectedBin.source}) —{" "}
              {selectedBin.label}
            </h3>
            <span className="panel-subtitle">
              Coords: ({selectedBin.location_x}, {selectedBin.location_y})
              {selectedBin.source === "PHYSICAL" &&
                ` · RSSI: ${
                  selectedBin.rssi_dbm !== null
                    ? `${selectedBin.rssi_dbm} dBm`
                    : "—"
                } · Packet #${selectedBin.packet_id ?? "—"}`}
            </span>
          </div>

          {selectedHistory && selectedHistory.readings.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Fill %</th>
                    <th>Distance (cm)</th>
                    <th>MQ2 Raw</th>
                    <th>Gas</th>
                    <th>Temp (°C)</th>
                    <th>Humidity (%)</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedHistory.readings.slice(0, 5).map((r) => (
                    <tr key={r.reading_id}>
                      <td>{formatUtcTime(r.received_at)}</td>
                      <td>{formatNumber(r.fill_percent, 1, "%")}</td>
                      <td>{formatNumber(r.distance_cm, 1)}</td>
                      <td>{r.mq2_raw !== null ? r.mq2_raw : "—"}</td>
                      <td>{r.gas_indicator}</td>
                      <td>{formatNumber(r.temperature_c, 1)}</td>
                      <td>{formatNumber(r.humidity_percent, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted-note">
              No persisted historical readings yet for {selectedBin.bin_id}.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
