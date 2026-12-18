"""Pydantic validation, missing-null preservation, normalization, and priority tests."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config import EligibilityPriorityConfig, StatusThresholdsConfig
from backend.models.telemetry import (
    BinSource,
    BinStatus,
    GasIndicator,
    LoRaPacketV1,
    TelemetryIngest,
)
from backend.services.priority import classify_fill_status, evaluate_bin_priority
from backend.services.telemetry import TelemetryService


def test_missing_sensor_readings_stay_null_not_zero(
    telemetry_service: TelemetryService,
) -> None:
    ingest = TelemetryIngest(
        bin_id="BIN_01",
        source=BinSource.PHYSICAL,
        gateway_id="GW_01",
        boot_id="B1",
        packet_id=1,
        distance_cm=None,
        mq2_raw=None,
        temperature_c=None,
        humidity_percent=None,
    )
    _, detail = telemetry_service.record_telemetry(ingest)

    assert detail.current_distance_cm is None
    assert detail.current_fill_percent is None
    assert detail.current_mq2_raw is None
    assert detail.current_temperature_c is None
    assert detail.current_humidity_percent is None
    assert detail.gas_indicator == GasIndicator.UNKNOWN
    assert detail.status == BinStatus.UNKNOWN
    assert detail.eligible is False
    assert detail.operator_review_required is True
    assert detail.validity.distance is False
    assert detail.validity.fill is False
    assert detail.validity.mq2 is False
    assert detail.validity.temperature is False
    assert detail.validity.humidity is False


def test_zero_celsius_is_valid_and_distinct_from_missing(
    telemetry_service: TelemetryService,
) -> None:
    ingest = TelemetryIngest(
        bin_id="BIN_01",
        source=BinSource.PHYSICAL,
        gateway_id="GW_01",
        boot_id="B1",
        packet_id=2,
        distance_cm=16.0,  # 80.0% fill for confirmed 40..10 cm calibration
        mq2_raw=650,
        temperature_c=0.0,
        humidity_percent=None,
    )
    _, detail = telemetry_service.record_telemetry(ingest)

    assert detail.current_temperature_c == 0.0
    assert detail.validity.temperature is True
    assert detail.current_humidity_percent is None
    assert detail.validity.humidity is False
    assert detail.current_fill_percent == pytest.approx(80.0)
    assert detail.status == BinStatus.CRITICAL
    assert detail.eligible is True


def test_partial_out_of_range_sensors_rejected_without_dropping_valid_fields(
    telemetry_service: TelemetryService,
) -> None:
    ingest = TelemetryIngest(
        bin_id="BIN_01",
        source=BinSource.PHYSICAL,
        gateway_id="GW_01",
        boot_id="B1",
        packet_id=3,
        distance_cm=25.0,      # valid -> 50.0% fill for confirmed 40..10 cm calibration
        mq2_raw=700,           # valid, no baseline -> UNKNOWN gas_indicator
        temperature_c=85.0,    # out of DHT11 bounds (0..50) -> nulled
        humidity_percent=5.0,  # out of DHT11 bounds (20..90) -> nulled
    )
    _, detail = telemetry_service.record_telemetry(ingest)

    assert detail.current_fill_percent == pytest.approx(50.0)
    assert detail.validity.fill is True
    assert detail.current_mq2_raw == 700
    assert detail.validity.mq2 is True
    assert detail.gas_indicator == GasIndicator.UNKNOWN
    assert detail.current_temperature_c is None
    assert detail.validity.temperature is False
    assert detail.current_humidity_percent is None
    assert detail.validity.humidity is False


def test_pydantic_rejects_nan_and_out_of_bounds_values() -> None:
    with pytest.raises(ValidationError):
        TelemetryIngest(
            bin_id="BIN_02",
            source=BinSource.SIMULATED,
            fill_percent=math.nan,
        )

    with pytest.raises(ValidationError):
        TelemetryIngest(
            bin_id="BIN_02",
            source=BinSource.SIMULATED,
            fill_percent=105.0,
        )

    with pytest.raises(ValidationError):
        LoRaPacketV1(
            v=2,
            id="BIN_01",
            boot="A1",
            seq=1,
        )


def test_mq2_baseline_evaluation(telemetry_service: TelemetryService) -> None:
    telemetry_service.hardware_config["physical_node"]["gas_sensor"]["baseline_raw"] = 500
    telemetry_service.hardware_config["physical_node"]["gas_sensor"]["elevated_relative_ratio"] = 1.5

    _, normal_detail = telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="B2",
            packet_id=1,
            distance_cm=30.0,
            mq2_raw=600,
        )
    )
    assert normal_detail.gas_indicator == GasIndicator.NORMAL

    _, elevated_detail = telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="B2",
            packet_id=2,
            distance_cm=30.0,
            mq2_raw=800,
        )
    )
    assert elevated_detail.gas_indicator == GasIndicator.ELEVATED
    assert elevated_detail.eligible is True
    assert elevated_detail.operator_review_required is True


def test_status_thresholds_and_priority_formula() -> None:
    thresholds = StatusThresholdsConfig()
    assert classify_fill_status(39.9, thresholds) == BinStatus.LOW
    assert classify_fill_status(40.0, thresholds) == BinStatus.MEDIUM
    assert classify_fill_status(59.9, thresholds) == BinStatus.MEDIUM
    assert classify_fill_status(60.0, thresholds) == BinStatus.HIGH
    assert classify_fill_status(79.9, thresholds) == BinStatus.HIGH
    assert classify_fill_status(80.0, thresholds) == BinStatus.CRITICAL

    now = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
    last_service = now - timedelta(hours=12)
    eval_res = evaluate_bin_priority(
        fill_percent=75.0,
        fill_valid=True,
        gas_indicator=GasIndicator.ELEVATED,
        mq2_valid=True,
        last_seen=now,
        last_service_at=last_service,
        now=now,
        is_stale=False,
        thresholds=thresholds,
        priority_config=EligibilityPriorityConfig(),
    )
    # 0.80 * 0.75 + 0.15 * 1.0 + 0.05 * (12/24) = 0.60 + 0.15 + 0.025 = 0.775
    assert eval_res.priority == pytest.approx(0.775)
    assert eval_res.eligible is True


def test_mq135_baseline_persistence_deviation_and_legacy_compatibility(
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient
    from backend.config import Settings
    from backend.ingestion.packet_parser import parse_serial_line
    from backend.main import create_app

    db_file = tmp_path / "baseline_persist.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        serial_port="",
        optimizer_debounce_sec=0.0,
    )

    # 1. Verify legacy "mq2" key and new "gas" key both parse into gas_raw & mq2_raw
    legacy = parse_serial_line(
        'TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-70,"snr_db":8.0,'
        '"payload":{"v":1,"id":"BIN_01","boot":"B1","seq":1,"d_cm":25.0,"mq2":500,"temp_c":26.0,"rh":60.0}}\n'
    )
    assert legacy.ingest is not None
    assert legacy.ingest.gas_sensor_type == "MQ135"
    assert legacy.ingest.gas_raw == 500
    assert legacy.ingest.mq2_raw == 500

    generic = parse_serial_line(
        'TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-70,"snr_db":8.0,'
        '"payload":{"v":1,"id":"BIN_01","boot":"B1","seq":2,"d_cm":25.0,"gas":520,"temp_c":26.0,"rh":60.0}}\n'
    )
    assert generic.ingest is not None
    assert generic.ingest.gas_raw == 520
    assert generic.ingest.mq2_raw == 520

    with TestClient(create_app(settings_override=settings)) as client:
        # Before readings arrive, capturing baseline fails cleanly with 422
        empty_resp = client.post("/api/bins/BIN_01/gas-baseline")
        assert empty_resp.status_code == 422

        # Ingest normal clean-air MQ135 readings (via legacy mq2 packet format)
        svc = client.app.state.telemetry_service
        svc.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="M1",
                packet_id=1,
                distance_cm=30.0,
                mq2_raw=480,
            )
        )
        svc.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="M1",
                packet_id=2,
                distance_cm=30.0,
                mq2_raw=500,
            )
        )

        # Until baseline is set, show "Baseline not set"
        before_bin = client.get("/api/bins/BIN_01").json()
        assert before_bin["gas_sensor_type"] == "MQ135"
        assert before_bin["gas_baseline_configured"] is False
        assert before_bin["gas_status_label"] == "Baseline not set"

        # Set normal baseline from recent readings -> median(480, 500) = 490.0
        set_resp = client.post(
            "/api/bins/BIN_01/gas-baseline", json={"sample_window": 10}
        )
        assert set_resp.status_code == 200
        b_data = set_resp.json()
        assert b_data["configured"] is True
        assert b_data["sensor_type"] == "MQ135"
        assert b_data["baseline_raw"] == pytest.approx(490.0)
        assert b_data["sample_count"] == 2
        assert b_data["gas_indicator"] == "NORMAL"
        assert b_data["gas_status_label"] == "NORMAL"

    # Restart app on the same SQLite DB -> baseline persists across restarts
    with TestClient(create_app(settings_override=settings)) as client_restarted:
        get_resp = client_restarted.get("/api/bins/BIN_01/gas-baseline")
        assert get_resp.status_code == 200
        assert get_resp.json()["configured"] is True
        assert get_resp.json()["baseline_raw"] == pytest.approx(490.0)

        # Send elevated MQ135 reading (>= 490 * 1.5 = 735) -> classified ELEVATED
        client_restarted.app.state.telemetry_service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="M2",
                packet_id=1,
                distance_cm=30.0,
                mq2_raw=800,
            )
        )
        after_bin = client_restarted.get("/api/bins/BIN_01").json()
        assert after_bin["gas_indicator"] == "ELEVATED"
        assert after_bin["gas_status_label"] == "ELEVATED"
        assert after_bin["gas_raw"] == 800
        assert after_bin["gas_deviation_percent"] == pytest.approx(63.3, abs=0.2)

        # Clear baseline returns to "Baseline not set"
        clr = client_restarted.delete("/api/bins/BIN_01/gas-baseline")
        assert clr.status_code == 200
        assert clr.json()["configured"] is False
        assert clr.json()["gas_status_label"] == "Baseline not set"
