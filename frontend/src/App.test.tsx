import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const mockHealth = {
  status: "ok",
  environment: "development",
  timestamp_utc: "2026-12-18T09:00:00Z",
  registered_bins: 5,
  physical_stale_timeout_sec: 30,
  database: {
    connected: true,
    journal_mode: "wal",
    tables: ["bins", "bin_readings", "route_snapshots", "routes", "collection_events"],
  },
  serial_gateway: {
    enabled: true,
    port_configured: false,
    port: null,
    baud_rate: 115200,
    connected: false,
    gateway_ready: false,
    gateway_id: "GW_01",
    status: "unconfigured_no_hardware",
    packets_received: 0,
    packets_accepted: 0,
    packets_duplicate: 0,
    packets_malformed: 0,
    sequence_gaps: 0,
    missed_packets: 0,
    reconnect_attempts: 0,
    last_packet_at: null,
    last_rssi_dbm: null,
    last_snr_db: null,
    last_error: null,
  },
  simulator: { enabled: true, status: "ready_not_started" },
};

const mockBins = {
  count: 5,
  physical_count: 1,
  simulated_count: 4,
  bins: [
    {
      bin_id: "BIN_01",
      label: "Physical Smart Bin (Node 01)",
      source: "PHYSICAL",
      location_x: 1.2,
      location_y: 0.8,
      current_distance_cm: null,
      current_fill_percent: null,
      current_temperature_c: null,
      current_humidity_percent: null,
      current_mq2_raw: null,
      gas_indicator: "UNKNOWN",
      status: "OFFLINE",
      priority: 0,
      eligible: false,
      exclusion_reason: "No telemetry received (offline)",
      operator_review_required: true,
      last_seen: null,
      last_service_at: null,
      gateway_id: null,
      boot_id: null,
      packet_id: null,
      rssi_dbm: null,
      snr_db: null,
      validity: { distance: false, fill: false, mq2: false, temperature: false, humidity: false },
      stale: false,
      age_seconds: null,
    },
    {
      bin_id: "BIN_02",
      label: "Virtual Bin 02 (North Quad)",
      source: "SIMULATED",
      location_x: 2.4,
      location_y: 2.1,
      current_distance_cm: null,
      current_fill_percent: 86.0,
      current_temperature_c: 27.0,
      current_humidity_percent: 63.0,
      current_mq2_raw: 710,
      gas_indicator: "NORMAL",
      status: "CRITICAL",
      priority: 0.688,
      eligible: true,
      exclusion_reason: null,
      operator_review_required: false,
      last_seen: "2026-12-18T09:00:00Z",
      last_service_at: null,
      gateway_id: null,
      boot_id: null,
      packet_id: null,
      rssi_dbm: null,
      snr_db: null,
      validity: { distance: false, fill: true, mq2: true, temperature: true, humidity: true },
      stale: false,
      age_seconds: 1.0,
    },
    {
      bin_id: "BIN_03",
      label: "Virtual Bin 03 (Library Plaza)",
      source: "SIMULATED",
      location_x: 3.5,
      location_y: 1.1,
      current_distance_cm: null,
      current_fill_percent: 72.0,
      current_temperature_c: 27.2,
      current_humidity_percent: 60.0,
      current_mq2_raw: 910,
      gas_indicator: "ELEVATED",
      status: "HIGH",
      priority: 0.726,
      eligible: true,
      exclusion_reason: null,
      operator_review_required: true,
      last_seen: "2026-12-18T09:00:00Z",
      last_service_at: null,
      gateway_id: null,
      boot_id: null,
      packet_id: null,
      rssi_dbm: null,
      snr_db: null,
      validity: { distance: false, fill: true, mq2: true, temperature: true, humidity: true },
      stale: false,
      age_seconds: 1.0,
    },
  ],
};

const mockRoute = {
  route_id: 1,
  algorithm: "ACO",
  snapshot_id: "snapshot-abc123",
  route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
  eligible_bins: 2,
  eligible_bin_ids: ["BIN_02", "BIN_03"],
  visited_bins: 2,
  distance_km: 8.33,
  estimated_time_min: 27.8,
  urgency_delay_score: 0.45,
  objective_cost: 0.835,
  computation_ms: 14.2,
  distance_basis: "SIMULATED_GRAPH",
  created_at: "2026-12-18T09:00:01Z",
  trigger_reason: "operator_request",
  convergence_history: [
    { iteration: 1, iteration_best_cost: 0.88, best_cost: 0.88, best_distance_km: 8.6, best_urgency_delay: 0.5 },
    { iteration: 2, iteration_best_cost: 0.835, best_cost: 0.835, best_distance_km: 8.33, best_urgency_delay: 0.45 },
  ],
  parameters: { ants: 20, iterations: 50, seed: 42 },
  excluded_bins: [
    { bin_id: "BIN_01", status: "OFFLINE", reason: "No telemetry received (offline)" },
  ],
};

