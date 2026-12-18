"""SQLite DDL definitions and WAL pragma setup (PRD Section 15)."""

from __future__ import annotations

import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bins (
    bin_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('PHYSICAL', 'SIMULATED')),
    location_x REAL NOT NULL,
    location_y REAL NOT NULL,
    d_empty_cm REAL,
    d_full_cm REAL,
    current_distance_cm REAL,
    current_fill_percent REAL CHECK (
        current_fill_percent IS NULL
        OR (current_fill_percent >= 0.0 AND current_fill_percent <= 100.0)
    ),
    current_temperature_c REAL,
    current_humidity_percent REAL CHECK (
        current_humidity_percent IS NULL
        OR (current_humidity_percent >= 0.0 AND current_humidity_percent <= 100.0)
    ),
    current_mq2_raw INTEGER CHECK (current_mq2_raw IS NULL OR current_mq2_raw >= 0),
    gas_indicator TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (gas_indicator IN ('NORMAL', 'ELEVATED', 'UNKNOWN')),
    status TEXT NOT NULL DEFAULT 'OFFLINE'
        CHECK (status IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'OFFLINE', 'STALE', 'UNKNOWN')),
    priority REAL NOT NULL DEFAULT 0.0 CHECK (priority >= 0.0 AND priority <= 1.0),
    sensor_attraction REAL NOT NULL DEFAULT 0.0 CHECK (sensor_attraction >= 0.0 AND sensor_attraction <= 1.0),
    eligible INTEGER NOT NULL DEFAULT 0 CHECK (eligible IN (0, 1)),
    exclusion_reason TEXT,
    operator_review_required INTEGER NOT NULL DEFAULT 1 CHECK (operator_review_required IN (0, 1)),
    is_online INTEGER NOT NULL DEFAULT 1 CHECK (is_online IN (0, 1)),
    validity_json TEXT NOT NULL DEFAULT '{"distance":false,"fill":false,"mq2":false,"temperature":false,"humidity":false}',
    last_seen TEXT,
    last_service_at TEXT,
    gateway_id TEXT,
    boot_id TEXT,
    packet_id INTEGER,
    rssi_dbm REAL,
    snr_db REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bin_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bin_id TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('PHYSICAL', 'SIMULATED')),
    received_at TEXT NOT NULL,
    distance_cm REAL CHECK (distance_cm IS NULL OR distance_cm >= 0.0),
    fill_percent REAL CHECK (
        fill_percent IS NULL OR (fill_percent >= 0.0 AND fill_percent <= 100.0)
    ),
    mq2_raw INTEGER CHECK (mq2_raw IS NULL OR mq2_raw >= 0),
    temperature_c REAL,
    humidity_percent REAL CHECK (
        humidity_percent IS NULL
        OR (humidity_percent >= 0.0 AND humidity_percent <= 100.0)
    ),
    gas_indicator TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (gas_indicator IN ('NORMAL', 'ELEVATED', 'UNKNOWN')),
    validity_json TEXT NOT NULL,
    gateway_id TEXT,
    boot_id TEXT,
    packet_id INTEGER CHECK (packet_id IS NULL OR packet_id >= 0),
    rssi_dbm REAL,
    snr_db REAL,
    FOREIGN KEY (bin_id) REFERENCES bins (bin_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS route_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    eligible_bins_json TEXT NOT NULL,
    state_json TEXT NOT NULL,
    distance_matrix_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS routes (
    route_id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    algorithm TEXT NOT NULL
        CHECK (algorithm IN ('FIXED_ORDER', 'NEAREST_NEIGHBOR', 'ACO', 'SD_ACO', 'ALL_BIN_FIXED', 'EXACT_OPTIMAL')),
    route_json TEXT NOT NULL,
    distance REAL NOT NULL CHECK (distance >= 0.0),
    distance_basis TEXT NOT NULL DEFAULT 'SIMULATED_GRAPH',
    estimated_time REAL NOT NULL CHECK (estimated_time >= 0.0),
    urgency_delay_score REAL NOT NULL CHECK (urgency_delay_score >= 0.0),
    objective_cost REAL NOT NULL CHECK (objective_cost >= 0.0),
    computation_ms REAL NOT NULL CHECK (computation_ms >= 0.0),
    parameter_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (snapshot_id) REFERENCES route_snapshots (snapshot_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS collection_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bin_id TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('PHYSICAL', 'SIMULATED')),
    route_id INTEGER,
    collected_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY (bin_id) REFERENCES bins (bin_id) ON DELETE RESTRICT,
    FOREIGN KEY (route_id) REFERENCES routes (route_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS gas_baselines (
    bin_id TEXT PRIMARY KEY,
    sensor_type TEXT NOT NULL,
    baseline_raw REAL NOT NULL CHECK (baseline_raw > 0.0),
    sample_count INTEGER NOT NULL DEFAULT 1 CHECK (sample_count >= 1),
    elevated_relative_ratio REAL NOT NULL DEFAULT 1.5 CHECK (elevated_relative_ratio > 1.0),
    established_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY (bin_id) REFERENCES bins (bin_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bins_source_status
    ON bins (source, status);

CREATE INDEX IF NOT EXISTS idx_bin_readings_bin_received
    ON bin_readings (bin_id, received_at DESC, reading_id DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bin_readings_physical_packet
    ON bin_readings (bin_id, boot_id, packet_id)
    WHERE source = 'PHYSICAL' AND boot_id IS NOT NULL AND packet_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_route_snapshots_created
    ON route_snapshots (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_routes_snapshot_created
    ON routes (snapshot_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_collection_events_bin_time
    ON collection_events (bin_id, collected_at DESC);
"""


def apply_pragmas(conn: sqlite3.Connection) -> None:
    """Apply SQLite durability, foreign-key, and WAL concurrency settings."""
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
