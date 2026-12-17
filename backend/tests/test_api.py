"""FastAPI endpoint, CORS, error handling, and hardware-free startup tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.models.telemetry import BinSource, GasIndicator, TelemetryIngest


def test_health_endpoint_without_hardware(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"] == "ok"
    assert data["registered_bins"] == 5
    assert data["database"]["connected"] is True
    assert data["database"]["journal_mode"] == "wal"
    assert "bins" in data["database"]["tables"]
    assert "bin_readings" in data["database"]["tables"]
    assert data["serial_gateway"]["port_configured"] is False
    assert data["serial_gateway"]["status"] == "unconfigured_no_hardware"


def test_bins_endpoints_initial_and_after_telemetry(client: TestClient) -> None:
    resp = client.get("/api/bins")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["count"] == 5
    assert payload["physical_count"] == 1
    assert payload["simulated_count"] == 4
    assert all(b["status"] == "OFFLINE" for b in payload["bins"])

    service = client.app.state.telemetry_service
    now = datetime.now(timezone.utc)
    service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="B9",
            packet_id=42,
            received_at=now,
            distance_cm=8.7,
            mq2_raw=740,
            temperature_c=27.0,
            humidity_percent=65.0,
            rssi_dbm=-72.0,
            snr_db=None,
        )
    )
    service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_03",
            source=BinSource.SIMULATED,
            received_at=now,
            fill_percent=72.0,
            mq2_raw=680,
            gas_indicator=GasIndicator.NORMAL,
            temperature_c=27.2,
            humidity_percent=60.0,
        )
    )

    bin1_resp = client.get("/api/bins/BIN_01")
    assert bin1_resp.status_code == 200
    bin1 = bin1_resp.json()
    assert bin1["source"] == "PHYSICAL"
    assert bin1["packet_id"] == 42
    assert bin1["rssi_dbm"] == -72.0
    assert bin1["snr_db"] is None
    assert bin1["status"] == "CRITICAL"

    bin3_resp = client.get("/api/bins/BIN_03")
    assert bin3_resp.status_code == 200
    bin3 = bin3_resp.json()
    assert bin3["source"] == "SIMULATED"
    assert bin3["rssi_dbm"] is None
    assert bin3["snr_db"] is None
    assert bin3["packet_id"] is None
    assert bin3["status"] == "HIGH"


def test_physical_stale_detection(client: TestClient) -> None:
    service = client.app.state.telemetry_service
    old_time = datetime.now(timezone.utc) - timedelta(seconds=120)
    service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="B1",
            packet_id=1,
            received_at=old_time,
            distance_cm=10.0,
        )
    )

    resp = client.get("/api/bins/BIN_01")
    assert resp.status_code == 200
    data = resp.json()
    assert data["stale"] is True
    assert data["status"] == "STALE"
    assert data["eligible"] is False
    assert data["operator_review_required"] is True


def test_bin_history_pagination_and_null_preservation(client: TestClient) -> None:
    service = client.app.state.telemetry_service
    base_time = datetime(2026, 12, 18, 8, 0, 0, tzinfo=timezone.utc)
    for idx in range(3):
        service.record_telemetry(
            TelemetryIngest(
                bin_id="BIN_04",
                source=BinSource.SIMULATED,
                received_at=base_time + timedelta(seconds=idx * 5),
                fill_percent=60.0 + idx * 5,
                mq2_raw=None if idx == 2 else 650,
                temperature_c=28.0,
                humidity_percent=None,
            )
        )

    hist_resp = client.get("/api/bin-history/BIN_04?limit=2&offset=0")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert hist["bin_id"] == "BIN_04"
    assert hist["source"] == "SIMULATED"
    assert hist["total"] == 3
    assert len(hist["readings"]) == 2
    # Newest reading first (idx=2 -> fill 70.0, mq2_raw=None)
    assert hist["readings"][0]["fill_percent"] == 70.0
    assert hist["readings"][0]["mq2_raw"] is None
    assert hist["readings"][0]["humidity_percent"] is None


def test_unknown_bin_returns_404_json_error(client: TestClient) -> None:
    for path in ("/api/bins/BIN_99", "/api/bin-history/BIN_99"):
        resp = client.get(path)
        assert resp.status_code == 404
        body = resp.json()
        assert body["error"] == "bin_not_found"


def test_cors_allows_local_vite_frontend(client: TestClient) -> None:
    resp = client.options(
        "/api/bins",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
