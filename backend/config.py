"""Application settings and YAML configuration loader (no hardcoded paths or ports)."""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class BinConfigEntry(BaseModel):
    """Static configuration for a depot or bin loaded from configs/bins.yaml."""

    bin_id: str
    label: str
    source: str
    location_x: float
    location_y: float
    d_empty_cm: Optional[float] = None
    d_full_cm: Optional[float] = None
    initial_fill_percent: Optional[float] = None
    fill_rate_per_min: Optional[float] = None
    initial_mq2_raw: Optional[int] = None
    initial_temperature_c: Optional[float] = None
    initial_humidity_percent: Optional[float] = None


class StatusThresholdsConfig(BaseModel):
    """Continuous fill-level status boundaries (PRD Section 9.1)."""

    medium_min: float = 40.0
    high_min: float = 60.0
    critical_min: float = 80.0


class PriorityWeightsConfig(BaseModel):
    """Fill-dominant priority weights (PRD Section 9.2)."""

    fill: float = 0.80
    gas: float = 0.15
    age: float = 0.05


class EligibilityPriorityConfig(BaseModel):
    """Collection eligibility and priority parameters."""

    eligibility_fill_threshold_percent: float = 60.0
    include_on_elevated_gas_if_fill_valid: bool = True
    weights: PriorityWeightsConfig = Field(default_factory=PriorityWeightsConfig)
    age_reference_hours: float = 24.0


class SimulatorParametersConfig(BaseModel):
    """Simulator engine defaults loaded from configs/scenarios.yaml."""

    enabled_by_default: bool = True
    virtual_bin_count: int = Field(default=4, ge=0, le=50)
    update_interval_sec: float = Field(default=5.0, gt=0.0)
    random_seed: int = 42
    fill_jitter_percent: float = Field(default=0.5, ge=0.0)
    temp_jitter_c: float = Field(default=0.2, ge=0.0)
    humidity_jitter_percent: float = Field(default=1.0, ge=0.0)
    mq2_jitter_raw: int = Field(default=8, ge=0)
    post_collection_fill_percent: float = Field(default=0.0, ge=0.0, le=100.0)


class ScenarioBinOverride(BaseModel):
    """Per-bin override fields inside a scenario definition."""

    fill_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    fill_rate_per_min: Optional[float] = Field(default=None, ge=0.0)
    mq2_raw: Optional[int] = Field(default=None, ge=0)
    gas_indicator: Optional[str] = None
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    online: Optional[bool] = None


class ScenarioDefinition(BaseModel):
    """Named simulation demonstration scenario."""

    description: str = ""
    bins: dict[str, ScenarioBinOverride] = Field(default_factory=dict)


class RoutingGraphConfig(BaseModel):
    """Synthetic routing graph parameters loaded from configs/routing.yaml."""

    distance_basis: str = "SIMULATED_GRAPH"
    distance_unit: str = "km"
    coordinate_scale_to_km: float = Field(default=1.0, gt=0.0)
    demo_vehicle_speed_kmh: float = Field(default=18.0, gt=0.0)
    explicit_distance_matrix_km: Optional[dict[str, dict[str, float]]] = None


class ObjectiveWeightsConfig(BaseModel):
    """Shared distance/urgency objective weights (PRD Section 12.4)."""

    w_distance: float = Field(default=0.70, ge=0.0)
    w_urgency: float = Field(default=0.30, ge=0.0)
    epsilon: float = Field(default=1.0e-6, gt=0.0)


class ACOParametersConfig(BaseModel):
    """Ant Colony Optimization hyperparameters (PRD Section 12.6)."""

    ants: int = Field(default=20, ge=1, le=500)
    iterations: int = Field(default=50, ge=1, le=2000)
    alpha: float = Field(default=1.0, ge=0.0)
    beta: float = Field(default=2.0, ge=0.0)
    evaporation_rho: float = Field(default=0.3, gt=0.0, lt=1.0)
    q: float = Field(default=1.0, gt=0.0)
    initial_pheromone: float = Field(default=1.0, gt=0.0)
    min_pheromone: float = Field(default=0.01, gt=0.0)
    max_pheromone: float = Field(default=10.0, gt=0.0)
    default_seed: int = 42


