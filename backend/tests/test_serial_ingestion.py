"""Tests for pyserial ingestion worker, parser, diagnostics, and resilience."""

from __future__ import annotations

import io
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import serial
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db.database import Database
from backend.ingestion.packet_parser import (
    PacketParseError,
    SerialLineKind,
    parse_serial_line,
)
from backend.ingestion.ports import list_available_serial_ports
from backend.ingestion.serial_diag import run_diagnostics
from backend.ingestion.serial_worker import SerialIngestionWorker
from backend.main import create_app
from backend.models.telemetry import BinSource, BinStatus
from backend.services.telemetry import TelemetryService


class MockSerialStream:
    """Scripted pyserial-compatible stream supporting lines and SerialException faults."""

    def __init__(self, items: list[bytes | Exception]) -> None:
        self._items = list(items)
        self.closed = False

    def readline(self) -> bytes:
        if self.closed or not self._items:
            time.sleep(0.01)
            return b""
        item = self._items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self) -> None:
        self.closed = True


def _telemetry_line(
    *,
    seq: int,
    boot: str = "A7",
    d_cm: float | None = 12.0,
    mq2: int | None = 740,
    temp_c: float | None = 27.0,
    rh: float | None = 65.0,
    rssi_dbm: float | None = -72.0,
    snr_db: float | None = 8.5,
) -> bytes:
    frame = {
        "gateway_id": "GW_01",
        "rssi_dbm": rssi_dbm,
        "snr_db": snr_db,
        "payload": {
            "v": 1,
            "id": "BIN_01",
            "boot": boot,
            "seq": seq,
            "d_cm": d_cm,
            "mq2": mq2,
            "temp_c": temp_c,
            "rh": rh,
        },
    }
    return f"TELEMETRY:{json.dumps(frame)}\n".encode("utf-8")


def test_list_available_serial_ports(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ports = [
        SimpleNamespace(
            device="COM4",
            description="USB-SERIAL CH340 (COM4)",
            hwid="USB VID:PID=1A86:7523",
            manufacturer="wch.cn",
            vid=0x1A86,
            pid=0x7523,
        ),
        SimpleNamespace(
            device="COM3",
            description="Silicon Labs CP210x (COM3)",
            hwid="USB VID:PID=10C4:EA60",
            manufacturer="Silicon Labs",
            vid=0x10C4,
            pid=0xEA60,
        ),
    ]
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: fake_ports)
    ports = list_available_serial_ports()
    assert [p.device for p in ports] == ["COM3", "COM4"]
    assert ports[0].description == "Silicon Labs CP210x (COM3)"


def test_parse_gateway_protocol_lines() -> None:
    ready = parse_serial_line("GATEWAY_READY gateway_id=GW_01\n")
    assert ready.kind == SerialLineKind.GATEWAY_READY
    assert ready.gateway_id == "GW_01"

    diag = parse_serial_line("[DIAG] LoRa RX initialized on 433.0 MHz\n")
    assert diag.kind == SerialLineKind.DIAGNOSTIC

    tel = parse_serial_line(_telemetry_line(seq=42, snr_db=None).decode("utf-8"))
    assert tel.kind == SerialLineKind.TELEMETRY
    assert tel.ingest is not None
    assert tel.ingest.bin_id == "BIN_01"
    assert tel.ingest.source == BinSource.PHYSICAL
    assert tel.ingest.packet_id == 42
    assert tel.ingest.rssi_dbm == -72.0
    assert tel.ingest.snr_db is None

    with pytest.raises(PacketParseError):
        parse_serial_line("TELEMETRY:{not valid json}\n")

    with pytest.raises(PacketParseError):
        parse_serial_line("GARBAGE_UNFRAMED_TEXT\n")


