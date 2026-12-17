"""Source isolation, duplicate packet rejection, and sequence gap tests."""

from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from backend.db.database import Database, DuplicatePacketError, SourceMismatchError
from backend.models.telemetry import (
    BinSource,
    BinStatus,
    GasIndicator,
    NormalizedObservation,
    SensorValidity,
    TelemetryIngest,
)
from backend.services.telemetry import TelemetryService


def test_simulated_payload_cannot_target_physical_bin_at_schema_layer() -> None:
    with pytest.raises(ValidationError, match="BIN_01"):
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.SIMULATED,
            fill_percent=95.0,
        )


def test_simulated_payload_cannot_carry_radio_metadata() -> None:
    with pytest.raises(ValidationError, match="radio metadata"):
        TelemetryIngest(
            bin_id="BIN_02",
            source=BinSource.SIMULATED,
            fill_percent=50.0,
            rssi_dbm=-70.0,
        )


def test_simulated_cannot_overwrite_physical_bin_even_when_bypassing_schema(
    db: Database, telemetry_service: TelemetryService
) -> None:
    # Seed legitimate physical reading on BIN_01
    telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="A7",
            packet_id=10,
            distance_cm=15.5,
            mq2_raw=710,
            temperature_c=26.0,
            humidity_percent=60.0,
            rssi_dbm=-74.0,
            snr_db=7.5,
        )
    )

    # Attempt direct DB write with constructed SIMULATED observation targeting BIN_01
    spoofed = NormalizedObservation.model_construct(
        bin_id="BIN_01",
        source=BinSource.SIMULATED,
        gateway_id=None,
        boot_id=None,
        packet_id=None,
        fill_percent=12.0,
        gas_indicator=GasIndicator.NORMAL,
        validity=SensorValidity(fill=True),
    )
    with pytest.raises(SourceMismatchError):
        db.record_observation(
            spoofed,
            status=BinStatus.LOW,
            priority=0.1,
            eligible=False,
            exclusion_reason=None,
            operator_review_required=False,
        )

    # Verify BIN_01 physical state remains intact
    bin1 = telemetry_service.get_bin("BIN_01")
    assert bin1.source == BinSource.PHYSICAL
    assert bin1.current_distance_cm == 15.5
    assert bin1.packet_id == 10


def test_physical_source_cannot_write_to_simulated_bin(
    telemetry_service: TelemetryService,
) -> None:
    with pytest.raises(SourceMismatchError):
        telemetry_service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_02",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="A7",
                packet_id=1,
                distance_cm=20.0,
            )
        )


def test_duplicate_physical_packet_rejected_and_gap_logged(
    telemetry_service: TelemetryService, caplog: pytest.LogCaptureFixture
) -> None:
    telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="BOOT1",
            packet_id=1,
            distance_cm=20.0,
        )
    )

    with pytest.raises(DuplicatePacketError):
        telemetry_service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="BOOT1",
                packet_id=1,
                distance_cm=18.0,
            )
        )

    with caplog.at_level(logging.WARNING):
        telemetry_service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_01",
                source=BinSource.PHYSICAL,
                gateway_id="GW_01",
                boot_id="BOOT1",
                packet_id=5,
                distance_cm=18.0,
            )
        )
    assert any("sequence gap" in rec.message.lower() for rec in caplog.records)
