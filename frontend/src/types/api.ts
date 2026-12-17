export type BinSource = "PHYSICAL" | "SIMULATED";
export type GasIndicator = "NORMAL" | "ELEVATED" | "UNKNOWN";
export type BinStatus =
  | "LOW"
  | "MEDIUM"
  | "HIGH"
  | "CRITICAL"
  | "OFFLINE"
  | "STALE"
  | "UNKNOWN";

export type RouteAlgorithm =
  | "FIXED_ORDER"
  | "NEAREST_NEIGHBOR"
  | "ACO"
  | "ALL_BIN_FIXED"
  | "EXACT_OPTIMAL";

export interface SensorValidity {
  distance: boolean;
  fill: boolean;
  mq2: boolean;
  temperature: boolean;
  humidity: boolean;
}

export interface BinDetail {
  bin_id: string;
  label: string;
  source: BinSource;
  location_x: number;
  location_y: number;
  current_distance_cm: number | null;
  current_fill_percent: number | null;
  current_temperature_c: number | null;
  current_humidity_percent: number | null;
  current_mq2_raw: number | null;
  gas_indicator: GasIndicator;
  status: BinStatus;
  priority: number;
  eligible: boolean;
  exclusion_reason: string | null;
  operator_review_required: boolean;
  last_seen: string | null;
  last_service_at: string | null;
  gateway_id: string | null;
  boot_id: string | null;
  packet_id: number | null;
  rssi_dbm: number | null;
  snr_db: number | null;
  validity: SensorValidity;
  stale: boolean;
  age_seconds: number | null;
}

export interface BinsListResponse {
  count: number;
  physical_count: number;
  simulated_count: number;
  bins: BinDetail[];
}

export interface BinReadingRecord {
  reading_id: number;
  bin_id: string;
  source: BinSource;
  received_at: string;
  distance_cm: number | null;
  fill_percent: number | null;
  mq2_raw: number | null;
  temperature_c: number | null;
  humidity_percent: number | null;
  gas_indicator: GasIndicator;
  validity: SensorValidity;
  gateway_id: string | null;
  boot_id: string | null;
  packet_id: number | null;
  rssi_dbm: number | null;
  snr_db: number | null;
}

export interface BinHistoryResponse {
  bin_id: string;
  source: BinSource;
  total: number;
  limit: number;
  offset: number;
  readings: BinReadingRecord[];
}

export interface DatabaseHealth {
  connected: boolean;
  journal_mode: string;
  tables: string[];
}

export interface SerialGatewayHealth {
  enabled: boolean;
  port_configured: boolean;
  port: string | null;
  baud_rate: number;
  connected: boolean;
  gateway_ready: boolean;
  gateway_id: string;
  status: string;
  packets_received: number;
  packets_accepted: number;
  packets_duplicate: number;
  packets_malformed: number;
  sequence_gaps: number;
  missed_packets: number;
  reconnect_attempts: number;
  last_packet_at: string | null;
  last_rssi_dbm: number | null;
  last_snr_db: number | null;
  last_error: string | null;
}

export interface SimulatorHealth {
  enabled: boolean;
  status: string;
}

export interface HealthResponse {
  status: string;
  environment: string;
  timestamp_utc: string;
  registered_bins: number;
  physical_stale_timeout_sec: number;
  database: DatabaseHealth;
  serial_gateway: SerialGatewayHealth;
  simulator: SimulatorHealth;
}

export interface ConvergencePoint {
  iteration: number;
  iteration_best_cost: number;
  best_cost: number;
  best_distance_km: number;
  best_urgency_delay: number;
}

export interface ExcludedBinInfo {
  bin_id: string;
  status: BinStatus;
  reason: string;
}

export interface RouteCurrentResponse {
  route_id: number | null;
  algorithm: RouteAlgorithm;
  snapshot_id: string;
  route: string[];
  eligible_bins: number;
  eligible_bin_ids: string[];
  visited_bins: number;
  distance_km: number;
  estimated_time_min: number;
  urgency_delay_score: number;
  objective_cost: number;
  computation_ms: number;
  distance_basis: string;
  created_at: string;
  trigger_reason: string;
  convergence_history: ConvergencePoint[];
  parameters: Record<string, unknown>;
  excluded_bins: ExcludedBinInfo[];
}

export interface RouteResult {
  algorithm: RouteAlgorithm;
  snapshot_id: string;
  route: string[];
  eligible_bins: number;
  visited_bins: number;
  distance_km: number;
  estimated_time_min: number;
  urgency_delay_score: number;
  objective_cost: number;
  computation_ms: number;
  distance_basis: string;
  created_at: string;
}

export interface RouteComparisonResponse {
  snapshot_id: string;
  created_at: string;
  distance_basis: string;
  eligible_bin_ids: string[];
  excluded_bins: ExcludedBinInfo[];
  algorithms: RouteResult[];
  exact_optimal: RouteResult | null;
  all_bin_reference: RouteResult | null;
  aco_convergence_history: ConvergencePoint[];
}

export interface SimulatedBinState {
  bin_id: string;
  label: string;
  location_x: number;
  location_y: number;
  fill_percent: number | null;
  fill_rate_per_min: number;
  mq2_raw: number | null;
  gas_indicator: GasIndicator;
  temperature_c: number | null;
  humidity_percent: number | null;
  online: boolean;
  last_updated: string | null;
  fill_valid: boolean;
  mq2_valid: boolean;
  temperature_valid: boolean;
  humidity_valid: boolean;
}

export interface SimulationStatusResponse {
  enabled: boolean;
  running: boolean;
  virtual_bin_count: number;
  update_interval_sec: number;
  seed: number;
  tick_count: number;
  active_scenario: string | null;
  available_scenarios: string[];
  bins: SimulatedBinState[];
}

export interface SimulationBinPatch {
  fill_percent?: number;
  fill_rate_per_min?: number;
  mq2_raw?: number;
  gas_indicator?: GasIndicator;
  temperature_c?: number;
  humidity_percent?: number;
  online?: boolean;
}

export interface RouteOptimizeRequest {
  seed?: number;
}
