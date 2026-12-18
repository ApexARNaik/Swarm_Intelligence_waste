"""Database entity models and API response contracts (PRD Sections 14–15)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.models.telemetry import (
    BinSource,
    BinState,
    GasIndicator,
    RouteAlgorithm,
    SensorValidity,
)


class BinReadingRecord(BaseModel):
    """Persisted historical reading row from SQLite bin_readings."""

    model_config = ConfigDict(allow_inf_nan=False)

    reading_id: int
    bin_id: str
    source: BinSource
    received_at: datetime
    distance_cm: Optional[float] = None
    fill_percent: Optional[float] = None
    gas_sensor_type: str = "MQ135"
    gas_raw: Optional[int] = None
    mq2_raw: Optional[int] = None
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    gas_indicator: GasIndicator
    validity: SensorValidity
    gateway_id: Optional[str] = None
    boot_id: Optional[str] = None
    packet_id: Optional[int] = None
    rssi_dbm: Optional[float] = None
    snr_db: Optional[float] = None


class RouteSnapshotRecord(BaseModel):
    """Persisted snapshot row from SQLite route_snapshots."""

    snapshot_id: str
    created_at: datetime
    eligible_bins: list[str]
    state: dict[str, Any]
    distance_matrix_version: str


class RouteRecord(BaseModel):
    """Persisted route row from SQLite routes."""

    model_config = ConfigDict(allow_inf_nan=False)

    route_id: int
    snapshot_id: str
    created_at: datetime
    algorithm: RouteAlgorithm
    route: list[str]
    distance: float
    distance_basis: str
    estimated_time: float
    urgency_delay_score: float
    objective_cost: float
    computation_ms: float
    parameters: dict[str, Any] = Field(default_factory=dict)


class CollectionEventRecord(BaseModel):
    """Persisted collection event row from SQLite collection_events."""

    event_id: int
    bin_id: str
    source: BinSource
    route_id: Optional[int] = None
    collected_at: datetime
    notes: Optional[str] = None


class BinDetailResponse(BinState):
    """Detailed bin state and data-quality view returned by GET /api/bins/{bin_id}."""

    stale: bool = False
    age_seconds: Optional[float] = None


class BinsListResponse(BaseModel):
    """Response envelope for GET /api/bins."""

    count: int
    physical_count: int
    simulated_count: int
    bins: list[BinDetailResponse]


class BinHistoryResponse(BaseModel):
    """Response envelope for GET /api/bin-history/{bin_id}."""

    bin_id: str
    source: BinSource
    total: int
    limit: int
    offset: int
    readings: list[BinReadingRecord]


class DatabaseHealth(BaseModel):
    """Database diagnostic status included in /api/health."""

    connected: bool
    journal_mode: str
    tables: list[str]


class SerialGatewayHealth(BaseModel):
    """Serial gateway and ingestion worker diagnostic status."""

    enabled: bool
    port_configured: bool
    port: Optional[str] = None
    baud_rate: int = 115200
    connected: bool
    gateway_ready: bool = False
    gateway_id: str
    status: str
    packets_received: int = 0
    packets_accepted: int = 0
    packets_duplicate: int = 0
    packets_malformed: int = 0
    sequence_gaps: int = 0
    missed_packets: int = 0
    reconnect_attempts: int = 0
    last_packet_at: Optional[datetime] = None
    last_rssi_dbm: Optional[float] = None
    last_snr_db: Optional[float] = None
    last_error: Optional[str] = None


class SimulatorHealth(BaseModel):
    """Simulator readiness metadata included in /api/health."""

    enabled: bool
    status: str


class GasBaselineRequest(BaseModel):
    """Request payload for POST /api/bins/{bin_id}/gas-baseline."""

    model_config = ConfigDict(allow_inf_nan=False)

    sample_window: int = Field(default=10, ge=1, le=100)
    manual_baseline_raw: Optional[float] = Field(default=None, gt=0.0)
    elevated_relative_ratio: Optional[float] = Field(default=None, gt=1.0, le=10.0)
    notes: Optional[str] = Field(default=None, max_length=300)


class GasBaselineResponse(BaseModel):
    """Persisted gas baseline state returned by /api/bins/{bin_id}/gas-baseline."""

    model_config = ConfigDict(allow_inf_nan=False)

    bin_id: str
    sensor_type: str
    configured: bool
    baseline_raw: Optional[float] = None
    sample_count: int = 0
    elevated_relative_ratio: float = 1.5
    established_at: Optional[datetime] = None
    current_gas_raw: Optional[int] = None
    deviation_percent: Optional[float] = None
    gas_indicator: GasIndicator = GasIndicator.UNKNOWN
    gas_status_label: str = "Baseline not set"
    notes: Optional[str] = None


class HealthResponse(BaseModel):
    """Response envelope for GET /api/health."""

    status: str
    environment: str
    timestamp_utc: datetime
    registered_bins: int
    physical_stale_timeout_sec: int
    database: DatabaseHealth
    serial_gateway: SerialGatewayHealth
    simulator: SimulatorHealth