def test_worker_handles_malformed_duplicate_gaps_and_missing_fields(
    db: Database, telemetry_service: TelemetryService, test_settings: Settings
) -> None:
    worker = SerialIngestionWorker(
        telemetry_service=telemetry_service,
        db=db,
        settings=test_settings,
    )

    worker.process_raw_line("GATEWAY_READY gateway_id=GW_01\n")
    worker.process_raw_line("[DIAG] Waiting for LoRa packets...\n")
    worker.process_raw_line("TELEMETRY:{broken_json\n")
    worker.process_raw_line("UNEXPECTED_NOISE\n")
    worker.process_raw_line(_telemetry_line(seq=1, d_cm=12.0, mq2=700).decode("utf-8"))
    # Duplicate packet (same boot A7, seq 1) -> rejected
    worker.process_raw_line(_telemetry_line(seq=1, d_cm=20.0, mq2=700).decode("utf-8"))
    # Sequence gap (seq 1 -> seq 4, missed=2) + missing sensors -> preserved as null
    worker.process_raw_line(
        _telemetry_line(
            seq=4,
            d_cm=None,
            mq2=None,
            temp_c=None,
            rh=None,
            rssi_dbm=-79.5,
            snr_db=6.25,
        ).decode("utf-8")
    )

    health = worker.get_health()
    assert health.gateway_ready is True
    assert health.packets_received == 3
    assert health.packets_accepted == 2
    assert health.packets_duplicate == 1
    assert health.packets_malformed == 2
    assert health.sequence_gaps == 1
    assert health.missed_packets == 2
    assert health.last_rssi_dbm == -79.5
    assert health.last_snr_db == 6.25

    bin1 = telemetry_service.get_bin("BIN_01")
    assert bin1.current_distance_cm is None
    assert bin1.current_fill_percent is None
    assert bin1.current_mq2_raw is None
    assert bin1.current_temperature_c is None
    assert bin1.current_humidity_percent is None
    assert bin1.status == BinStatus.UNKNOWN


def test_worker_reconnects_after_serial_disconnection_and_persists_to_sqlite(
    db: Database, telemetry_service: TelemetryService, tmp_path: Path
) -> None:
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "reconnect.db"),
        serial_enabled=True,
        serial_port="COM_MOCK",
        serial_baud_rate=115200,
        serial_timeout_sec=0.02,
        serial_reconnect_interval_sec=0.05,
        physical_stale_timeout_sec=30,
    )

    streams = [
        MockSerialStream(
            [
                b"GATEWAY_READY gateway_id=GW_01\n",
                _telemetry_line(seq=1, d_cm=15.5),
                serial.SerialException("USB cable unplugged"),
            ]
        ),
        MockSerialStream(
            [
                b"GATEWAY_READY gateway_id=GW_01\n",
                _telemetry_line(seq=2, d_cm=10.0),
            ]
        ),
    ]
    open_calls = 0

    def mock_serial_factory(**_kwargs):
        nonlocal open_calls
        open_calls += 1
        if open_calls == 1:
            return streams[0]
        if open_calls == 2:
            raise serial.SerialException("Port busy during reconnect")
        return streams[1]

    worker = SerialIngestionWorker(
        telemetry_service=telemetry_service,
        db=db,
        settings=settings,
        serial_factory=mock_serial_factory,
    )
    worker.start()
    try:
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if worker.get_health().packets_accepted >= 2:
                break
            time.sleep(0.02)
    finally:
        worker.stop()

    health = worker.get_health()
    assert health.packets_accepted == 2
    assert health.reconnect_attempts >= 2
    history = telemetry_service.get_bin_history("BIN_01")
    assert history.total == 2
    assert [r.packet_id for r in history.readings] == [2, 1]


def test_worker_marks_physical_bin_offline_on_timeout_and_restores_online(
    db: Database, telemetry_service: TelemetryService, test_settings: Settings
) -> None:
    current_time = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)

    def fake_clock() -> datetime:
        return current_time

    worker = SerialIngestionWorker(
        telemetry_service=telemetry_service,
        db=db,
        settings=test_settings,
        clock=fake_clock,
    )

    worker.process_raw_line(_telemetry_line(seq=1, d_cm=12.0).decode("utf-8"))
    bin1_online = telemetry_service.get_bin("BIN_01", now=current_time)
    assert bin1_online.status == BinStatus.CRITICAL
    assert bin1_online.eligible is True

    # Advance past 30s stale/offline timeout without valid telemetry
    current_time = current_time + timedelta(seconds=45)
    transitioned = worker.check_physical_offline()
    assert transitioned is True
    bin1_offline = telemetry_service.get_bin("BIN_01", now=current_time)
    assert bin1_offline.status == BinStatus.OFFLINE
    assert bin1_offline.eligible is False

    # Valid telemetry returns -> restores online status
    current_time = current_time + timedelta(seconds=5)
    worker.process_raw_line(_telemetry_line(seq=2, d_cm=12.0).decode("utf-8"))
    bin1_restored = telemetry_service.get_bin("BIN_01", now=current_time)
    assert bin1_restored.status == BinStatus.CRITICAL
    assert bin1_restored.eligible is True


