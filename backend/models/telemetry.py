"""Shared telemetry, bin state, and routing schemas (PRD Sections 7, 9, 14).

Defines the single source of truth for Python contracts shared across serial
ingestion, virtual-bin simulation, priority scoring, persistence, and APIs.
Missing sensor readings are always represented as None (JSON null), never 0.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def ensure_utc(dt: datetime) -> datetime:
    """Normalize any datetime to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class BinSource(str, Enum):
    """Origin of bin telemetry; assigned strictly by the ingestion path."""

    PHYSICAL = "PHYSICAL"
    SIMULATED = "SIMULATED"


class GasIndicator(str, Enum):
    """Relative MQ2 gas indicator (never a calibrated ppm or hazard alarm)."""

    NORMAL = "NORMAL"
    ELEVATED = "ELEVATED"
    UNKNOWN = "UNKNOWN"


class BinStatus(str, Enum):
    """Operational status classification derived from fill level and freshness."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    OFFLINE = "OFFLINE"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


class RouteAlgorithm(str, Enum):
    """Supported routing strategies compared on identical snapshots."""

    FIXED_ORDER = "FIXED_ORDER"
    NEAREST_NEIGHBOR = "NEAREST_NEIGHBOR"
    ACO = "ACO"
    SD_ACO = "SD_ACO"
    ALL_BIN_FIXED = "ALL_BIN_FIXED"
    EXACT_OPTIMAL = "EXACT_OPTIMAL"


class SensorValidity(BaseModel):
    """Per-field validity flags so missing readings remain distinct from zero."""

    model_config = ConfigDict(allow_inf_nan=False)

    distance: bool = False
    fill: bool = False
    mq2: bool = False
    temperature: bool = False
    humidity: bool = False


class LoRaPacketV1(BaseModel):
    """Compact over-the-air LoRa JSON payload emitted by ESP32 (PRD Section 7.1)."""

    model_config = ConfigDict(allow_inf_nan=False)

    v: int = Field(..., ge=1, le=1)
    id: str = Field(..., min_length=1, max_length=32)
    boot: str = Field(..., min_length=1, max_length=16)
    seq: int = Field(..., ge=0)
    d_cm: Optional[float] = Field(default=None, ge=0.0)
    mq2: Optional[int] = Field(default=None, ge=0)
    gas: Optional[int] = Field(default=None, ge=0)
    temp_c: Optional[float] = None
    rh: Optional[float] = Field(default=None, ge=0.0, le=100.0)

    @property
    def raw_gas_adc(self) -> Optional[int]:
        """Return generic gas ADC value from either `gas` or legacy `mq2` key."""
        return self.gas if self.gas is not None else self.mq2


class GatewaySerialFrame(BaseModel):
    """USB serial JSON envelope emitted by the ESP8266 gateway (GW_01)."""

    model_config = ConfigDict(allow_inf_nan=False)

    gateway_id: str = Field(..., min_length=1, max_length=32)
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None
    payload: LoRaPacketV1


class TelemetryIngest(BaseModel):
    """Input payload accepted by TelemetryService from serial or simulation."""

    model_config = ConfigDict(allow_inf_nan=False)

    bin_id: str = Field(..., min_length=1, max_length=32)
    source: BinSource
    gateway_id: Optional[str] = None
    boot_id: Optional[str] = None
    packet_id: Optional[int] = Field(default=None, ge=0)
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    distance_cm: Optional[float] = Field(default=None, ge=0.0)
    fill_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    gas_sensor_type: Optional[str] = None
    gas_raw: Optional[int] = Field(default=None, ge=0)
    mq2_raw: Optional[int] = Field(default=None, ge=0)
    gas_indicator: Optional[GasIndicator] = None
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None
    validity: Optional[SensorValidity] = None

    @field_validator("received_at")
    @classmethod
    def normalize_received_at(cls, value: datetime) -> datetime:
        """Ensure received_at is always timezone-aware UTC."""
        return ensure_utc(value)

    @model_validator(mode="after")
    def validate_source_constraints(self) -> "TelemetryIngest":
        """Sync gas_raw/mq2_raw aliases and enforce physical/simulated isolation."""
        resolved_gas = self.gas_raw if self.gas_raw is not None else self.mq2_raw
        self.gas_raw = resolved_gas
        self.mq2_raw = resolved_gas
        if self.source == BinSource.SIMULATED:
            if self.bin_id == "BIN_01":
                raise ValueError("Simulated telemetry must never target BIN_01.")
            if any(
                field is not None
                for field in (
                    self.gateway_id,
                    self.boot_id,
                    self.packet_id,
                    self.rssi_dbm,
                    self.snr_db,
                )
            ):
                raise ValueError(
                    "Simulated telemetry must not carry physical radio metadata."
                )
        return self


class NormalizedObservation(BaseModel):
    """Canonical backend observation produced by both physical and simulated paths."""

    model_config = ConfigDict(allow_inf_nan=False)

    bin_id: str = Field(..., min_length=1, max_length=32)
    source: BinSource
    gateway_id: Optional[str] = None
    boot_id: Optional[str] = None
    packet_id: Optional[int] = Field(default=None, ge=0)
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    distance_cm: Optional[float] = Field(default=None, ge=0.0)
    fill_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    gas_sensor_type: str = "MQ135"
    gas_raw: Optional[int] = Field(default=None, ge=0)
    mq2_raw: Optional[int] = Field(default=None, ge=0)
    gas_indicator: GasIndicator = GasIndicator.UNKNOWN
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None
    validity: SensorValidity = Field(default_factory=SensorValidity)

    @field_validator("received_at")
    @classmethod
    def normalize_received_at(cls, value: datetime) -> datetime:
        """Ensure received_at is always timezone-aware UTC."""
        return ensure_utc(value)

    @model_validator(mode="after")
    def validate_source_constraints(self) -> "NormalizedObservation":
        """Sync gas aliases and enforce physical/simulated isolation."""
        resolved_gas = self.gas_raw if self.gas_raw is not None else self.mq2_raw
        self.gas_raw = resolved_gas
        self.mq2_raw = resolved_gas
        if self.source == BinSource.SIMULATED:
            if self.bin_id == "BIN_01":
                raise ValueError("Simulated observations must never target BIN_01.")
            if any(
                field is not None
                for field in (
                    self.gateway_id,
                    self.boot_id,
                    self.packet_id,
                    self.rssi_dbm,
                    self.snr_db,
                )
            ):
                raise ValueError(
                    "Simulated observations must not carry physical radio metadata."
                )
        return self


class BinState(BaseModel):
    """Current evaluated state of a bin used by priority, routing, and API."""

    model_config = ConfigDict(allow_inf_nan=False)

    bin_id: str
    label: str
    source: BinSource
    location_x: float
    location_y: float
    current_distance_cm: Optional[float] = Field(default=None, ge=0.0)
    current_fill_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    current_temperature_c: Optional[float] = None
    current_humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    gas_sensor_type: str = "MQ135"
    gas_raw: Optional[int] = Field(default=None, ge=0)
    current_mq2_raw: Optional[int] = Field(default=None, ge=0)
    gas_indicator: GasIndicator = GasIndicator.UNKNOWN
    gas_baseline_raw: Optional[float] = Field(default=None, gt=0.0)
    gas_deviation_percent: Optional[float] = None
    gas_baseline_configured: bool = False
    gas_status_label: str = "Baseline not set"
    status: BinStatus = BinStatus.OFFLINE
    priority: float = Field(default=0.0, ge=0.0, le=1.0)
    sensor_attraction: float = Field(default=0.0, ge=0.0, le=1.0)
    eligible: bool = False
    exclusion_reason: Optional[str] = None
    operator_review_required: bool = True
    last_seen: Optional[datetime] = None
    last_service_at: Optional[datetime] = None
    gateway_id: Optional[str] = None
    boot_id: Optional[str] = None
    packet_id: Optional[int] = None
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None
    validity: SensorValidity = Field(default_factory=SensorValidity)


class RouteResult(BaseModel):
    """Standardized output contract for ACO and baseline route algorithms."""

    model_config = ConfigDict(allow_inf_nan=False)

    algorithm: RouteAlgorithm
    snapshot_id: str
    route: list[str]
    eligible_bins: int = Field(..., ge=0)
    visited_bins: int = Field(..., ge=0)
    distance_km: float = Field(..., ge=0.0)
    estimated_time_min: float = Field(..., ge=0.0)
    urgency_delay_score: float = Field(..., ge=0.0)
    objective_cost: float = Field(..., ge=0.0)
    computation_ms: float = Field(..., ge=0.0)
    distance_basis: str = "SIMULATED_GRAPH"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
