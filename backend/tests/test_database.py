"""Database layer tests: WAL mode, schema, seeding, UTC timestamps, and CRUD."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from backend.config import load_bins_config
from backend.db.database import Database, from_utc_iso, to_utc_iso
from backend.models.telemetry import BinSource, GasIndicator, NormalizedObservation, SensorValidity
from backend.models.telemetry import BinStatus


def test_sqlite_wal_mode_and_schema(db: Database) -> None:
    assert db.get_journal_mode() == "wal"

    tables = db.list_tables()
    assert tables == [
        "bin_readings",
        "bins",
        "collection_events",
        "gas_baselines",
        "route_snapshots",
        "routes",
    ]

    indexes = db.list_indexes()
    assert "idx_bin_readings_bin_received" in indexes
    assert "uq_bin_readings_physical_packet" in indexes
    assert "idx_routes_snapshot_created" in indexes
    assert "idx_collection_events_bin_time" in indexes


def test_default_five_bins_seeded_idempotently(
    db: Database, test_settings
) -> None:
    rows = db.list_bin_rows()
    assert len(rows) == 5
    by_id = {row["bin_id"]: row["source"] for row in rows}
    assert by_id == {
        "BIN_01": "PHYSICAL",
        "BIN_02": "SIMULATED",
        "BIN_03": "SIMULATED",
        "BIN_04": "SIMULATED",
        "BIN_05": "SIMULATED",
    }

    # Re-seeding must not overwrite existing telemetry or duplicate bins
    obs = NormalizedObservation(
        bin_id="BIN_02",
        source=BinSource.SIMULATED,
        fill_percent=55.0,
        gas_indicator=GasIndicator.NORMAL,
        validity=SensorValidity(fill=True),
    )
    db.record_observation(
        obs,
        status=BinStatus.MEDIUM,
        priority=0.44,
        eligible=False,
        exclusion_reason="below threshold",
        operator_review_required=False,
    )

    bins_cfg = load_bins_config(test_settings)
    db.seed_default_bins(bins_cfg.bins)

    rows_after = db.list_bin_rows()
    assert len(rows_after) == 5
    bin2 = db.get_bin_row("BIN_02")
    assert bin2["current_fill_percent"] == 55.0


def test_route_snapshot_route_and_collection_event_persistence(db: Database) -> None:
    now = datetime(2026, 12, 18, 9, 0, 0, tzinfo=timezone.utc)
    db.save_route_snapshot(
        snapshot_id="snap-1",
        eligible_bins=["BIN_01", "BIN_03"],
        state_payload={"BIN_01": {"fill": 78.0}, "BIN_03": {"fill": 82.0}},
        created_at=now,
    )
    snap = db.get_route_snapshot("snap-1")
    assert snap is not None
    assert snap["created_at"] == "2026-12-18T09:00:00Z"

    route_id = db.save_route(
        snapshot_id="snap-1",
        algorithm="ACO",
        route=["DEPOT", "BIN_03", "BIN_01", "DEPOT"],
        distance=6.8,
        distance_basis="SIMULATED_GRAPH",
        estimated_time=22.7,
        urgency_delay_score=0.41,
        objective_cost=0.84,
        computation_ms=14.2,
        parameters={"ants": 20, "iterations": 50},
        created_at=now,
    )
    latest = db.get_latest_route(algorithm="ACO")
    assert latest is not None
    assert latest["route_id"] == route_id
    assert latest["distance"] == 6.8

    event_id = db.save_collection_event(
        bin_id="BIN_01",
        route_id=route_id,
        notes="Confirmed physical bin emptied",
        collected_at=now,
    )
    events = db.list_collection_events("BIN_01")
    assert len(events) == 1
    assert events[0]["event_id"] == event_id
    assert events[0]["source"] == "PHYSICAL"
    assert events[0]["collected_at"] == "2026-12-18T09:00:00Z"

    bin1 = db.get_bin_row("BIN_01")
    assert bin1["last_service_at"] == "2026-12-18T09:00:00Z"


def test_foreign_key_constraint_enforced(db: Database) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        with db.connection() as conn:
            conn.execute(
                """
                INSERT INTO bin_readings (
                    bin_id, source, received_at, gas_indicator, validity_json
                ) VALUES ('BIN_999', 'SIMULATED', ?, 'UNKNOWN', '{}');
                """,
                (to_utc_iso(datetime.now(timezone.utc)),),
            )


def test_utc_timestamp_roundtrip() -> None:
    dt = datetime(2026, 12, 18, 14, 30, 15, tzinfo=timezone.utc)
    iso = to_utc_iso(dt)
    assert iso.endswith("Z")
    parsed = from_utc_iso(iso)
    assert parsed == dt
    assert parsed is not None and parsed.tzinfo == timezone.utc
