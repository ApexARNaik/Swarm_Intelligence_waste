import type { BinStatus, GasIndicator } from "../types/api";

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

export function gasTone(indicator: GasIndicator): "normal" | "elevated" | "unknown" {
  if (indicator === "ELEVATED") return "elevated";
  if (indicator === "NORMAL") return "normal";
  return "unknown";
}

export function algorithmLabel(algorithm: string): string {
  switch (algorithm) {
    case "FIXED_ORDER":
      return "Fixed Order";
    case "NEAREST_NEIGHBOR":
      return "Nearest Neighbor";
    case "ACO":
      return "Ant Colony Optimization";
    case "EXACT_OPTIMAL":
      return "Exact Optimal (Ref)";
    case "ALL_BIN_FIXED":
      return "All-Bin Fixed (Ref)";
    default:
      return algorithm;
  }
}
