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
    tables: ["bins", "bin_readings", "gas_baselines", "route_snapshots", "routes", "collection_events"],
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
  count: 3,
  physical_count: 1,
  simulated_count: 2,
  bins: [
    {
      bin_id: "BIN_01",
      label: "Physical Smart Bin (Node 01)",
      source: "PHYSICAL",
      location_x: 1.2,
      location_y: 0.8,
      current_distance_cm: 25.0,
      current_fill_percent: 50.0,
      current_temperature_c: 27.0,
      current_humidity_percent: 62.0,
      gas_sensor_type: "MQ135",
      gas_raw: 510,
      current_mq2_raw: 510,
      gas_indicator: "UNKNOWN",
      gas_baseline_raw: null,
      gas_deviation_percent: null,
      gas_baseline_configured: false,
      gas_status_label: "Baseline not set",
      status: "MEDIUM",
      priority: 0.4,
      sensor_attraction: 0.4,
      eligible: false,
      exclusion_reason: "Fill 50.0% below threshold (60%)",
      operator_review_required: false,
      last_seen: "2026-12-18T09:00:00Z",
      last_service_at: null,
      gateway_id: "GW_01",
      boot_id: "A7F2",
      packet_id: 1,
      rssi_dbm: -72.0,
      snr_db: 8.5,
      validity: { distance: true, fill: true, mq2: true, temperature: true, humidity: true },
      stale: false,
      age_seconds: 2.0,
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
      gas_sensor_type: "SIMULATED_GAS",
      gas_raw: 710,
      current_mq2_raw: 710,
      gas_indicator: "NORMAL",
      gas_baseline_raw: null,
      gas_deviation_percent: null,
      gas_baseline_configured: false,
      gas_status_label: "NORMAL",
      status: "CRITICAL",
      priority: 0.688,
      sensor_attraction: 0.688,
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
      gas_sensor_type: "SIMULATED_GAS",
      gas_raw: 910,
      current_mq2_raw: 910,
      gas_indicator: "ELEVATED",
      gas_baseline_raw: null,
      gas_deviation_percent: null,
      gas_baseline_configured: false,
      gas_status_label: "ELEVATED",
      status: "HIGH",
      priority: 0.726,
      sensor_attraction: 0.726,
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

const mockBaseline = {
  bin_id: "BIN_01",
  sensor_type: "MQ135",
  configured: false,
  baseline_raw: null,
  sample_count: 0,
  elevated_relative_ratio: 1.5,
  established_at: null,
  current_gas_raw: 510,
  deviation_percent: null,
  gas_indicator: "UNKNOWN",
  gas_status_label: "Baseline not set",
  notes: null,
};

const mockTrace = {
  algorithm: "SD_ACO",
  node_ids: ["DEPOT", "BIN_02", "BIN_03"],
  sensor_attractions: { DEPOT: 0.0, BIN_02: 0.688, BIN_03: 0.726 },
  initial_pheromone_matrix: [
    [0, 0.788, 0.826],
    [0.1, 0, 0.826],
    [0.1, 0.788, 0],
  ],
  candidate_routes_evaluated: 1000,
  sampled_iterations: [
    {
      iteration: 1,
      iteration_best_route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
      iteration_best_cost: 0.88,
      global_best_route: ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
      global_best_cost: 0.88,
      global_best_distance_km: 8.6,
      global_best_urgency_delay: 0.5,
      sampled_ant_tours: [
        ["DEPOT", "BIN_02", "BIN_03", "DEPOT"],
        ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
      ],
      pheromone_matrix: [
        [0, 1.2, 0.9],
        [0.8, 0, 1.5],
        [1.1, 0.7, 0],
      ],
      min_pheromone: 0.7,
      max_pheromone: 1.5,
    },
    {
      iteration: 50,
      iteration_best_route: ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
      iteration_best_cost: 0.81,
      global_best_route: ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
      global_best_cost: 0.81,
      global_best_distance_km: 8.33,
      global_best_urgency_delay: 0.39,
      sampled_ant_tours: [["DEPOT", "BIN_03", "BIN_02", "DEPOT"]],
      pheromone_matrix: [
        [0, 0.5, 4.2],
        [3.9, 0, 0.4],
        [0.6, 4.1, 0],
      ],
      min_pheromone: 0.4,
      max_pheromone: 4.2,
    },
  ],
};

const mockRoute = {
  route_id: 1,
  algorithm: "SD_ACO",
  snapshot_id: "snapshot-abc123",
  route: ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
  eligible_bins: 2,
  eligible_bin_ids: ["BIN_02", "BIN_03"],
  visited_bins: 2,
  distance_km: 8.33,
  estimated_time_min: 27.8,
  urgency_delay_score: 0.39,
  objective_cost: 0.81,
  computation_ms: 14.2,
  distance_basis: "SIMULATED_GRAPH",
  created_at: "2026-12-18T09:00:01Z",
  trigger_reason: "operator_request",
  candidate_routes_evaluated: 1000,
  sensor_attractions: { BIN_01: 0.4, BIN_02: 0.688, BIN_03: 0.726 },
  convergence_history: [
    { iteration: 1, iteration_best_cost: 0.88, best_cost: 0.88, best_distance_km: 8.6, best_urgency_delay: 0.5 },
    { iteration: 50, iteration_best_cost: 0.81, best_cost: 0.81, best_distance_km: 8.33, best_urgency_delay: 0.39 },
  ],
  aco_trace: mockTrace,
  parameters: { ants: 20, iterations: 50, seed: 42, tau_base: 0.1, lambda_sensor: 1.0, gamma: 1.0 },
  excluded_bins: [
    { bin_id: "BIN_01", status: "MEDIUM", reason: "Fill 50.0% below threshold (60%)" },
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
      distance_km: 8.5,
      estimated_time_min: 28.3,
      urgency_delay_score: 0.45,
      objective_cost: 0.84,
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
      route: ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
      eligible_bins: 2,
      visited_bins: 2,
      distance_km: 8.33,
      estimated_time_min: 27.8,
      urgency_delay_score: 0.41,
      objective_cost: 0.816,
      computation_ms: 13.8,
      distance_basis: "SIMULATED_GRAPH",
      created_at: "2026-12-18T09:00:01Z",
    },
    {
      algorithm: "SD_ACO",
      snapshot_id: "snapshot-abc123",
      route: ["DEPOT", "BIN_03", "BIN_02", "DEPOT"],
      eligible_bins: 2,
      visited_bins: 2,
      distance_km: 8.33,
      estimated_time_min: 27.8,
      urgency_delay_score: 0.39,
      objective_cost: 0.81,
      computation_ms: 14.2,
      distance_basis: "SIMULATED_GRAPH",
      created_at: "2026-12-18T09:00:01Z",
    },
  ],
  exact_optimal: null,
  all_bin_reference: {
    algorithm: "ALL_BIN_FIXED",
    snapshot_id: "snapshot-abc123",
    route: ["DEPOT", "BIN_01", "BIN_02", "BIN_03", "DEPOT"],
    eligible_bins: 3,
    visited_bins: 3,
    distance_km: 10.5,
    estimated_time_min: 35.0,
    urgency_delay_score: 0.48,
    objective_cost: 0.92,
    computation_ms: 0.05,
    distance_basis: "SIMULATED_GRAPH",
    created_at: "2026-12-18T09:00:01Z",
  },
  candidate_routes_evaluated: 1000,
  sensor_attractions: { BIN_01: 0.4, BIN_02: 0.688, BIN_03: 0.726 },
  aco_convergence_history: mockRoute.convergence_history,
  sd_aco_convergence_history: mockRoute.convergence_history,
  aco_trace: mockTrace,
  aco_parameters: { ants: 20, iterations: 50, seed: 42 },
  sd_aco_parameters: { ants: 20, iterations: 50, seed: 42, tau_base: 0.1, lambda_sensor: 1.0, gamma: 1.0 },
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
    if (url.includes("/gas-baseline")) return jsonResp(mockBaseline);
    if (url.includes("/api/bins")) return jsonResp(mockBins);
    if (url.includes("/api/bin-history/")) {
      return jsonResp({
        bin_id: "BIN_01",
        source: "PHYSICAL",
        total: 0,
        limit: 15,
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

describe("Swarm Smart Waste Redesigned Dashboard", () => {
  it("renders simplified Overview with campus map, compact bin cards, and MQ135 Baseline not set status", async () => {
    setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    expect(screen.getByText("Total Bins")).toBeInTheDocument();
    expect(screen.getByText("Bins Requiring Collection")).toBeInTheDocument();
    expect(screen.getByText("Critical Bins")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Campus waste collection map" })
    ).toBeInTheDocument();
    expect(screen.getByText("8.33 km")).toBeInTheDocument();
    expect(screen.getByText(/Conventional All-Bin Route/i)).toBeInTheDocument();
    expect(screen.getByText("MQ135: Baseline not set")).toBeInTheDocument();

    // Switch map visualization modes (Mode A -> Mode B -> Mode C)
    fireEvent.click(screen.getByRole("button", { name: /^Sensor Pheromone$/i }));
    expect(screen.getByText("S=0.73")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Swarm Optimization$/i }));
    expect(screen.getByRole("button", { name: /^Replay$/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Final Route$/i }));

    // Expanding BIN_01 card reveals MQ135 RAW & Set Normal Baseline button
    const detailButtons = screen.getAllByRole("button", { name: /Details/i });
    fireEvent.click(detailButtons[0]);
    expect(screen.getByText(/MQ135 RAW/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Set Normal Baseline/i })
    ).toBeInTheDocument();
  });

  it("renders Swarm Intelligence trace visualization, ant controls, comparison bars, and convergence chart", async () => {
    setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Swarm Intelligence/i }));
    expect(screen.getByText("1,000")).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: "SD-ACO pheromone and ant exploration visualization",
      })
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Play$/i })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Replay Optimization/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/SD-ACO vs Eligible Fixed/i)).toBeInTheDocument();
    expect(screen.getByText(/SD-ACO vs Original ACO Convergence/i)).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "SD-ACO vs Original ACO convergence chart" })
    ).toBeInTheDocument();
  });

  it("renders Controls & Diagnostics with MQ135 baseline trigger and isolated simulation controls", async () => {
    const fetchSpy = setupFetchMock();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Controls & Diagnostics/i })
    );
    const simBinSelect = screen.getByLabelText(
      "Select Virtual Bin"
    ) as HTMLSelectElement;
    const optionValues = Array.from(simBinSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(["BIN_02", "BIN_03"]);
    expect(optionValues).not.toContain("BIN_01");

    expect(screen.getByText("Gateway Disconnected")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /Set Normal Baseline/i })
    );

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/api/bins/BIN_01/gas-baseline"),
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
