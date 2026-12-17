"""Configurable virtual-bin simulator for BIN_02..BIN_05+ (PRD Section 8)."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.config import (
    BinConfigEntry,
    BinsConfig,
    ScenariosConfig,
    Settings,
)
from backend.db.database import (
    BinNotFoundError,
    Database,
    SourceMismatchError,
    utc_now,
)
from backend.models.telemetry import (
    BinSource,
    GasIndicator,
    SensorValidity,
    TelemetryIngest,
)
from backend.services.telemetry import TelemetryService

logger = logging.getLogger(__name__)


class ScenarioNotFoundError(Exception):
    """Raised when a requested simulation scenario name does not exist."""


class SimulatedBinState(BaseModel):
    """Internal & API-facing state of a single software-simulated bin."""

    model_config = ConfigDict(allow_inf_nan=False)

    bin_id: str
    label: str
    location_x: float
    location_y: float
    fill_percent: Optional[float] = Field(default=30.0, ge=0.0, le=100.0)
    fill_rate_per_min: float = Field(default=1.0, ge=0.0)
    mq2_raw: Optional[int] = Field(default=600, ge=0)
    gas_indicator: GasIndicator = GasIndicator.NORMAL
    temperature_c: Optional[float] = 26.5
    humidity_percent: Optional[float] = Field(default=60.0, ge=0.0, le=100.0)
    online: bool = True
    last_updated: Optional[datetime] = None
    fill_valid: bool = True
    mq2_valid: bool = True
    temperature_valid: bool = True
    humidity_valid: bool = True


class SimulationBinPatch(BaseModel):
    """Manual adjustment payload for PATCH /api/simulation/bins/{bin_id}."""

    model_config = ConfigDict(allow_inf_nan=False)

    fill_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    fill_rate_per_min: Optional[float] = Field(default=None, ge=0.0)
    mq2_raw: Optional[int] = Field(default=None, ge=0)
    gas_indicator: Optional[GasIndicator] = None
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    online: Optional[bool] = None
    fill_valid: Optional[bool] = None
    mq2_valid: Optional[bool] = None
    temperature_valid: Optional[bool] = None
    humidity_valid: Optional[bool] = None


class SimulationStartRequest(BaseModel):
    """Optional parameters for POST /api/simulation/start."""

    model_config = ConfigDict(allow_inf_nan=False)

    update_interval_sec: Optional[float] = Field(default=None, gt=0.0, le=3600.0)


class SimulationResetRequest(BaseModel):
    """Optional parameters for POST /api/simulation/reset."""

    model_config = ConfigDict(allow_inf_nan=False)

    scenario: Optional[str] = None
    seed: Optional[int] = None
    virtual_bin_count: Optional[int] = Field(default=None, ge=0, le=50)


class SimulationScenarioRequest(BaseModel):
    """Payload for POST /api/simulation/scenario."""

    scenario: str = Field(..., min_length=1, max_length=64)


class SimulationStatusResponse(BaseModel):
    """Response contract for GET /api/simulation/status and control actions."""

    enabled: bool
    running: bool
    virtual_bin_count: int
    update_interval_sec: float
    seed: int
    tick_count: int
    active_scenario: Optional[str] = None
    available_scenarios: list[str]
    bins: list[SimulatedBinState]


class CollectionEventRequest(BaseModel):
    """Payload for POST /api/collection/events."""

    bin_id: str = Field(..., min_length=1, max_length=32)
    route_id: Optional[int] = Field(default=None, ge=1)
    notes: Optional[str] = Field(default=None, max_length=500)


class CollectionEventResponse(BaseModel):
    """Response contract after recording a collection event."""

    event_id: int
    bin_id: str
    source: BinSource
    collected_at: datetime
    simulated_fill_reset: bool
    notes: Optional[str] = None


class VirtualBinSimulator:
    """Manages virtual bins (BIN_02..BIN_05+) feeding the shared TelemetryService."""

    def __init__(
        self,
        *,
        db: Database,
        telemetry_service: TelemetryService,
        settings: Settings,
        bins_config: BinsConfig,
        scenarios_config: ScenariosConfig,
    ) -> None:
        self.db = db
        self.telemetry_service = telemetry_service
        self.settings = settings
        self.bins_config = bins_config
        self.scenarios_config = scenarios_config

        sim_cfg = scenarios_config.simulator
        self.seed: int = (
            settings.simulation_seed
            if settings.simulation_seed is not None
            else sim_cfg.random_seed
        )
        self.update_interval_sec: float = (
            settings.simulation_interval_sec or sim_cfg.update_interval_sec
        )
        self.virtual_bin_count: int = (
            settings.simulation_bin_count
            if settings.simulation_bin_count is not None
            else sim_cfg.virtual_bin_count
        )

        self._rng = random.Random(self.seed)
        self._running = False
        self._task: Optional[asyncio.Task[None]] = None
        self._tick_count = 0
        self._active_scenario: Optional[str] = None
        self._bins: dict[str, SimulatedBinState] = {}
        self._baseline_entries: dict[str, BinConfigEntry] = {}

        self._initialize_virtual_bins(self.virtual_bin_count)

    def _build_virtual_entries(self, count: int) -> list[BinConfigEntry]:
        configured = [
            entry
            for entry in self.bins_config.bins
            if entry.source == BinSource.SIMULATED.value and entry.bin_id != "BIN_01"
        ]
        if count <= len(configured):
            return configured[:count]

        entries = list(configured)
        for idx in range(len(configured) + 2, count + 2):
            bin_id = f"BIN_{idx:02d}"
            offset = idx - 2
            entries.append(
                BinConfigEntry(
                    bin_id=bin_id,
                    label=f"Virtual Bin {idx:02d}",
                    source=BinSource.SIMULATED.value,
                    location_x=round(1.5 + (offset % 4) * 0.8, 2),
                    location_y=round((-1 if offset % 2 else 1) * (1.0 + (offset // 4) * 0.7), 2),
                    initial_fill_percent=35.0,
                    fill_rate_per_min=1.2,
                    initial_mq2_raw=610,
                    initial_temperature_c=26.5,
                    initial_humidity_percent=60.0,
                )
            )
        return entries

    def _initialize_virtual_bins(self, count: int) -> None:
        entries = self._build_virtual_entries(count)
        if entries:
            self.db.seed_default_bins(entries)
        self._baseline_entries = {e.bin_id: e for e in entries}
        self._bins = {}
        for entry in entries:
            self._bins[entry.bin_id] = SimulatedBinState(
                bin_id=entry.bin_id,
                label=entry.label,
                location_x=entry.location_x,
                location_y=entry.location_y,
                fill_percent=entry.initial_fill_percent
                if entry.initial_fill_percent is not None
                else 30.0,
                fill_rate_per_min=entry.fill_rate_per_min
                if entry.fill_rate_per_min is not None
                else 1.0,
                mq2_raw=entry.initial_mq2_raw
                if entry.initial_mq2_raw is not None
                else 600,
                gas_indicator=GasIndicator.NORMAL,
                temperature_c=entry.initial_temperature_c
                if entry.initial_temperature_c is not None
                else 26.5,
                humidity_percent=entry.initial_humidity_percent
                if entry.initial_humidity_percent is not None
                else 60.0,
                online=True,
                last_updated=None,
            )

    def _assert_simulated_target(self, bin_id: str) -> SimulatedBinState:
        if bin_id == "BIN_01":
            raise SourceMismatchError(
                "BIN_01 is a PHYSICAL bin and cannot be controlled by the simulator."
            )
        if bin_id not in self._bins:
            row = None
            try:
                row = self.db.get_bin_row(bin_id)
            except BinNotFoundError:
                raise
            if row["source"] == BinSource.PHYSICAL.value:
                raise SourceMismatchError(
                    f"Bin '{bin_id}' is PHYSICAL and cannot be simulated."
                )
            raise BinNotFoundError(f"Simulated bin '{bin_id}' is not active.")
        return self._bins[bin_id]

    def _emit_bin_observation(
        self, state: SimulatedBinState, *, now: Optional[datetime] = None
    ) -> None:
        """Send a single simulated bin state through TelemetryService."""
        if state.bin_id == "BIN_01":
            raise SourceMismatchError("Simulator must never emit observations for BIN_01.")

        ts = now or utc_now()
        if not state.online:
            self.db.set_bin_online_status(
                state.bin_id,
                is_online=False,
                exclusion_reason="Simulated bin set offline",
            )
            state.last_updated = ts
            self.telemetry_service.notify_change(
                f"simulated_offline:{state.bin_id}", force=False
            )
            return

        validity = SensorValidity(
            distance=False,
            fill=state.fill_valid and state.fill_percent is not None,
            mq2=state.mq2_valid and state.mq2_raw is not None,
            temperature=state.temperature_valid and state.temperature_c is not None,
            humidity=state.humidity_valid and state.humidity_percent is not None,
        )

        ingest = TelemetryIngest(
            bin_id=state.bin_id,
            source=BinSource.SIMULATED,
            received_at=ts,
            distance_cm=None,
            fill_percent=state.fill_percent if validity.fill else None,
            mq2_raw=state.mq2_raw if validity.mq2 else None,
            gas_indicator=state.gas_indicator if validity.mq2 else GasIndicator.UNKNOWN,
            temperature_c=state.temperature_c if validity.temperature else None,
            humidity_percent=state.humidity_percent if validity.humidity else None,
            gateway_id=None,
            boot_id=None,
            packet_id=None,
            rssi_dbm=None,
            snr_db=None,
            validity=validity,
        )
        self.telemetry_service.record_telemetry(ingest)
        state.last_updated = ts

    def step(
        self,
        *,
        elapsed_sec: Optional[float] = None,
        now: Optional[datetime] = None,
    ) -> SimulationStatusResponse:
        """Advance all online simulated bins by one tick and persist observations."""
        dt_sec = elapsed_sec if elapsed_sec is not None else self.update_interval_sec
        sim_cfg = self.scenarios_config.simulator
        tick_time = now or utc_now()

        for bin_id in sorted(self._bins):
            state = self._bins[bin_id]
            if not state.online:
                self._emit_bin_observation(state, now=tick_time)
                continue

            if state.fill_valid and state.fill_percent is not None:
                delta_fill = state.fill_rate_per_min * (dt_sec / 60.0)
                jitter = (
                    self._rng.uniform(0.0, sim_cfg.fill_jitter_percent)
                    if sim_cfg.fill_jitter_percent > 0 and state.fill_rate_per_min > 0
                    else 0.0
                )
                state.fill_percent = round(
                    max(0.0, min(state.fill_percent + delta_fill + jitter, 100.0)),
                    2,
                )

            if state.temperature_valid and state.temperature_c is not None:
                t_jit = self._rng.uniform(-sim_cfg.temp_jitter_c, sim_cfg.temp_jitter_c)
                state.temperature_c = round(state.temperature_c + t_jit, 2)

            if state.humidity_valid and state.humidity_percent is not None:
                h_jit = self._rng.uniform(
                    -sim_cfg.humidity_jitter_percent,
                    sim_cfg.humidity_jitter_percent,
                )
                state.humidity_percent = round(
                    max(0.0, min(state.humidity_percent + h_jit, 100.0)), 2
                )

            if state.mq2_valid and state.mq2_raw is not None:
                m_jit = self._rng.randint(-sim_cfg.mq2_jitter_raw, sim_cfg.mq2_jitter_raw)
                state.mq2_raw = max(0, state.mq2_raw + m_jit)

            self._emit_bin_observation(state, now=tick_time)

        self._tick_count += 1
        return self.get_status()

    async def _run_loop(self) -> None:
        logger.info(
            "Virtual-bin simulation loop started (interval=%.2fs, seed=%d, bins=%d)",
            self.update_interval_sec,
            self.seed,
            len(self._bins),
        )
        try:
            while self._running:
                await asyncio.sleep(self.update_interval_sec)
                if not self._running:
                    break
                self.step()
        except asyncio.CancelledError:
            logger.debug("Simulation loop cancelled.")
        except Exception:
            logger.exception("Unexpected error in simulation loop; stopping.")
            self._running = False

    async def start(
        self, *, update_interval_sec: Optional[float] = None
    ) -> SimulationStatusResponse:
        """Start periodic background simulation (idempotent)."""
        if update_interval_sec is not None:
            self.update_interval_sec = update_interval_sec

        if not self._running:
            self._running = True
            if self._tick_count == 0:
                self.step(elapsed_sec=0.0)
            self._task = asyncio.create_task(self._run_loop())
        return self.get_status()

    async def stop(self) -> SimulationStatusResponse:
        """Stop periodic background simulation cleanly."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Virtual-bin simulation loop stopped.")
        return self.get_status()

    def reset(
        self,
        *,
        scenario: Optional[str] = None,
        seed: Optional[int] = None,
        virtual_bin_count: Optional[int] = None,
    ) -> SimulationStatusResponse:
        """Reset virtual bins to configured defaults (or a scenario) with optional seed."""
        if seed is not None:
            self.seed = seed
        self._rng = random.Random(self.seed)
        self._tick_count = 0

        if virtual_bin_count is not None:
            self.virtual_bin_count = virtual_bin_count
        self._initialize_virtual_bins(self.virtual_bin_count)

        if scenario is not None:
            return self.apply_scenario(scenario)

        self._active_scenario = None
        now = utc_now()
        for bin_id in sorted(self._bins):
            self._emit_bin_observation(self._bins[bin_id], now=now)
        logger.info(
            "Virtual bins reset (seed=%d, count=%d)", self.seed, len(self._bins)
        )
        return self.get_status()

    def apply_scenario(self, scenario_name: str) -> SimulationStatusResponse:
        """Apply a named demonstration scenario exclusively to virtual bins."""
        scenario_def = self.scenarios_config.scenarios.get(scenario_name)
        if scenario_def is None:
            available = ", ".join(sorted(self.scenarios_config.scenarios.keys()))
            raise ScenarioNotFoundError(
                f"Unknown scenario '{scenario_name}'. Available: {available}"
            )

        now = utc_now()
        for bin_id, override in scenario_def.bins.items():
            if bin_id == "BIN_01":
                continue
            if bin_id not in self._bins:
                continue
            state = self._bins[bin_id]
            if override.fill_percent is not None:
                state.fill_percent = override.fill_percent
                state.fill_valid = True
            if override.fill_rate_per_min is not None:
                state.fill_rate_per_min = override.fill_rate_per_min
            if override.mq2_raw is not None:
                state.mq2_raw = override.mq2_raw
                state.mq2_valid = True
            if override.gas_indicator is not None:
                state.gas_indicator = GasIndicator(override.gas_indicator)
            if override.temperature_c is not None:
                state.temperature_c = override.temperature_c
                state.temperature_valid = True
            if override.humidity_percent is not None:
                state.humidity_percent = override.humidity_percent
                state.humidity_valid = True
            if override.online is not None:
                state.online = override.online

        for bin_id in sorted(self._bins):
            self._emit_bin_observation(self._bins[bin_id], now=now)

        self._active_scenario = scenario_name
        logger.info("Applied simulation scenario '%s'", scenario_name)
        return self.get_status()

    def patch_bin(
        self, bin_id: str, patch: SimulationBinPatch
    ) -> SimulatedBinState:
        """Manually adjust an individual simulated bin and immediately persist state."""
        state = self._assert_simulated_target(bin_id)

        if patch.fill_percent is not None:
            state.fill_percent = patch.fill_percent
            state.fill_valid = True
        if patch.fill_rate_per_min is not None:
            state.fill_rate_per_min = patch.fill_rate_per_min
        if patch.mq2_raw is not None:
            state.mq2_raw = patch.mq2_raw
            state.mq2_valid = True
        if patch.gas_indicator is not None:
            state.gas_indicator = patch.gas_indicator
        if patch.temperature_c is not None:
            state.temperature_c = patch.temperature_c
            state.temperature_valid = True
        if patch.humidity_percent is not None:
            state.humidity_percent = patch.humidity_percent
            state.humidity_valid = True
        if patch.fill_valid is not None:
            state.fill_valid = patch.fill_valid
        if patch.mq2_valid is not None:
            state.mq2_valid = patch.mq2_valid
        if patch.temperature_valid is not None:
            state.temperature_valid = patch.temperature_valid
        if patch.humidity_valid is not None:
            state.humidity_valid = patch.humidity_valid
        if patch.online is not None:
            state.online = patch.online

        self._emit_bin_observation(state)
        return state.model_copy()

    def collect_bin(
        self,
        bin_id: str,
        *,
        route_id: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> CollectionEventResponse:
        """Record collection event; reset fill ONLY for simulated bins (PRD 9.3)."""
        now = utc_now()
        bin_row = self.db.get_bin_row(bin_id)
        source = BinSource(bin_row["source"])
        event_id = self.db.save_collection_event(
            bin_id=bin_id,
            route_id=route_id,
            notes=notes,
            collected_at=now,
        )

        if source == BinSource.SIMULATED and bin_id in self._bins:
            state = self._bins[bin_id]
            baseline = self._baseline_entries.get(bin_id)
            state.fill_percent = (
                self.scenarios_config.simulator.post_collection_fill_percent
            )
            state.fill_valid = True
            state.gas_indicator = GasIndicator.NORMAL
            if baseline is not None and baseline.initial_mq2_raw is not None:
                state.mq2_raw = baseline.initial_mq2_raw
            state.online = True
            self._emit_bin_observation(state, now=now)
            self.telemetry_service.notify_change(
                f"collection_event:{bin_id}", force=True
            )
            logger.info("Simulated bin %s collected and fill reset.", bin_id)
            return CollectionEventResponse(
                event_id=event_id,
                bin_id=bin_id,
                source=source,
                collected_at=now,
                simulated_fill_reset=True,
                notes=notes,
            )

        self.telemetry_service.notify_change(
            f"collection_event:{bin_id}", force=True
        )
        logger.info(
            "Physical bin %s collection recorded (no simulated fill generated).",
            bin_id,
        )
        return CollectionEventResponse(
            event_id=event_id,
            bin_id=bin_id,
            source=source,
            collected_at=now,
            simulated_fill_reset=False,
            notes=notes,
        )

    def get_status(self) -> SimulationStatusResponse:
        """Return current simulator status and active virtual bin states."""
        return SimulationStatusResponse(
            enabled=self.settings.simulation_enabled,
            running=self._running,
            virtual_bin_count=len(self._bins),
            update_interval_sec=self.update_interval_sec,
            seed=self.seed,
            tick_count=self._tick_count,
            active_scenario=self._active_scenario,
            available_scenarios=sorted(self.scenarios_config.scenarios.keys()),
            bins=[self._bins[k].model_copy() for k in sorted(self._bins)],
        )