const mockComparison = {
  snapshot_id: "snapshot-abc123",
  created_at: "2026-12-18T09:00:01Z",
  distance_basis: "SIMULATED_GRAPH",
  eligible_bin_ids: ["BIN_02", "BIN_03"],
  excluded_bins: mockRoute.excluded_bins,
  algorithms: [
    {
      algorithm: "FIXED_ORDER",
      snapshot_id: "snapshot-abc123",
      route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
      eligible_bins: 2,
      visited_bins: 2,
      distance_km: 8.33,
      estimated_time_min: 27.8,
      urgency_delay_score: 0.45,
      objective_cost: 0.835,
      computation_ms: 0.1,
      distance_basis: "SIMULATED_GRAPH",
      created_at: "2026-12-18T09:00:01Z",
    },
    {
      algorithm: "NEAREST_NEIGHBOR",
      snapshot_id: "snapshot-abc123",
      route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
      eligible_bins: 2,
      visited_bins: 2,
      distance_km: 8.33,
      estimated_time_min: 27.8,
      urgency_delay_score: 0.45,
      objective_cost: 0.835,
      computation_ms: 0.15,
      distance_basis: "SIMULATED_GRAPH",
      created_at: "2026-12-18T09:00:01Z",
    },
    {
      algorithm: "ACO",
      snapshot_id: "snapshot-abc123",
      route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
      eligible_bins: 2,
      visited_bins: 2,
      distance_km: 8.33,
      estimated_time_min: 27.8,
      urgency_delay_score: 0.45,
      objective_cost: 0.835,
      computation_ms: 14.2,
      distance_basis: "SIMULATED_GRAPH",
      created_at: "2026-12-18T09:00:01Z",
    },
  ],
  exact_optimal: null,
  all_bin_reference: null,
  aco_convergence_history: mockRoute.convergence_history,
};

const mockSimulation = {
  enabled: true,
  running: false,
  virtual_bin_count: 2,
  update_interval_sec: 5.0,
  seed: 42,
  tick_count: 0,
  active_scenario: null,
  available_scenarios: ["normal_operation", "multiple_critical", "offline_bin"],
  bins: [
    {
      bin_id: "BIN_02",
      label: "Virtual Bin 02",
      location_x: 2.4,
      location_y: 2.1,
      fill_percent: 86.0,
      fill_rate_per_min: 1.5,
      mq2_raw: 710,
      gas_indicator: "NORMAL",
      temperature_c: 27.0,
      humidity_percent: 63.0,
      online: true,
      last_updated: "2026-12-18T09:00:00Z",
      fill_valid: true,
      mq2_valid: true,
      temperature_valid: true,
      humidity_valid: true,
    },
    {
      bin_id: "BIN_03",
      label: "Virtual Bin 03",
      location_x: 3.5,
      location_y: 1.1,
      fill_percent: 72.0,
      fill_rate_per_min: 1.5,
      mq2_raw: 910,
      gas_indicator: "ELEVATED",
      temperature_c: 27.2,
      humidity_percent: 60.0,
      online: true,
      last_updated: "2026-12-18T09:00:00Z",
      fill_valid: true,
      mq2_valid: true,
      temperature_valid: true,
      humidity_valid: true,
    },
  ],
};

function setupFetchMock() {
  const fetchSpy = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const jsonResp = (data: unknown) =>
      new Response(JSON.stringify(data), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });

    if (url.includes("/api/health")) return jsonResp(mockHealth);
    if (url.includes("/api/bins")) return jsonResp(mockBins);
    if (url.includes("/api/bin-history/")) {
      return jsonResp({
        bin_id: "BIN_01",
        source: "PHYSICAL",
        total: 0,
        limit: 20,
        offset: 0,
        readings: [],
      });
    }
    if (url.includes("/api/route/current") || url.includes("/api/route/optimize")) {
      return jsonResp(mockRoute);
    }
    if (url.includes("/api/route/comparison")) return jsonResp(mockComparison);
    if (url.includes("/api/simulation/")) return jsonResp(mockSimulation);
    return new Response("Not found", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchSpy);
  return fetchSpy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Swarm Smart Waste Dashboard", () => {
  it("renders summary KPIs, collection map, route panel, and physical/simulated table", async () => {
    setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    expect(screen.getByText("Total Bins")).toBeInTheDocument();
    expect(screen.getByText("8.33 km")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Collection route map" })).toBeInTheDocument();
    expect(screen.getByText("PHYSICAL")).toBeInTheDocument();
    expect(screen.getAllByText("SIMULATED").length).toBeGreaterThanOrEqual(2);
    // Physical node is honestly reported OFFLINE when no hardware telemetry arrived
    expect(screen.getAllByText("OFFLINE").length).toBeGreaterThanOrEqual(1);
  });

  it("navigates to Algorithm Analytics and displays comparison & convergence chart", async () => {
    setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Algorithm Analytics/i }));
    expect(screen.getByText("Identical-Snapshot Routing Comparison")).toBeInTheDocument();
    expect(screen.getAllByText("Fixed Order").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Nearest Neighbor").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Ant Colony Optimization").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("img", { name: "ACO convergence chart" })).toBeInTheDocument();
  });

  it("navigates to Simulation & Hardware, excludes BIN_01 from simulation selector, and triggers scenario API", async () => {
    const fetchSpy = setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Simulation & Hardware/i }));
    const simBinSelect = screen.getByLabelText("Select Virtual Bin") as HTMLSelectElement;
    const optionValues = Array.from(simBinSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(["BIN_02", "BIN_03"]);
    expect(optionValues).not.toContain("BIN_01");

    expect(screen.getByText("Gateway Disconnected")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Load Scenario/i }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/simulation/scenario"),
        expect.objectContaining({ method: "POST" })
      );
    });
  });

  it("shows clear disconnected banner when backend is unreachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      })
    );
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getByText("API Offline")).toBeInTheDocument();
  });
});
