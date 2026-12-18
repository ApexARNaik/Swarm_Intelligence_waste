"""Shared telemetry normalization, validation, persistence, and query service."""

from __future__ import annotations

import logging
import sqlite3
import statistics
from datetime import datetime
from typing import Any, Callable, Optional

from backend.config import BinsConfig, Settings
from backend.db.database import (
    Database,
    SourceMismatchError,
    from_utc_iso,
    parse_gas_indicator,
    parse_validity_json,
    utc_now,
)
from backend.models.records import (
    BinDetailResponse,
    BinHistoryResponse,
    BinReadingRecord,
    BinsListResponse,
    DatabaseHealth,
    GasBaselineRequest,
    GasBaselineResponse,
    HealthResponse,
    SerialGatewayHealth,
    SimulatorHealth,
)
from backend.models.telemetry import (
    BinSource,
    BinState,
    GasIndicator,
    NormalizedObservation,
    SensorValidity,
    TelemetryIngest,
)
from backend.services.priority import evaluate_bin_priority

logger = logging.getLogger(__name__)


class BaselineCaptureError(Exception):
    """Raised when a gas baseline cannot be captured due to insufficient readings."""


class TelemetryService:
    """Common ingestion and query service shared across physical and simulated bins."""

    def __init__(
        self,
        *,
        db: Database,
        settings: Settings,
        bins_config: BinsConfig,
        hardware_config: dict[str, Any],
        attraction_gamma: float = 1.0,
        on_state_change: Optional[Callable[[str, bool], Any]] = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.bins_config = bins_config
        self.hardware_config = hardware_config
        self.attraction_gamma = attraction_gamma
        self.on_state_change = on_state_change

    def notify_change(self, reason: str, *, force: bool = False) -> None:
        """Invoke registered state-change listener (e.g., dynamic router) safely."""
        if self.on_state_change is not None:
            try:
                self.on_state_change(reason, force=force)
            except Exception:
                logger.exception("Error in on_state_change callback (%s)", reason)

    def _ultrasonic_bounds(self, bin_row: sqlite3.Row) -> tuple[float, float, float, float]:
        us_cfg = self.hardware_config.get("physical_node", {}).get("ultrasonic", {})
        d_empty = (
            float(bin_row["d_empty_cm"])
            if bin_row["d_empty_cm"] is not None
            else float(us_cfg.get("d_empty_cm", 40.0))
        )
        d_full = (
            float(bin_row["d_full_cm"])
            if bin_row["d_full_cm"] is not None
            else float(us_cfg.get("d_full_cm", 5.0))
        )
        min_valid = float(us_cfg.get("min_valid_cm", 2.0))
        max_valid = float(us_cfg.get("max_valid_cm", 400.0))
        return d_empty, d_full, min_valid, max_valid

    def _gas_config(self, bin_id: str, source: BinSource) -> tuple[str, Optional[float], float]:
        """Resolve (sensor_type, baseline_raw, elevated_ratio) from DB or config."""
        phys_cfg = self.hardware_config.get("physical_node", {})
        gas_cfg = phys_cfg.get("gas_sensor") or {}
        legacy_cfg = phys_cfg.get("mq2") or {}

        default_type = str(gas_cfg.get("sensor_type") or "MQ135")
        sensor_type = default_type if source == BinSource.PHYSICAL else "SIMULATED_GAS"
        default_ratio = float(
            gas_cfg.get(
                "elevated_relative_ratio",
                legacy_cfg.get("elevated_relative_ratio", 1.5),
            )
        )

        db_row = self.db.get_gas_baseline(bin_id)
        if db_row is not None:
            return (
                str(db_row["sensor_type"]),
                float(db_row["baseline_raw"]),
                float(db_row["elevated_relative_ratio"]),
            )

        cfg_baseline = (
            gas_cfg.get("baseline_raw")
            if gas_cfg.get("baseline_raw") is not None
            else legacy_cfg.get("baseline_raw")
        )
        baseline_val = (
            float(cfg_baseline)
            if source == BinSource.PHYSICAL and cfg_baseline is not None
            else None
        )
        return sensor_type, baseline_val, default_ratio

    def _normalize_observation(
        self, payload: TelemetryIngest, bin_row: sqlite3.Row
    ) -> NormalizedObservation:
        """Normalize raw sensor payload while preserving missing readings as None."""
        d_empty, d_full, min_valid_cm, max_valid_cm = self._ultrasonic_bounds(bin_row)
        phys_cfg = self.hardware_config.get("physical_node", {})
        dht_cfg = phys_cfg.get("dht11", {})
        sensor_type, baseline_raw, elevated_ratio = self._gas_config(
            payload.bin_id, payload.source
        )
        resolved_sensor_type = payload.gas_sensor_type or sensor_type

        # 1. Ultrasonic distance & fill percentage
        distance_cm = payload.distance_cm
        distance_valid = False
        if distance_cm is not None:
            if min_valid_cm <= distance_cm <= max_valid_cm:
                distance_valid = True
            else:
                logger.warning(
                    "Out-of-range ultrasonic reading rejected for %s: %.2f cm",
                    payload.bin_id,
                    distance_cm,
                )
                distance_cm = None

        fill_percent = payload.fill_percent
        fill_valid = False
        if fill_percent is not None:
            fill_valid = True
        elif distance_valid and d_empty > d_full:
            raw_fill = 100.0 * (d_empty - distance_cm) / (d_empty - d_full)  # type: ignore[operator]
            fill_percent = round(max(0.0, min(raw_fill, 100.0)), 2)
            fill_valid = True

        # 2. Gas sensor raw ADC (MQ135 physical / simulated) and relative indicator
        gas_raw = payload.gas_raw if payload.gas_raw is not None else payload.mq2_raw
        mq2_valid = gas_raw is not None

        if not mq2_valid:
            gas_indicator = GasIndicator.UNKNOWN
        elif payload.gas_indicator is not None:
            gas_indicator = payload.gas_indicator
        elif baseline_raw is not None and baseline_raw > 0:
            threshold = baseline_raw * elevated_ratio
            gas_indicator = (
                GasIndicator.ELEVATED
                if gas_raw >= threshold  # type: ignore[operator]
                else GasIndicator.NORMAL
            )
        else:
            gas_indicator = GasIndicator.UNKNOWN

        # 3. DHT11 temperature and humidity (never substitute 0 on failure)
        temperature_c = payload.temperature_c
        temp_valid = temperature_c is not None
        if temp_valid and payload.source == BinSource.PHYSICAL:
            min_t = float(dht_cfg.get("min_temp_c", 0.0))
            max_t = float(dht_cfg.get("max_temp_c", 50.0))
            if not (min_t <= temperature_c <= max_t):  # type: ignore[operator]
                logger.warning(
                    "Out-of-range DHT11 temperature rejected for %s: %.2f C",
                    payload.bin_id,
                    temperature_c,
                )
                temperature_c = None
                temp_valid = False

        humidity_percent = payload.humidity_percent
        humidity_valid = humidity_percent is not None
        if humidity_valid and payload.source == BinSource.PHYSICAL:
            min_h = float(dht_cfg.get("min_humidity_percent", 20.0))
            max_h = float(dht_cfg.get("max_humidity_percent", 90.0))
            if not (min_h <= humidity_percent <= max_h):  # type: ignore[operator]
                logger.warning(
                    "Out-of-range DHT11 humidity rejected for %s: %.2f%%",
                    payload.bin_id,
                    humidity_percent,
                )
                humidity_percent = None
                humidity_valid = False

        validity = SensorValidity(
            distance=distance_valid,
            fill=fill_valid,
            mq2=mq2_valid,
            temperature=temp_valid,
            humidity=humidity_valid,
        )

        # Preserve explicit validity overrides only to further invalidate fields
        if payload.validity is not None:
            validity = SensorValidity(
                distance=validity.distance and payload.validity.distance,
                fill=validity.fill and payload.validity.fill,
                mq2=validity.mq2 and payload.validity.mq2,
                temperature=validity.temperature and payload.validity.temperature,
                humidity=validity.humidity and payload.validity.humidity,
            )
            if not validity.distance:
                distance_cm = None
            if not validity.fill:
                fill_percent = None
            if not validity.mq2:
                gas_raw = None
                gas_indicator = GasIndicator.UNKNOWN
            if not validity.temperature:
                temperature_c = None
            if not validity.humidity:
                humidity_percent = None

        return NormalizedObservation(
            bin_id=payload.bin_id,
            source=payload.source,
            gateway_id=payload.gateway_id if payload.source == BinSource.PHYSICAL else None,
            boot_id=payload.boot_id if payload.source == BinSource.PHYSICAL else None,
            packet_id=payload.packet_id if payload.source == BinSource.PHYSICAL else None,
            received_at=payload.received_at,
            distance_cm=distance_cm,
            fill_percent=fill_percent,
            gas_sensor_type=resolved_sensor_type,
            gas_raw=gas_raw,
            mq2_raw=gas_raw,
            gas_indicator=gas_indicator,
            temperature_c=temperature_c,
            humidity_percent=humidity_percent,
            rssi_dbm=payload.rssi_dbm if payload.source == BinSource.PHYSICAL else None,
            snr_db=payload.snr_db if payload.source == BinSource.PHYSICAL else None,
            validity=validity,
        )

    def record_telemetry(self, payload: TelemetryIngest) -> tuple[int, BinDetailResponse]:
        """Validate, normalize, score, and persist an observation atomically."""
        bin_row = self.db.get_bin_row(payload.bin_id)

        if bin_row["source"] != payload.source.value:
            raise SourceMismatchError(
                f"Source isolation violation: bin '{payload.bin_id}' has registered "
                f"source '{bin_row['source']}', received '{payload.source.value}'."
            )

        if payload.source == BinSource.PHYSICAL and payload.boot_id and payload.packet_id is not None:
            latest_pkt = self.db.get_latest_physical_packet_id(
                payload.bin_id, payload.boot_id
            )
            if latest_pkt is not None and payload.packet_id > latest_pkt + 1:
                logger.warning(
                    "Physical sequence gap on %s (boot=%s): expected %d, received %d",
                    payload.bin_id,
                    payload.boot_id,
                    latest_pkt + 1,
                    payload.packet_id,
                )

        obs = self._normalize_observation(payload, bin_row)
        last_service_at = from_utc_iso(bin_row["last_service_at"])

        evaluation = evaluate_bin_priority(
            fill_percent=obs.fill_percent,
            fill_valid=obs.validity.fill,
            gas_indicator=obs.gas_indicator,
            mq2_valid=obs.validity.mq2,
            last_seen=obs.received_at,
            last_service_at=last_service_at,
            now=obs.received_at,
            is_stale=False,
            thresholds=self.bins_config.status_thresholds,
            priority_config=self.bins_config.eligibility_and_priority,
            attraction_gamma=self.attraction_gamma,
        )

        reading_id = self.db.record_observation(
            obs,
            status=evaluation.status,
            priority=evaluation.priority,
            sensor_attraction=evaluation.sensor_attraction,
            eligible=evaluation.eligible,
            exclusion_reason=evaluation.exclusion_reason,
            operator_review_required=evaluation.operator_review_required,
        )

        logger.info(
            "Recorded %s observation for %s (reading_id=%d, status=%s, fill=%s)",
            obs.source.value,
            obs.bin_id,
            reading_id,
            evaluation.status.value,
            obs.fill_percent,
        )
        self.notify_change(f"telemetry:{obs.bin_id}", force=False)
        return reading_id, self.get_bin(obs.bin_id, now=obs.received_at)

    def _row_to_detail(
        self, row: sqlite3.Row, *, now: Optional[datetime] = None
    ) -> BinDetailResponse:
        eval_now = now or utc_now()
        last_seen = from_utc_iso(row["last_seen"])
        last_service_at = from_utc_iso(row["last_service_at"])
        validity = parse_validity_json(row["validity_json"])
        gas_indicator = parse_gas_indicator(row["gas_indicator"])
        source = BinSource(row["source"])

        age_seconds: Optional[float] = None
        is_stale = False
        is_online = bool(row["is_online"]) if "is_online" in row.keys() else True
        if last_seen is not None:
            age_seconds = round(max(0.0, (eval_now - last_seen).total_seconds()), 2)
            if (
                source == BinSource.PHYSICAL
                and age_seconds > float(self.settings.physical_stale_timeout_sec)
            ):
                is_stale = True

        evaluation = evaluate_bin_priority(
            fill_percent=row["current_fill_percent"],
            fill_valid=validity.fill,
            gas_indicator=gas_indicator,
            mq2_valid=validity.mq2,
            last_seen=last_seen,
            last_service_at=last_service_at,
            now=eval_now,
            is_stale=is_stale,
            is_online=is_online,
            offline_reason=row["exclusion_reason"] if not is_online else None,
            thresholds=self.bins_config.status_thresholds,
            priority_config=self.bins_config.eligibility_and_priority,
            attraction_gamma=self.attraction_gamma,
        )

        is_physical = source == BinSource.PHYSICAL
        sensor_type, baseline_raw, _ratio = self._gas_config(row["bin_id"], source)
        raw_gas = row["current_mq2_raw"]
        baseline_configured = baseline_raw is not None and baseline_raw > 0
        deviation_pct: Optional[float] = None
        if raw_gas is not None and baseline_configured and baseline_raw is not None:
            deviation_pct = round(100.0 * (float(raw_gas) - baseline_raw) / baseline_raw, 1)

        if raw_gas is None:
            gas_status_label = "No reading"
        elif gas_indicator == GasIndicator.UNKNOWN and not baseline_configured:
            gas_status_label = "Baseline not set"
        else:
            gas_status_label = gas_indicator.value

        return BinDetailResponse(
            bin_id=row["bin_id"],
            label=row["label"],
            source=source,
            location_x=row["location_x"],
            location_y=row["location_y"],
            current_distance_cm=row["current_distance_cm"],
            current_fill_percent=row["current_fill_percent"],
            current_temperature_c=row["current_temperature_c"],
            current_humidity_percent=row["current_humidity_percent"],
            gas_sensor_type=sensor_type,
            gas_raw=raw_gas,
            current_mq2_raw=raw_gas,
            gas_indicator=gas_indicator,
            gas_baseline_raw=baseline_raw,
            gas_deviation_percent=deviation_pct,
            gas_baseline_configured=baseline_configured,
            gas_status_label=gas_status_label,
            status=evaluation.status,
            priority=evaluation.priority,
            sensor_attraction=evaluation.sensor_attraction,
            eligible=evaluation.eligible,
            exclusion_reason=evaluation.exclusion_reason,
            operator_review_required=evaluation.operator_review_required,
            last_seen=last_seen,
            last_service_at=last_service_at,
            gateway_id=row["gateway_id"] if is_physical else None,
            boot_id=row["boot_id"] if is_physical else None,
            packet_id=row["packet_id"] if is_physical else None,
            rssi_dbm=row["rssi_dbm"] if is_physical else None,
            snr_db=row["snr_db"] if is_physical else None,
            validity=validity,
            stale=is_stale,
            age_seconds=age_seconds,
        )

    def list_bins(self, *, now: Optional[datetime] = None) -> BinsListResponse:
        """Return all registered bins with live freshness and priority evaluation."""
        eval_now = now or utc_now()
        rows = self.db.list_bin_rows()
        items = [self._row_to_detail(r, now=eval_now) for r in rows]
        physical_count = sum(1 for item in items if item.source == BinSource.PHYSICAL)
        simulated_count = sum(1 for item in items if item.source == BinSource.SIMULATED)
        return BinsListResponse(
            count=len(items),
            physical_count=physical_count,
            simulated_count=simulated_count,
            bins=items,
        )

    def get_bin(
        self, bin_id: str, *, now: Optional[datetime] = None
    ) -> BinDetailResponse:
        """Return detailed state and data-quality metadata for one bin."""
        row = self.db.get_bin_row(bin_id)
        return self._row_to_detail(row, now=now or utc_now())

    def get_bin_history(
        self, bin_id: str, *, limit: int = 100, offset: int = 0
    ) -> BinHistoryResponse:
        """Return paginated historical readings for a bin."""
        bin_row = self.db.get_bin_row(bin_id)
        rows, total = self.db.get_bin_history(bin_id, limit=limit, offset=offset)
        source = BinSource(bin_row["source"])
        is_physical = source == BinSource.PHYSICAL
        sensor_type, _baseline, _ratio = self._gas_config(bin_id, source)
        readings = [
            BinReadingRecord(
                reading_id=int(r["reading_id"]),
                bin_id=r["bin_id"],
                source=BinSource(r["source"]),
                received_at=from_utc_iso(r["received_at"]),  # type: ignore[arg-type]
                distance_cm=r["distance_cm"],
                fill_percent=r["fill_percent"],
                gas_sensor_type=sensor_type,
                gas_raw=r["mq2_raw"],
                mq2_raw=r["mq2_raw"],
                temperature_c=r["temperature_c"],
                humidity_percent=r["humidity_percent"],
                gas_indicator=parse_gas_indicator(r["gas_indicator"]),
                validity=parse_validity_json(r["validity_json"]),
                gateway_id=r["gateway_id"] if is_physical else None,
                boot_id=r["boot_id"] if is_physical else None,
                packet_id=r["packet_id"] if is_physical else None,
                rssi_dbm=r["rssi_dbm"] if is_physical else None,
                snr_db=r["snr_db"] if is_physical else None,
            )
            for r in rows
        ]
        return BinHistoryResponse(
            bin_id=bin_id,
            source=source,
            total=total,
            limit=limit,
            offset=offset,
            readings=readings,
        )

    def get_health(
        self,
        *,
        simulator_running: bool = False,
        serial_health: Optional[SerialGatewayHealth] = None,
    ) -> HealthResponse:
        """Return backend, SQLite WAL, serial gateway, and simulator readiness."""
        journal_mode = self.db.get_journal_mode()
        tables = self.db.list_tables()
        bins = self.db.list_bin_rows()

        if serial_health is None:
            port_configured = bool(self.settings.serial_port.strip())
            if not self.settings.serial_enabled:
                gateway_status = "disabled"
            elif not port_configured:
                gateway_status = "unconfigured_no_hardware"
            else:
                gateway_status = "disconnected_worker_not_started"
            serial_health = SerialGatewayHealth(
                enabled=self.settings.serial_enabled,
                port_configured=port_configured,
                port=self.settings.serial_port.strip() or None,
                baud_rate=self.settings.serial_baud_rate,
                connected=False,
                gateway_ready=False,
                gateway_id=self.settings.gateway_id,
                status=gateway_status,
            )

        if not self.settings.simulation_enabled:
            sim_status = "disabled"
        elif simulator_running:
            sim_status = "running"
        else:
            sim_status = "ready_not_started"

        return HealthResponse(
            status="ok",
            environment=self.settings.app_env,
            timestamp_utc=utc_now(),
            registered_bins=len(bins),
            physical_stale_timeout_sec=self.settings.physical_stale_timeout_sec,
            database=DatabaseHealth(
                connected=True,
                journal_mode=journal_mode,
                tables=tables,
            ),
            serial_gateway=serial_health,
            simulator=SimulatorHealth(
                enabled=self.settings.simulation_enabled,
                status=sim_status,
            ),
        )

    def _reclassify_bin_from_baseline(self, bin_id: str) -> None:
        """Re-evaluate current stored gas classification when baseline changes."""
        row = self.db.get_bin_row(bin_id)
        source = BinSource(row["source"])
        validity = parse_validity_json(row["validity_json"])
        raw_gas = row["current_mq2_raw"]
        _sensor_type, baseline_raw, ratio = self._gas_config(bin_id, source)

        if raw_gas is None or not validity.mq2:
            new_indicator = GasIndicator.UNKNOWN
        elif baseline_raw is not None and baseline_raw > 0:
            new_indicator = (
                GasIndicator.ELEVATED
                if float(raw_gas) >= baseline_raw * ratio
                else GasIndicator.NORMAL
            )
        else:
            new_indicator = GasIndicator.UNKNOWN

        eval_now = utc_now()
        last_seen = from_utc_iso(row["last_seen"])
        last_service_at = from_utc_iso(row["last_service_at"])
        is_online = bool(row["is_online"]) if "is_online" in row.keys() else True
        is_stale = (
            last_seen is not None
            and source == BinSource.PHYSICAL
            and (eval_now - last_seen).total_seconds()
            > float(self.settings.physical_stale_timeout_sec)
        )

        evaluation = evaluate_bin_priority(
            fill_percent=row["current_fill_percent"],
            fill_valid=validity.fill,
            gas_indicator=new_indicator,
            mq2_valid=validity.mq2,
            last_seen=last_seen,
            last_service_at=last_service_at,
            now=eval_now,
            is_stale=is_stale,
            is_online=is_online,
            offline_reason=row["exclusion_reason"] if not is_online else None,
            thresholds=self.bins_config.status_thresholds,
            priority_config=self.bins_config.eligibility_and_priority,
            attraction_gamma=self.attraction_gamma,
        )
        self.db.update_bin_gas_classification(
            bin_id=bin_id,
            gas_indicator=new_indicator,
            status=evaluation.status,
            priority=evaluation.priority,
            sensor_attraction=evaluation.sensor_attraction,
            eligible=evaluation.eligible,
            exclusion_reason=evaluation.exclusion_reason,
            operator_review_required=evaluation.operator_review_required,
        )
        self.notify_change(f"gas_baseline:{bin_id}", force=False)

    def get_gas_baseline(self, bin_id: str) -> GasBaselineResponse:
        """Return persisted gas baseline configuration and current deviation."""
        detail = self.get_bin(bin_id)
        db_row = self.db.get_gas_baseline(bin_id)
        _sensor_type, baseline_raw, ratio = self._gas_config(bin_id, detail.source)
        return GasBaselineResponse(
            bin_id=bin_id,
            sensor_type=detail.gas_sensor_type,
            configured=detail.gas_baseline_configured,
            baseline_raw=baseline_raw,
            sample_count=int(db_row["sample_count"]) if db_row is not None else 0,
            elevated_relative_ratio=ratio,
            established_at=from_utc_iso(db_row["established_at"])
            if db_row is not None
            else None,
            current_gas_raw=detail.gas_raw,
            deviation_percent=detail.gas_deviation_percent,
            gas_indicator=detail.gas_indicator,
            gas_status_label=detail.gas_status_label,
            notes=db_row["notes"] if db_row is not None else None,
        )

    def set_gas_baseline(
        self, bin_id: str, request: Optional[GasBaselineRequest] = None
    ) -> GasBaselineResponse:
        """Capture and persist a normal gas baseline from recent readings or explicit value."""
        row = self.db.get_bin_row(bin_id)
        source = BinSource(row["source"])
        sensor_type, _existing_baseline, default_ratio = self._gas_config(bin_id, source)
        req = request or GasBaselineRequest()
        ratio = (
            req.elevated_relative_ratio
            if req.elevated_relative_ratio is not None
            else default_ratio
        )

        if req.manual_baseline_raw is not None:
            baseline_val = round(float(req.manual_baseline_raw), 2)
            sample_count = 1
        else:
            samples = self.db.get_recent_valid_gas_readings(
                bin_id, limit=req.sample_window
            )
            if not samples:
                raise BaselineCaptureError(
                    f"No valid {sensor_type} readings available for {bin_id} yet. "
                    "Receive at least one physical packet before setting the normal baseline."
                )
            baseline_val = round(float(statistics.median(samples)), 2)
            sample_count = len(samples)

        self.db.upsert_gas_baseline(
            bin_id=bin_id,
            sensor_type=sensor_type,
            baseline_raw=baseline_val,
            sample_count=sample_count,
            elevated_relative_ratio=ratio,
            notes=req.notes or "Captured under normal environmental conditions",
        )
        self._reclassify_bin_from_baseline(bin_id)
        logger.info(
            "Gas baseline set for %s (%s): baseline_raw=%.2f, samples=%d, ratio=%.2f",
            bin_id,
            sensor_type,
            baseline_val,
            sample_count,
            ratio,
        )
        return self.get_gas_baseline(bin_id)

    def clear_gas_baseline(self, bin_id: str) -> GasBaselineResponse:
        """Clear persisted gas baseline and reclassify current reading."""
        self.db.get_bin_row(bin_id)
        self.db.delete_gas_baseline(bin_id)
        self._reclassify_bin_from_baseline(bin_id)
        return self.get_gas_baseline(bin_id)
