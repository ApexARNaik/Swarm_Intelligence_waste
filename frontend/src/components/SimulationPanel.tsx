import { useState } from "react";
import { Play, RotateCcw, Sliders, Square } from "lucide-react";
import type {
  GasIndicator,
  SimulationBinPatch,
  SimulationStatusResponse,
} from "../types/api";

interface SimulationPanelProps {
  simulation: SimulationStatusResponse | null;
  busy: boolean;
  onStart: () => void;
  onStop: () => void;
  onReset: () => void;
  onApplyScenario: (scenario: string) => void;
  onPatchBin: (binId: string, patch: SimulationBinPatch) => void;
}

export function SimulationPanel({
  simulation,
  busy,
  onStart,
  onStop,
  onReset,
  onApplyScenario,
  onPatchBin,
}: SimulationPanelProps) {
  const virtualBins = simulation?.bins ?? [];
  const [selectedId, setSelectedId] = useState<string>("BIN_02");
  const [scenario, setScenario] = useState<string>("normal_operation");
  const [fillPercent, setFillPercent] = useState<number>(45);
  const [fillRate, setFillRate] = useState<number>(1.5);
  const [mq2Raw, setMq2Raw] = useState<number>(620);
  const [gasIndicator, setGasIndicator] = useState<GasIndicator>("NORMAL");
  const [temperature, setTemperature] = useState<number>(26.5);
  const [humidity, setHumidity] = useState<number>(60);

  const selectedBin =
    virtualBins.find((b) => b.bin_id === selectedId) ?? virtualBins[0] ?? null;

  const handleSelectBin = (newId: string) => {
    setSelectedId(newId);
    const next = virtualBins.find((b) => b.bin_id === newId);
    if (!next) return;
    setFillPercent(next.fill_percent ?? 0);
    setFillRate(next.fill_rate_per_min);
    setMq2Raw(next.mq2_raw ?? 600);
    setGasIndicator(next.gas_indicator);
    setTemperature(next.temperature_c ?? 26.5);
    setHumidity(next.humidity_percent ?? 60);
  };

  const handleApplyOverrides = () => {
    if (!selectedBin) return;
    onPatchBin(selectedBin.bin_id, {
      fill_percent: fillPercent,
      fill_rate_per_min: fillRate,
      mq2_raw: mq2Raw,
      gas_indicator: gasIndicator,
      temperature_c: temperature,
      humidity_percent: humidity,
    });
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <Sliders size={17} color="#15803d" />
            Virtual Bin Simulation Controls
          </h2>
          <span className="panel-subtitle">
            Controls BIN_02–BIN_05 only. Physical BIN_01 telemetry is isolated and never modified.
          </span>
        </div>
        <span className={`pill ${simulation?.running ? "ok" : ""}`}>
          {simulation?.running
            ? `Running (Tick #${simulation.tick_count})`
            : "Stopped"}
        </span>
      </div>

      <div className="btn-row" style={{ marginTop: 0, marginBottom: 14 }}>
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || simulation?.running}
          onClick={onStart}
        >
          <Play size={14} />
          Start Simulation
        </button>
        <button
          type="button"
          className="btn"
          disabled={busy || !simulation?.running}
          onClick={onStop}
        >
          <Square size={14} />
          Stop Simulation
        </button>
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={onReset}
        >
          <RotateCcw size={14} />
          Reset Virtual Bins
        </button>
      </div>

      <div
        style={{
          display: "flex",
          gap: 8,
          alignItems: "flex-end",
          marginBottom: 14,
          paddingBottom: 14,
          borderBottom: "1px solid var(--border)",
        }}
      >
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor="scenario-select">Demonstration Scenario</label>
          <select
            id="scenario-select"
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
          >
            {(simulation?.available_scenarios ?? [
              "normal_operation",
              "multiple_critical",
              "rapidly_filling_bin",
              "elevated_gas_response",
              "offline_bin",
              "all_bins_requiring_collection",
            ]).map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={() => onApplyScenario(scenario)}
        >
          Load Scenario
        </button>
      </div>

      {selectedBin && (
        <>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="sim-bin-select">Select Virtual Bin</label>
              <select
                id="sim-bin-select"
                value={selectedBin.bin_id}
                onChange={(e) => handleSelectBin(e.target.value)}
              >
                {virtualBins.map((b) => (
                  <option key={b.bin_id} value={b.bin_id}>
                    {b.bin_id} ({b.online ? "Online" : "Offline"})
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label htmlFor="sim-gas-select">Gas Response Indicator</label>
              <select
                id="sim-gas-select"
                value={gasIndicator}
                onChange={(e) => setGasIndicator(e.target.value as GasIndicator)}
              >
                <option value="NORMAL">NORMAL</option>
                <option value="ELEVATED">ELEVATED</option>
                <option value="UNKNOWN">UNKNOWN</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="sim-fill-range">
                Fill Level: {fillPercent.toFixed(0)}%
              </label>
              <input
                id="sim-fill-range"
                type="range"
                min={0}
                max={100}
                step={1}
                value={fillPercent}
                onChange={(e) => setFillPercent(Number(e.target.value))}
              />
            </div>

            <div className="field">
              <label htmlFor="sim-fill-rate">Fill Rate (%/min)</label>
              <input
                id="sim-fill-rate"
                type="number"
                min={0}
                max={60}
                step={0.5}
                value={fillRate}
                onChange={(e) => setFillRate(Number(e.target.value))}
              />
            </div>

            <div className="field">
              <label htmlFor="sim-mq2">MQ2 Raw ADC</label>
              <input
                id="sim-mq2"
                type="number"
                min={0}
                max={4095}
                value={mq2Raw}
                onChange={(e) => setMq2Raw(Number(e.target.value))}
              />
            </div>

            <div className="field">
              <label htmlFor="sim-temp">Temperature (°C)</label>
              <input
                id="sim-temp"
                type="number"
                step={0.5}
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
              />
            </div>

            <div className="field">
              <label htmlFor="sim-humidity">Humidity (%)</label>
              <input
                id="sim-humidity"
                type="number"
                min={0}
                max={100}
                step={1}
                value={humidity}
                onChange={(e) => setHumidity(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              onClick={handleApplyOverrides}
            >
              Apply Bin Values
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy}
              onClick={() =>
                onPatchBin(selectedBin.bin_id, {
                  fill_percent: 92,
                  online: true,
                })
              }
            >
              Simulate Critical (92%)
            </button>
            <button
              type="button"
              className={`btn ${selectedBin.online ? "btn-danger" : "btn-primary"}`}
              disabled={busy}
              onClick={() =>
                onPatchBin(selectedBin.bin_id, {
                  online: !selectedBin.online,
                })
              }
            >
              {selectedBin.online ? "Mark Bin Offline" : "Restore Bin Online"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
