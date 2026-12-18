import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Leaf,
  RefreshCw,
  Sliders,
  Sparkles,
  Trash2,
} from "lucide-react";
import { BinCardsGrid } from "./components/BinCardsGrid";
import { CampusMap } from "./components/CampusMap";
import { HardwareStatusPanel } from "./components/HardwareStatusPanel";
import { RoutePanel } from "./components/RoutePanel";
import { SimulationPanel } from "./components/SimulationPanel";
import { SwarmIntelligenceView } from "./components/SwarmIntelligenceView";
import { useWasteDashboard } from "./hooks/useWasteDashboard";

type TabKey = "overview" | "swarm" | "controls";

export function App() {
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const dash = useWasteDashboard(4000);

  const physicalBin = dash.bins.find((b) => b.bin_id === "BIN_01") ?? null;
  const eligibleCount = dash.bins.filter((b) => b.eligible).length;
  const criticalCount = dash.bins.filter((b) => b.status === "CRITICAL").length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <Leaf size={20} />
          </div>
          <div>
            <h1>Swarm Waste Collection</h1>
            <p>IoT LoRa Node + Simulated Fleet + ACO Routing</p>
          </div>
        </div>

        <nav className="nav-tabs" aria-label="Dashboard sections">
          <button
            type="button"
            className={`nav-tab ${activeTab === "overview" ? "active" : ""}`}
            onClick={() => setActiveTab("overview")}
          >
            <Activity size={15} />
            Overview
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "swarm" ? "active" : ""}`}
            onClick={() => setActiveTab("swarm")}
          >
            <Sparkles size={15} />
            Swarm Intelligence
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "controls" ? "active" : ""}`}
            onClick={() => setActiveTab("controls")}
          >
            <Sliders size={15} />
            Controls &amp; Diagnostics
          </button>
        </nav>

        <div className="topbar-meta">
          <span className={`pill ${dash.backendReachable ? "ok" : "err"}`}>
            {dash.backendReachable ? "API Connected" : "API Offline"}
          </span>
          <button
            type="button"
            className="btn"
            disabled={dash.actionBusy}
            onClick={() => void dash.refreshAll(false)}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </header>

      {dash.error && (
        <div className="banner-error" role="alert">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <AlertTriangle size={16} />
            {dash.error}
          </span>
          <button
            type="button"
            className="btn"
            onClick={() => void dash.refreshAll(false)}
          >
            Retry
          </button>
        </div>
      )}

      {dash.loading && dash.bins.length === 0 ? (
        <div className="panel">Loading telemetry from backend...</div>
      ) : activeTab === "overview" ? (
        <>
          <section className="kpi-grid-3" aria-label="System summary">
            <div className="kpi-card">
              <div className="kpi-label">
                Total Bins
                <Trash2 size={15} color="#15803d" />
              </div>
              <div className="kpi-value">{dash.bins.length}</div>
              <div className="kpi-sub">
                {dash.bins.filter((b) => b.source === "PHYSICAL").length} physical ·{" "}
                {dash.bins.filter((b) => b.source === "SIMULATED").length} virtual
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                Bins Requiring Collection
                <Activity size={15} color="#ea580c" />
              </div>
              <div className="kpi-value">{eligibleCount}</div>
              <div className="kpi-sub">Fill &ge; 60% or elevated gas</div>
            </div>

            <div className="kpi-card">
              <div className="kpi-label">
                Critical Bins
                <AlertTriangle size={15} color="#dc2626" />
              </div>
              <div className="kpi-value">{criticalCount}</div>
              <div className="kpi-sub">Fill &ge; 80% threshold</div>
            </div>
          </section>

          <div className="main-grid">
            <CampusMap
              bins={dash.bins}
              currentRoute={dash.currentRoute}
              selectedBinId={dash.selectedBinId}
              onSelectBin={(id) => void dash.selectBin(id)}
            />
            <RoutePanel
              route={dash.currentRoute}
              comparison={dash.comparison}
              busy={dash.actionBusy}
              onRecalculate={() => void dash.optimizeRoute()}
            />
          </div>

          <BinCardsGrid
            bins={dash.bins}
            selectedBinId={dash.selectedBinId}
            selectedHistory={dash.selectedHistory}
            busy={dash.actionBusy}
            onSelectBin={(id) => void dash.selectBin(id)}
            onCollectBin={(id) => void dash.collectBin(id)}
            onSetNormalBaseline={(id) => void dash.setGasBaseline(id)}
          />
        </>
      ) : activeTab === "swarm" ? (
        <SwarmIntelligenceView
          bins={dash.bins}
          currentRoute={dash.currentRoute}
          comparison={dash.comparison}
          busy={dash.actionBusy}
          onOptimizeWithSeed={(seed) => void dash.optimizeRoute(seed)}
        />
      ) : (
        <div className="two-col">
          <SimulationPanel
            simulation={dash.simulation}
            busy={dash.actionBusy}
            onStart={() => void dash.startSimulation()}
            onStop={() => void dash.stopSimulation()}
            onReset={() => void dash.resetSimulation()}
            onApplyScenario={(s) => void dash.applyScenario(s)}
            onPatchBin={(id, patch) => void dash.patchSimulatedBin(id, patch)}
          />
          <HardwareStatusPanel
            health={dash.health}
            physicalBin={physicalBin}
            gasBaseline={dash.gasBaseline}
            busy={dash.actionBusy}
            onSetNormalBaseline={() => void dash.setGasBaseline("BIN_01")}
            onClearBaseline={() => void dash.clearGasBaseline("BIN_01")}
          />
        </div>
      )}
    </div>
  );
}

export default App;
