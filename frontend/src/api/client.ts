import type {
  BinHistoryResponse,
  BinsListResponse,
  GasBaselineRequest,
  GasBaselineResponse,
  HealthResponse,
  RouteComparisonResponse,
  RouteCurrentResponse,
  RouteOptimizeRequest,
  SimulatedBinState,
  SimulationBinPatch,
  SimulationStatusResponse,
} from "../types/api";

const RAW_BASE = import.meta.env.VITE_API_BASE_URL as string | undefined;
const API_BASE = (RAW_BASE ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    throw new ApiError(
      err instanceof Error ? err.message : "Backend unreachable",
      0,
      "network_error"
    );
  }

  if (!response.ok) {
    let detail = response.statusText || "Request failed";
    let code: string | undefined;
    try {
      const body = (await response.json()) as {
        detail?: unknown;
        error?: string;
      };
      if (typeof body.detail === "string") {
        detail = body.detail;
      }
      code = body.error;
    } catch {
      // Ignore JSON parse failures on non-JSON error responses
    }
    throw new ApiError(detail, response.status, code);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>("/api/health"),
  getBins: () => requestJson<BinsListResponse>("/api/bins"),
  getBinHistory: (binId: string, limit = 25) =>
    requestJson<BinHistoryResponse>(
      `/api/bin-history/${encodeURIComponent(binId)}?limit=${limit}&offset=0`
    ),
  getGasBaseline: (binId: string) =>
    requestJson<GasBaselineResponse>(
      `/api/bins/${encodeURIComponent(binId)}/gas-baseline`
    ),
  setGasBaseline: (binId: string, payload?: GasBaselineRequest) =>
    requestJson<GasBaselineResponse>(
      `/api/bins/${encodeURIComponent(binId)}/gas-baseline`,
      {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
      }
    ),
  clearGasBaseline: (binId: string) =>
    requestJson<GasBaselineResponse>(
      `/api/bins/${encodeURIComponent(binId)}/gas-baseline`,
      { method: "DELETE" }
    ),
  getCurrentRoute: async (): Promise<RouteCurrentResponse | null> => {
    try {
      return await requestJson<RouteCurrentResponse>("/api/route/current");
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        return null;
      }
      throw err;
    }
  },
  getRouteComparison: async (): Promise<RouteComparisonResponse | null> => {
    try {
      return await requestJson<RouteComparisonResponse>(
        "/api/route/comparison"
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        return null;
      }
      throw err;
    }
  },
  optimizeRoute: (payload?: RouteOptimizeRequest) =>
    requestJson<RouteCurrentResponse>("/api/route/optimize", {
      method: "POST",
      body: payload ? JSON.stringify(payload) : undefined,
    }),
  getSimulationStatus: () =>
    requestJson<SimulationStatusResponse>("/api/simulation/status"),
  startSimulation: () =>
    requestJson<SimulationStatusResponse>("/api/simulation/start", {
      method: "POST",
    }),
  stopSimulation: () =>
    requestJson<SimulationStatusResponse>("/api/simulation/stop", {
      method: "POST",
    }),
  resetSimulation: () =>
    requestJson<SimulationStatusResponse>("/api/simulation/reset", {
      method: "POST",
    }),
  applyScenario: (scenario: string) =>
    requestJson<SimulationStatusResponse>("/api/simulation/scenario", {
      method: "POST",
      body: JSON.stringify({ scenario }),
    }),
  patchSimulatedBin: (binId: string, patch: SimulationBinPatch) =>
    requestJson<SimulatedBinState>(
      `/api/simulation/bins/${encodeURIComponent(binId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(patch),
      }
    ),
  recordCollection: (binId: string, notes?: string) =>
    requestJson<{ event_id: number; bin_id: string }>("/api/collection/events", {
      method: "POST",
      body: JSON.stringify({ bin_id: binId, notes }),
    }),
};
