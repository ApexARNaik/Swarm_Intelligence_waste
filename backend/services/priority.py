"""Collection status classification, eligibility, and priority scoring (PRD Section 9)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from backend.config import EligibilityPriorityConfig, StatusThresholdsConfig
from backend.models.telemetry import BinStatus, GasIndicator


@dataclass(frozen=True)
class PriorityEvaluation:
    """Computed status, priority, sensor attraction S_j, eligibility, and review flags."""

    status: BinStatus
    priority: float
    sensor_attraction: float
    eligible: bool
    exclusion_reason: Optional[str]
    operator_review_required: bool


def compute_sensor_attraction(priority: float, gamma: float = 1.0) -> float:
    """Compute sensor-driven pheromone attraction S_j = Priority_j ^ gamma."""
    clamped_p = max(0.0, min(float(priority), 1.0))
    if clamped_p <= 0.0:
        return 0.0
    return round(min(clamped_p ** max(0.0, float(gamma)), 1.0), 6)


def classify_fill_status(
    fill_percent: Optional[float],
    thresholds: StatusThresholdsConfig,
) -> BinStatus:
    """Map a valid fill percentage into LOW, MEDIUM, HIGH, CRITICAL, or UNKNOWN."""
    if fill_percent is None:
        return BinStatus.UNKNOWN
    if fill_percent < thresholds.medium_min:
        return BinStatus.LOW
    if fill_percent < thresholds.high_min:
        return BinStatus.MEDIUM
    if fill_percent < thresholds.critical_min:
        return BinStatus.HIGH
    return BinStatus.CRITICAL


def evaluate_bin_priority(
    *,
    fill_percent: Optional[float],
    fill_valid: bool,
    gas_indicator: GasIndicator,
    mq2_valid: bool,
    last_seen: Optional[datetime],
    last_service_at: Optional[datetime],
    now: datetime,
    is_stale: bool,
    is_online: bool = True,
    offline_reason: Optional[str] = None,
    thresholds: StatusThresholdsConfig,
    priority_config: EligibilityPriorityConfig,
    attraction_gamma: float = 1.0,
) -> PriorityEvaluation:
    """Evaluate bin operational status, priority score, attraction S_j, and eligibility."""
    if not is_online:
        return PriorityEvaluation(
            status=BinStatus.OFFLINE,
            priority=0.0,
            sensor_attraction=0.0,
            eligible=False,
            exclusion_reason=offline_reason or "Bin is offline",
            operator_review_required=True,
        )

    if last_seen is None:
        return PriorityEvaluation(
            status=BinStatus.OFFLINE,
            priority=0.0,
            sensor_attraction=0.0,
            eligible=False,
            exclusion_reason="No telemetry received (offline)",
            operator_review_required=True,
        )

    if is_stale:
        return PriorityEvaluation(
            status=BinStatus.STALE,
            priority=0.0,
            sensor_attraction=0.0,
            eligible=False,
            exclusion_reason="Telemetry stale; exceeded freshness timeout",
            operator_review_required=True,
        )

    if fill_percent is None or not fill_valid:
        return PriorityEvaluation(
            status=BinStatus.UNKNOWN,
            priority=0.0,
            sensor_attraction=0.0,
            eligible=False,
            exclusion_reason="Invalid or missing fill reading",
            operator_review_required=True,
        )

    status = classify_fill_status(fill_percent, thresholds)
    weights = priority_config.weights

    fill_factor = max(0.0, min(fill_percent / 100.0, 1.0))
    gas_factor = (
        1.0
        if (gas_indicator == GasIndicator.ELEVATED and mq2_valid)
        else 0.0
    )

    if last_service_at is not None and priority_config.age_reference_hours > 0:
        elapsed_hours = max(0.0, (now - last_service_at).total_seconds() / 3600.0)
        age_factor = min(elapsed_hours / priority_config.age_reference_hours, 1.0)
    else:
        age_factor = 0.0

    raw_priority = (
        weights.fill * fill_factor
        + weights.gas * gas_factor
        + weights.age * age_factor
    )
    priority = round(max(0.0, min(raw_priority, 1.0)), 6)
    sensor_attraction = compute_sensor_attraction(priority, attraction_gamma)

    fill_eligible = fill_percent >= priority_config.eligibility_fill_threshold_percent
    gas_eligible = (
        priority_config.include_on_elevated_gas_if_fill_valid
        and gas_indicator == GasIndicator.ELEVATED
        and mq2_valid
    )
    eligible = fill_eligible or gas_eligible

    exclusion_reason = (
        None
        if eligible
        else (
            f"Fill {fill_percent:.1f}% below threshold "
            f"({priority_config.eligibility_fill_threshold_percent:.0f}%)"
        )
    )
    operator_review_required = gas_indicator == GasIndicator.ELEVATED and mq2_valid

    return PriorityEvaluation(
        status=status,
        priority=priority,
        sensor_attraction=sensor_attraction,
        eligible=eligible,
        exclusion_reason=exclusion_reason,
        operator_review_required=operator_review_required,
    )