def test_backend_starts_non_blocking_when_configured_port_is_disconnected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_serial_open(**_kwargs):
        raise serial.SerialException("Device COM99 not found")

    monkeypatch.setattr("serial.Serial", fail_serial_open)

    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "disconnected.db"),
        serial_enabled=True,
        serial_port="COM99",
        serial_reconnect_interval_sec=0.1,
    )
    with TestClient(create_app(settings_override=settings)) as client:
        time.sleep(0.05)
        resp = client.get("/api/health")
        assert resp.status_code == 200
        gw = resp.json()["serial_gateway"]
        assert gw["enabled"] is True
        assert gw["port_configured"] is True
        assert gw["port"] == "COM99"
        assert gw["connected"] is False
        assert gw["status"] in ("connecting", "reconnecting")
        assert gw["reconnect_attempts"] >= 1


def test_standalone_serial_diag_prints_readings_and_stats() -> None:
    stream = MockSerialStream(
        [
            b"GATEWAY_READY gateway_id=GW_01\n",
            b"[DIAG] Radio OK\n",
            b"BAD_LINE\n",
            _telemetry_line(seq=10, d_cm=16.0, mq2=720, rssi_dbm=-70.0, snr_db=9.0),
            _telemetry_line(seq=10, d_cm=16.0),  # duplicate
            _telemetry_line(seq=13, d_cm=None, mq2=None),  # gap + missing
            serial.SerialException("Simulated EOF"),
        ]
    )
    buf = io.StringIO()
    stats = run_diagnostics(
        port="COM_MOCK",
        baud_rate=115200,
        timeout_sec=0.01,
        d_empty_cm=40.0,
        d_full_cm=10.0,
        serial_factory=lambda **_kw: stream,
        out=buf,
        max_reconnects=0,
    )
    output = buf.getvalue()
    assert stats.gateway_ready_events == 1
    assert stats.diagnostic_lines == 1
    assert stats.malformed_lines == 1
    assert stats.valid_packets == 2
    assert stats.duplicate_packets == 1
    assert stats.sequence_gaps == 1
    assert stats.missed_packets == 2
    assert stats.reception_rate_percent == 50.0
    assert "fill%=80.0" in output
    assert "Serial Reception Summary" in output


def test_firmware_emitted_frames_match_full_pipeline(
    db: Database, telemetry_service: TelemetryService, test_settings: Settings
) -> None:
    """Verify literal serial frames emitted by esp8266_gateway.ino & esp32_bin.ino."""
    worker = SerialIngestionWorker(
        telemetry_service=telemetry_service,
        db=db,
        settings=test_settings,
    )

    worker.process_raw_line("[DIAG] Initializing ESP8266 LoRa Gateway...\n")
    worker.process_raw_line(
        "[DIAG] LoRa Ra-02 RX ready at 433.92 MHz (SF7, BW125k, CR4/5, CRC=ON).\n"
    )
    worker.process_raw_line("GATEWAY_READY gateway_id=GW_01\n")

    # Exact frame format emitted by esp8266_gateway.ino forwarding esp32_bin.ino json_v1
    worker.process_raw_line(
        'TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-72,"snr_db":8.50,'
        '"payload":{"v":1,"id":"BIN_01","boot":"A7F2","seq":1,'
        '"d_cm":25.0,"mq2":740,"temp_c":27.0,"rh":65.0}}\n'
    )
    bin1 = telemetry_service.get_bin("BIN_01")
    assert bin1.source == BinSource.PHYSICAL
    assert bin1.current_distance_cm == 25.0
    assert bin1.current_fill_percent == pytest.approx(50.0)
    assert bin1.status == BinStatus.MEDIUM
    assert bin1.current_mq2_raw == 740
    assert bin1.current_temperature_c == 27.0
    assert bin1.current_humidity_percent == 65.0
    assert bin1.rssi_dbm == -72.0
    assert bin1.snr_db == 8.5
    assert bin1.boot_id == "A7F2"
    assert bin1.packet_id == 1

    # Firmware invalid-sensor frame using JSON null (no fabricated zeros)
    worker.process_raw_line(
        'TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-81,"snr_db":null,'
        '"payload":{"v":1,"id":"BIN_01","boot":"A7F2","seq":2,'
        '"d_cm":null,"mq2":812,"temp_c":null,"rh":null}}\n'
    )
    bin1_null = telemetry_service.get_bin("BIN_01")
    assert bin1_null.current_distance_cm is None
    assert bin1_null.current_fill_percent is None
    assert bin1_null.current_mq2_raw == 812
    assert bin1_null.current_temperature_c is None
    assert bin1_null.current_humidity_percent is None
    assert bin1_null.snr_db is None
    assert bin1_null.status == BinStatus.UNKNOWN
