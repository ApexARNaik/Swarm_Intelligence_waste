import type { BinStatus } from "../types/api";

export function formatUtcTime(iso: string | null): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatNumber(
  value: number | null | undefined,
  decimals = 1,
  unit = ""
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(decimals)}${unit}`;
}

export function statusColor(status: BinStatus): string {
  switch (status) {
    case "LOW":
      return "#16a34a";
    case "MEDIUM":
      return "#d97706";
    case "HIGH":
      return "#ea580c";
    case "CRITICAL":
      return "#dc2626";
    case "OFFLINE":
    case "STALE":
      return "#64748b";
    default:
      return "#94a3b8";
  }
}

export function gasToneFromLabel(
  label: string
): "normal" | "elevated" | "unconfigured" {
  if (label === "ELEVATED") return "elevated";
  if (label === "NORMAL") return "normal";
  return "unconfigured";
}

export function algorithmLabel(algorithm: string): string {
  switch (algorithm) {
    case "FIXED_ORDER":
      return "Eligible Fixed Order";
    case "NEAREST_NEIGHBOR":
      return "Nearest Neighbor";
    case "ACO":
      return "Original Priority-Aware ACO";
    case "SD_ACO":
      return "SD-ACO (Sensor-Driven)";
    case "EXACT_OPTIMAL":
      return "Exact Optimal (Ref)";
    case "ALL_BIN_FIXED":
      return "Conventional Fixed (All Bins)";
    default:
      return algorithm;
  }
}

export function percentImprovement(
  baselineVal: number,
  candidateVal: number
): number | null {
  if (baselineVal <= 0) return null;
  return ((baselineVal - candidateVal) / baselineVal) * 100.0;
}
