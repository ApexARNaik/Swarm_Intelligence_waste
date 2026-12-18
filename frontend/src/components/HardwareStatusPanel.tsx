import { Cpu, Radio, ShieldCheck, Trash2 } from "lucide-react";
import type {
  BinDetail,
  GasBaselineResponse,
  HealthResponse,
} from "../types/api";
import { formatUtcTime, gasToneFromLabel } from "../utils/format";

interface HardwareStatusPanelProps {
  health: HealthResponse | null;
  physicalBin: BinDetail | null;
  gasBaseline: GasBaselineResponse | null;
  busy: boolean;
  onSetNormalBaseline: () => void;
  onClearBaseline: () => void;
}

export function HardwareStatusPanel({
  health,
  physicalBin,
  gasBaseline,
  busy,
  onSetNormalBaseline,
  onClearBaseline,
}: HardwareStatusPanelProps) {
  const gw = health?.serial_gateway;
  const baselineConfigured =
    gasBaseline?.configured ?? physicalBin?.gas_baseline_configured ?? false;
  const rawAdc = gasBaseline?.current_gas_raw ?? physicalBin?.gas_raw ?? null;
  const statusLabel =
    gasBaseline?.gas_status_label ??
    physicalBin?.gas_status_label ??
    "Baseline not set";
  const gTone = gasToneFromLabel(statusLabel);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* MQ135 Baseline Calibration Card */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <ShieldCheck size={17} color="#15803d" />
              MQ135 Gas Baseline (BIN_01)
            </h2>
            <span className="panel-subtitle">
              Captures recent physical ADC readings under normal air as a relative reference
            </span>
          </div>
          <span
            className={`pill ${
              gTone === "elevated"
                ? "err"
                : gTone === "normal"
                  ? "ok"
                  : "warn"
            }`}
          >
            {statusLabel}
          </span>
        </div>

        <div className="kv-list" style={{ marginBottom: 12 }}>
          <div className="kv-item">
            <span>MQ135 RAW</span>
            <strong>{rawAdc !== null ? rawAdc : "—"}</strong>
          </div>
          <div className="kv-item">
            <span>Normal Baseline RAW</span>
            <strong>
              {baselineConfigured && gasBaseline?.baseline_raw !== null
                ? `${gasBaseline?.baseline_raw?.toFixed(1)} (n=${gasBaseline?.sample_count ?? 1})`
                : "Not set"}
            </strong>
          </div>
          <div className="kv-item">
            <span>Relative Deviation</span>
            <strong>
              {physicalBin?.gas_deviation_percent !== null &&
              physicalBin?.gas_deviation_percent !== undefined
                ? `${physicalBin.gas_deviation_percent >= 0 ? "+" : ""}${physicalBin.gas_deviation_percent.toFixed(1)}%`
                : "—"}
            </strong>
          </div>
          <div className="kv-item">
            <span>Elevated Threshold</span>
            <strong>
              {baselineConfigured && gasBaseline?.baseline_raw
                ? `>= ${(
                    gasBaseline.baseline_raw *
                    (gasBaseline.elevated_relative_ratio || 1.5)
                  ).toFixed(0)} (${gasBaseline.elevated_relative_ratio}×)`
                : "1.5× baseline"}
            </strong>
          </div>
        </div>

        <div className="btn-row" style={{ marginTop: 0 }}>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy || rawAdc === null}
            onClick={onSetNormalBaseline}
          >
            <ShieldCheck size={14} />
            Set Normal Baseline
          </button>
          {baselineConfigured && (
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={onClearBaseline}
            >
              <Trash2 size={14} />
              Clear Baseline
            </button>
          )}
        </div>

        <p className="muted-note">
          Relative ADC indicator only — never interpreted as calibrated ppm,
          hazardous gas concentration, or safety certification.
        </p>
      </div>

      {/* Hardware & Gateway Diagnostics */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">
              <Radio size={17} color="#15803d" />
              Hardware &amp; Gateway Diagnostics
            </h2>
            <span className="panel-subtitle">
              ESP8266 USB serial gateway ({gw?.gateway_id ?? "GW_01"}) &amp; ESP32 node (BIN_01)
            </span>
          </div>
          <span className={`pill ${gw?.connected ? "ok" : "warn"}`}>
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
            <span>Ready Banner</span>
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
            <span>Gateway RSSI / SNR</span>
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

        <div style={{ paddingTop: 12, borderTop: "1px solid var(--border)" }}>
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
                {physicalBin?.snr_db !== null &&
                physicalBin?.snr_db !== undefined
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
    </div>
  );
}
