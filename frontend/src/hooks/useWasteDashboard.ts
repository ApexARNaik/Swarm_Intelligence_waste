import { useCallback, useEffect, useState } from "react";
import { apiClient, ApiError } from "../api/client";
import type {
  BinDetail,
  BinHistoryResponse,
  GasBaselineRequest,
  GasBaselineResponse,
  HealthResponse,
  RouteComparisonResponse,
  RouteCurrentResponse,
  SimulationBinPatch,
  SimulationStatusResponse,
} from "../types/api";

export interface DashboardState {
  health: HealthResponse | null;
  bins: BinDetail[];
  currentRoute: RouteCurrentResponse | null;
  comparison: RouteComparisonResponse | null;
  simulation: SimulationStatusResponse | null;
  gasBaseline: GasBaselineResponse | null;
  selectedBinId: string | null;
  selectedHistory: BinHistoryResponse | null;
  loading: boolean;
  actionBusy: boolean;
  error: string | null;
  backendReachable: boolean;
  lastRefreshedAt: string | null;
}

export function useWasteDashboard(pollIntervalMs = 4000) {
  const [state, setState] = useState<DashboardState>({
    health: null,
    bins: [],
    currentRoute: null,
    comparison: null,
    simulation: null,
    gasBaseline: null,
    selectedBinId: null,
    selectedHistory: null,
    loading: true,
    actionBusy: false,
    error: null,
    backendReachable: false,
    lastRefreshedAt: null,
  });

  const refreshAll = useCallback(async (silent = false) => {
    if (!silent) {
      setState((prev) => ({ ...prev, loading: prev.bins.length === 0 }));
    }
    try {
      const [health, binsRes, routeRes, compRes, simRes, baselineRes] =
        await Promise.all([
          apiClient.getHealth(),
          apiClient.getBins(),
          apiClient.getCurrentRoute(),
          apiClient.getRouteComparison(),
          apiClient.getSimulationStatus(),
          apiClient.getGasBaseline("BIN_01").catch(() => null),
        ]);

      setState((prev) => ({
        ...prev,
        health,
        bins: binsRes.bins,
        currentRoute: routeRes,
        comparison: compRes,
        simulation: simRes,
        gasBaseline: baselineRes,
        selectedBinId: prev.selectedBinId ?? binsRes.bins[0]?.bin_id ?? null,
        loading: false,
        backendReachable: true,
        error: null,
        lastRefreshedAt: new Date().toISOString(),
      }));
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.status === 0
            ? "Cannot reach FastAPI backend. Ensure uvicorn is running locally."
            : err.message
          : "Unexpected error refreshing dashboard";
      setState((prev) => ({
        ...prev,
        loading: false,
        backendReachable: false,
        error: msg,
      }));
    }
  }, []);

  const loadBinHistory = useCallback(async (binId: string) => {
    setState((prev) => ({ ...prev, selectedBinId: binId }));
    try {
      const history = await apiClient.getBinHistory(binId, 15);
      setState((prev) => ({ ...prev, selectedHistory: history }));
    } catch {
      setState((prev) => ({ ...prev, selectedHistory: null }));
    }
  }, []);

  useEffect(() => {
    void refreshAll(false);
    const id = window.setInterval(() => {
      void refreshAll(true);
    }, pollIntervalMs);
    return () => window.clearInterval(id);
  }, [pollIntervalMs, refreshAll]);

  useEffect(() => {
    if (state.selectedBinId && state.backendReachable) {
      void loadBinHistory(state.selectedBinId);
    }
  }, [
    state.selectedBinId,
    state.lastRefreshedAt,
    state.backendReachable,
    loadBinHistory,
  ]);

  const runAction = useCallback(
    async (fn: () => Promise<unknown>) => {
      setState((prev) => ({ ...prev, actionBusy: true, error: null }));
      try {
        await fn();
        await refreshAll(true);
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Operation failed";
        setState((prev) => ({ ...prev, error: msg }));
      } finally {
        setState((prev) => ({ ...prev, actionBusy: false }));
      }
    },
    [refreshAll]
  );

  return {
    ...state,
    refreshAll,
    selectBin: loadBinHistory,
    optimizeRoute: (seed?: number) =>
      runAction(() =>
        apiClient.optimizeRoute(seed !== undefined ? { seed } : undefined)
      ),
    startSimulation: () => runAction(() => apiClient.startSimulation()),
    stopSimulation: () => runAction(() => apiClient.stopSimulation()),
    resetSimulation: () => runAction(() => apiClient.resetSimulation()),
    applyScenario: (scenario: string) =>
      runAction(() => apiClient.applyScenario(scenario)),
    patchSimulatedBin: (binId: string, patch: SimulationBinPatch) =>
      runAction(() => apiClient.patchSimulatedBin(binId, patch)),
    collectBin: (binId: string) =>
      runAction(() =>
        apiClient.recordCollection(binId, "Operator dashboard collection")
      ),
    setGasBaseline: (binId = "BIN_01", req?: GasBaselineRequest) =>
      runAction(() => apiClient.setGasBaseline(binId, req)),
    clearGasBaseline: (binId = "BIN_01") =>
      runAction(() => apiClient.clearGasBaseline(binId)),
  };
}
