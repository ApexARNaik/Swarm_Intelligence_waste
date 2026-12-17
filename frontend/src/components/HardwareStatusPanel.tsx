import { Cpu, Radio } from "lucide-react";
import type { BinDetail, HealthResponse } from "../types/api";
import { formatUtcTime } from "../utils/format";

interface HardwareStatusPanelProps {
  health: HealthResponse | null;
  physicalBin: BinDetail | null;
}

export function HardwareStatusPanel({
  health,
  physicalBin,
}: HardwareStatusPanelProps) {
  const gw = health?.serial_gateway;

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <Radio size={17} color="#15803d" />
            Hardware & Gateway Diagnostics
          </h2>
          <span className="panel-subtitle">
            Live ESP8266 USB serial gateway & ESP32 LoRa node (BIN_01) status
          </span>
        </div>
        <span
          className={`pill ${gw?.connected ? "ok" : "warn"}`}
        >
          {gw?.connected ? "Gateway Connected" : "Gateway Disconnected"}
        </span>
      </div>

      <div className="kv-list" style={{ marginBottom: 14 }}>
        <div className="kv-item">
          <span>Gateway Port / Baud</span>
          <strong>
            {gw?.port ?? "Not configured"} · {gw?.baud_rate ?? 115200} bps
          </strong>
        </div>
        <div className="kv-item">
          <span>Gateway Status</span>
          <strong>{gw?.status ?? "unavailable"}</strong>
        </div>
        <div className="kv-item">
          <span>Gateway Ready Banner</span>
          <strong>{gw?.gateway_ready ? "Received" : "Not received"}</strong>
        </div>
        <div className="kv-item">
          <span>Reconnect Attempts</span>
          <strong>{gw?.reconnect_attempts ?? 0}</strong>
        </div>
        <div className="kv-item">
          <span>Packets (Accepted / Rx)</span>
          <strong>
            {gw?.packets_accepted ?? 0} / {gw?.packets_received ?? 0}
          </strong>
        </div>
        <div className="kv-item">
          <span>Duplicates / Malformed</span>
          <strong>
            {gw?.packets_duplicate ?? 0} / {gw?.packets_malformed ?? 0}
          </strong>
        </div>
        <div className="kv-item">
          <span>Sequence Gaps (Missed)</span>
          <strong>
            {gw?.sequence_gaps ?? 0} ({gw?.missed_packets ?? 0})
          </strong>
        </div>
        <div className="kv-item">
          <span>Last Gateway RSSI / SNR</span>
          <strong>
            {gw?.last_rssi_dbm !== null && gw?.last_rssi_dbm !== undefined
              ? `${gw.last_rssi_dbm} dBm`
              : "—"}
            {" / "}
            {gw?.last_snr_db !== null && gw?.last_snr_db !== undefined
              ? `${gw.last_snr_db} dB`
              : "—"}
          </strong>
        </div>
      </div>

      <div
        style={{
          paddingTop: 12,
          borderTop: "1px solid var(--border)",
        }}
      >
        <h3
          style={{
            margin: "0 0 8px",
            fontSize: "0.86rem",
            display: "flex",
            alignItems: "center",
            gap: 6,
          }}
        >
          <Cpu size={15} color="#15803d" />
          Physical Node (BIN_01)
        </h3>
        <div className="kv-list">
          <div className="kv-item">
            <span>Node Status</span>
            <strong>{physicalBin?.status ?? "OFFLINE"}</strong>
          </div>
          <div className="kv-item">
            <span>Last Physical Packet</span>
            <strong>{formatUtcTime(physicalBin?.last_seen ?? null)}</strong>
          </div>
          <div className="kv-item">
            <span>Boot ID / Sequence</span>
            <strong>
              {physicalBin?.boot_id ?? "—"} / #{physicalBin?.packet_id ?? "—"}
            </strong>
          </div>
          <div className="kv-item">
            <span>Physical RSSI / SNR</span>
            <strong>
              {physicalBin?.rssi_dbm !== null &&
              physicalBin?.rssi_dbm !== undefined
                ? `${physicalBin.rssi_dbm} dBm`
                : "—"}{" "}
              /{" "}
              {physicalBin?.snr_db !== null && physicalBin?.snr_db !== undefined
                ? `${physicalBin.snr_db} dB`
                : "—"}
            </strong>
          </div>
        </div>
        {gw?.last_error && (
          <p className="muted-note" style={{ color: "var(--red)" }}>
            Last serial error: {gw.last_error}
          </p>
        )}
      </div>
    </div>
  );
}