class SDACOParametersConfig(BaseModel):
    """Sensor-Driven Pheromone ACO (SD-ACO) hyperparameters."""

    tau_base: float = Field(default=0.1, gt=0.0)
    lambda_sensor: float = Field(default=1.0, ge=0.0)
    gamma: float = Field(default=1.0, ge=0.0, le=5.0)


class DynamicUpdatesConfig(BaseModel):
    """Debouncing and trigger thresholds for dynamic route updates."""

    debounce_sec: float = Field(default=1.0, ge=0.0)
    material_priority_delta: float = Field(default=0.05, gt=0.0)
    target_max_compute_ms: float = Field(default=2000.0, gt=0.0)


class RoutingConfig(BaseModel):
    """Parsed structure of configs/routing.yaml."""

    graph: RoutingGraphConfig = Field(default_factory=RoutingGraphConfig)
    objective: ObjectiveWeightsConfig = Field(default_factory=ObjectiveWeightsConfig)
    aco: ACOParametersConfig = Field(default_factory=ACOParametersConfig)
    sd_aco: SDACOParametersConfig = Field(default_factory=SDACOParametersConfig)
    dynamic_updates: DynamicUpdatesConfig = Field(
        default_factory=DynamicUpdatesConfig
    )


class ScenariosConfig(BaseModel):
    """Parsed structure of configs/scenarios.yaml."""

    simulator: SimulatorParametersConfig = Field(
        default_factory=SimulatorParametersConfig
    )
    scenarios: dict[str, ScenarioDefinition] = Field(default_factory=dict)


class BinsConfig(BaseModel):
    """Parsed structure of configs/bins.yaml."""

    depot: dict[str, Any]
    bins: list[BinConfigEntry]
    status_thresholds: StatusThresholdsConfig = Field(
        default_factory=StatusThresholdsConfig
    )
    eligibility_and_priority: EligibilityPriorityConfig = Field(
        default_factory=EligibilityPriorityConfig
    )


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"

    database_path: str = "./data/smart_waste.db"
    hardware_config_path: str = "./configs/hardware.yaml"
    bins_config_path: str = "./configs/bins.yaml"
    routing_config_path: str = "./configs/routing.yaml"
    scenarios_config_path: str = "./configs/scenarios.yaml"

    serial_enabled: bool = True
    serial_port: str = ""
    serial_baud_rate: int = 115200
    serial_timeout_sec: float = 1.0
    serial_reconnect_interval_sec: float = 5.0
    gateway_id: str = "GW_01"

    physical_stale_timeout_sec: int = 30

    simulation_enabled: bool = True
    simulation_auto_start: bool = False
    simulation_bin_count: Optional[int] = Field(default=None, ge=0, le=50)
    simulation_interval_sec: float = 5.0
    simulation_seed: int = 42

    aco_seed: int = 42
    optimizer_debounce_sec: float = 1.0

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        """Allow comma-separated CORS_ORIGINS in .env as well as JSON lists."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    def resolve_path(self, configured_path: str) -> Path:
        """Resolve relative config/database paths against project root."""
        path = Path(configured_path)
        if path.is_absolute():
            return path
        return (PROJECT_ROOT / path).resolve()


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return data


def load_bins_config(settings: Settings) -> BinsConfig:
    """Load and validate bins configuration YAML."""
    raw = _load_yaml(settings.resolve_path(settings.bins_config_path))
    return BinsConfig.model_validate(raw)


def load_hardware_config(settings: Settings) -> dict[str, Any]:
    """Load hardware configuration YAML."""
    return _load_yaml(settings.resolve_path(settings.hardware_config_path))


def load_scenarios_config(settings: Settings) -> ScenariosConfig:
    """Load and validate simulation parameters and scenarios YAML."""
    raw = _load_yaml(settings.resolve_path(settings.scenarios_config_path))
    return ScenariosConfig.model_validate(raw)


def load_routing_config(settings: Settings) -> RoutingConfig:
    """Load and validate routing graph, objective, and ACO configuration YAML."""
    raw = _load_yaml(settings.resolve_path(settings.routing_config_path))
    return RoutingConfig.model_validate(raw)


def configure_logging(level_name: str = "INFO") -> None:
    """Configure root application logging consistently."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


def ensure_data_dir(settings: Settings) -> Path:
    """Ensure parent directory exists for SQLite database."""
    db_path = settings.resolve_path(settings.database_path)
    if str(settings.database_path) != ":memory:" and not os.fspath(db_path).endswith(":memory:"):
        db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path
