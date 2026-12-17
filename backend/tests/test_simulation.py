"""Automated tests for virtual-bin simulation, scenarios, isolation, and API controls."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import (
    Settings,
    load_bins_config,
    load_hardware_config,
    load_scenarios_config,
)
from backend.db.database import Database
from backend.main import create_app
from backend.models.telemetry import BinSource, BinStatus, GasIndicator, TelemetryIngest
from backend.services.telemetry import TelemetryService
from backend.simulation.simulator import VirtualBinSimulator


def test_default_four_simulated_bins_and_configurable_count(tmp_path: Path) -> None:
    s_default = Settings(
        app_env="test",
        database_path=str(tmp_path / "default.db"),
        serial_port="",
    )
    with TestClient(create_app(settings_override=s_default)) as client:
        status_data = client.get("/api/simulation/status").json()
        assert status_data["virtual_bin_count"] == 4
        assert [b["bin_id"] for b in status_data["bins"]] == [
            "BIN_02",
            "BIN_03",
            "BIN_04",
            "BIN_05",
        ]

    s_six = Settings(
        app_env="test",
        database_path=str(tmp_path / "six.db"),
        serial_port="",
        simulation_bin_count=6,
    )
    with TestClient(create_app(settings_override=s_six)) as client_six:
        status_six = client_six.get("/api/simulation/status").json()
        assert status_six["virtual_bin_count"] == 6
        assert [b["bin_id"] for b in status_six["bins"]] == [
            "BIN_02",
            "BIN_03",
            "BIN_04",
            "BIN_05",
            "BIN_06",
            "BIN_07",
        ]
        bins_resp = client_six.get("/api/bins").json()
        assert bins_resp["count"] == 7
        assert bins_resp["physical_count"] == 1
        assert bins_resp["simulated_count"] == 6


def test_reproducible_seeded_simulation_and_gradual_fill(
    tmp_path: Path,
) -> None:
    def run_sequence(db_name: str, seed: int) -> list[tuple[str, float, int, float]]:
        settings = Settings(
            app_env="test",
            database_path=str(tmp_path / db_name),
            simulation_seed=seed,
        )
        db = Database(settings.database_path)
        db.init_schema()
        bins_cfg = load_bins_config(settings)
        db.seed_default_bins(bins_cfg.bins)
        service = TelemetryService(
            db=db,
            settings=settings,
            bins_config=bins_cfg,
            hardware_config=load_hardware_config(settings),
        )
        sim = VirtualBinSimulator(
            db=db,
            telemetry_service=service,
            settings=settings,
            bins_config=bins_cfg,
            scenarios_config=load_scenarios_config(settings),
        )
        sim.reset(seed=seed)
        sim.step(elapsed_sec=60.0)
        sim.step(elapsed_sec=60.0)
        snapshot = [
            (b.bin_id, b.fill_percent or 0.0, b.mq2_raw or 0, b.temperature_c or 0.0)
            for b in sim.get_status().bins
        ]
        db.close()
        return snapshot

    run_a = run_sequence("seed_a.db", 123)
    run_b = run_sequence("seed_b.db", 123)
    assert run_a == run_b
    # BIN_02 starts at 45.0% with fill_rate 1.5%/min -> after 2 mins > 48.0%
    assert run_a[0][1] > 48.0


def test_start_stop_periodic_generation_and_reset_api(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_path=str(tmp_path / "periodic.db"),
        serial_port="",
        simulation_interval_sec=0.05,
    )
    with TestClient(create_app(settings_override=settings)) as client:
        start_resp = client.post(
            "/api/simulation/start", json={"update_interval_sec": 0.05}
        )
        assert start_resp.status_code == 200
        assert start_resp.json()["running"] is True

        time.sleep(0.2)
        stop_resp = client.post("/api/simulation/stop")
        assert stop_resp.status_code == 200
        stop_data = stop_resp.json()
        assert stop_data["running"] is False
        assert stop_data["tick_count"] >= 2

        # Every emitted reading must be SIMULATED with zero fake radio fields
        hist = client.get("/api/bin-history/BIN_02").json()
        assert hist["total"] >= 2
        for reading in hist["readings"]:
            assert reading["source"] == "SIMULATED"
            assert reading["gateway_id"] is None
            assert reading["boot_id"] is None
            assert reading["packet_id"] is None
            assert reading["rssi_dbm"] is None
            assert reading["snr_db"] is None

        # Reset back to clean defaults
        reset_resp = client.post("/api/simulation/reset", json={"seed": 42})
        assert reset_resp.status_code == 200
        reset_data = reset_resp.json()
        assert reset_data["tick_count"] == 0
        bin2 = next(b for b in reset_data["bins"] if b["bin_id"] == "BIN_02")
        assert bin2["fill_percent"] == 45.0


def test_manual_patch_offline_recovery_and_collection_reset(
    client: TestClient,
) -> None:
    # Seed physical BIN_01 telemetry first
    client.app.state.telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="P1",
            packet_id=7,
            distance_cm=19.0,  # 70.0% fill (40..10 cm)
            mq2_raw=710,
            rssi_dbm=-71.0,
        )
    )

    # 1. Manual patch on BIN_02
    patch_resp = client.patch(
        "/api/simulation/bins/BIN_02",
        json={"fill_percent": 83.0, "mq2_raw": 950, "gas_indicator": "ELEVATED"},
    )
    assert patch_resp.status_code == 200
    bin2_detail = client.get("/api/bins/BIN_02").json()
    assert bin2_detail["status"] == "CRITICAL"
    assert bin2_detail["eligible"] is True
    assert bin2_detail["gas_indicator"] == "ELEVATED"

    # 2. Offline and recovery transitions on BIN_02
    offline_resp = client.patch(
        "/api/simulation/bins/BIN_02", json={"online": False}
    )
    assert offline_resp.status_code == 200
    bin2_offline = client.get("/api/bins/BIN_02").json()
    assert bin2_offline["status"] == "OFFLINE"
    assert bin2_offline["eligible"] is False

    recover_resp = client.patch(
        "/api/simulation/bins/BIN_02", json={"online": True}
    )
    assert recover_resp.status_code == 200
    bin2_recovered = client.get("/api/bins/BIN_02").json()
    assert bin2_recovered["status"] == "CRITICAL"
    assert bin2_recovered["eligible"] is True

    # 3. Collection event resets simulated fill but never fabricates BIN_01 fill
    col_sim = client.post(
        "/api/collection/events",
        json={"bin_id": "BIN_02", "notes": "Simulated collection"},
    )
    assert col_sim.status_code == 200
    assert col_sim.json()["simulated_fill_reset"] is True
    bin2_after = client.get("/api/bins/BIN_02").json()
    assert bin2_after["current_fill_percent"] == 0.0
    assert bin2_after["status"] == "LOW"
    assert bin2_after["gas_indicator"] == "NORMAL"

    col_phys = client.post(
        "/api/collection/events",
        json={"bin_id": "BIN_01", "notes": "Physical collection"},
    )
    assert col_phys.status_code == 200
    assert col_phys.json()["simulated_fill_reset"] is False
    bin1_after = client.get("/api/bins/BIN_01").json()
    assert bin1_after["current_fill_percent"] == pytest.approx(70.0)
    assert bin1_after["last_service_at"] is not None


def test_all_required_demonstration_scenarios_and_isolation(
    client: TestClient,
) -> None:
    # Seed physical BIN_01 and verify no scenario touches it
    client.app.state.telemetry_service.record_telemetry(
        TelemetryIngest(
            bin_id="BIN_01",
            source=BinSource.PHYSICAL,
            gateway_id="GW_01",
            boot_id="P2",
            packet_id=1,
            distance_cm=28.0,  # 40.0% fill (40..10 cm)
            mq2_raw=600,
            rssi_dbm=-68.0,
        )
    )

    # 1. normal_operation
    r1 = client.post("/api/simulation/scenario", json={"scenario": "normal_operation"})
    assert r1.status_code == 200
    bins1 = {b["bin_id"]: b for b in client.get("/api/bins").json()["bins"]}
    assert all(
        bins1[bid]["status"] in ("LOW", "MEDIUM")
        for bid in ("BIN_02", "BIN_03", "BIN_04", "BIN_05")
    )

    # 2. multiple_critical
    r2 = client.post("/api/simulation/scenario", json={"scenario": "multiple_critical"})
    assert r2.status_code == 200
    bins2 = {b["bin_id"]: b for b in client.get("/api/bins").json()["bins"]}
    critical_sim = [
        bid
        for bid in ("BIN_02", "BIN_03", "BIN_04", "BIN_05")
        if bins2[bid]["status"] == "CRITICAL"
    ]
    assert len(critical_sim) >= 2

    # 3. rapidly_filling_bin
    r3 = client.post(
        "/api/simulation/scenario", json={"scenario": "rapidly_filling_bin"}
    )
    assert r3.status_code == 200
    sim = client.app.state.simulator
    sim.step(elapsed_sec=90.0)  # +27% on BIN_03 (55% -> >80% CRITICAL)
    bin3 = client.get("/api/bins/BIN_03").json()
    assert bin3["status"] == "CRITICAL"

    # 4. elevated_gas_response
    r4 = client.post(
        "/api/simulation/scenario", json={"scenario": "elevated_gas_response"}
    )
    assert r4.status_code == 200
    bin4 = client.get("/api/bins/BIN_04").json()
    assert bin4["gas_indicator"] == "ELEVATED"
    assert bin4["eligible"] is True
    assert bin4["operator_review_required"] is True

    # 5. offline_bin
    r5 = client.post("/api/simulation/scenario", json={"scenario": "offline_bin"})
    assert r5.status_code == 200
    bin3_off = client.get("/api/bins/BIN_03").json()
    assert bin3_off["status"] == "OFFLINE"
    assert bin3_off["eligible"] is False

    # 6. all_bins_requiring_collection
    r6 = client.post(
        "/api/simulation/scenario",
        json={"scenario": "all_bins_requiring_collection"},
    )
    assert r6.status_code == 200
    bins6 = {b["bin_id"]: b for b in client.get("/api/bins").json()["bins"]}
    assert all(
        bins6[bid]["eligible"] is True
        for bid in ("BIN_02", "BIN_03", "BIN_04", "BIN_05")
    )

    # BIN_01 remained completely untouched throughout all scenarios
    bin1_final = client.get("/api/bins/BIN_01").json()
    assert bin1_final["source"] == "PHYSICAL"
    assert bin1_final["current_fill_percent"] == pytest.approx(40.0)
    assert bin1_final["packet_id"] == 1
    assert bin1_final["rssi_dbm"] == -68.0


def test_simulation_rejects_bin_01_and_unknown_scenario(client: TestClient) -> None:
    patch_phys = client.patch(
        "/api/simulation/bins/BIN_01", json={"fill_percent": 99.0}
    )
    assert patch_phys.status_code == 403
    assert patch_phys.json()["error"] == "source_isolation_violation"

    bad_scen = client.post(
        "/api/simulation/scenario", json={"scenario": "nonexistent_scenario"}
    )
    assert bad_scen.status_code == 404
    assert bad_scen.json()["error"] == "scenario_not_found"
