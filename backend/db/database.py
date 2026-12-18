"""SQLite persistence repository with WAL mode, UTC timestamps, and isolation guards."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from backend.config import BinConfigEntry
from backend.db.schema import SCHEMA_SQL, apply_pragmas
from backend.models.telemetry import (
    BinSource,
    BinStatus,
    GasIndicator,
    NormalizedObservation,
    SensorValidity,
)


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_utc_iso(dt: datetime) -> str:
    """Format datetime as canonical UTC ISO-8601 string with Z suffix."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def from_utc_iso(value: Optional[str]) -> Optional[datetime]:
    """Parse UTC ISO-8601 string into timezone-aware UTC datetime."""
    if value is None:
        return None
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DuplicatePacketError(Exception):
    """Raised when a physical packet (bin_id, boot_id, packet_id) already exists."""


class SourceMismatchError(Exception):
    """Raised when telemetry source conflicts with the registered bin source."""


class BinNotFoundError(Exception):
    """Raised when a requested bin_id is not registered."""


class Database:
    """Thread-safe SQLite database access layer for the smart waste backend."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # Keep a persistent connection for :memory: databases in tests;
        # for file-backed DBs, open connections with WAL pragmas.
        self._memory_conn: Optional[sqlite3.Connection] = None
        if self.db_path == ":memory:":
            self._memory_conn = self._create_connection()

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        apply_pragmas(conn)
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection inside a synchronized transaction."""
        with self._lock:
            if self._memory_conn is not None:
                conn = self._memory_conn
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            else:
                conn = self._create_connection()
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()

    def close(self) -> None:
        """Close persistent in-memory connection if open."""
        with self._lock:
            if self._memory_conn is not None:
                self._memory_conn.close()
                self._memory_conn = None

    def init_schema(self) -> None:
        """Create tables and indexes if they do not exist."""
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)
            # Lightweight forward-compatibility check for existing local DB files
            cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(bins);").fetchall()
            }
            if "is_online" not in cols:
                conn.execute(
                    "ALTER TABLE bins ADD COLUMN is_online INTEGER NOT NULL DEFAULT 1 CHECK (is_online IN (0, 1));"
                )
            if "sensor_attraction" not in cols:
                conn.execute(
                    "ALTER TABLE bins ADD COLUMN sensor_attraction REAL NOT NULL DEFAULT 0.0 CHECK (sensor_attraction >= 0.0 AND sensor_attraction <= 1.0);"
                )
            # Ensure routes CHECK constraint includes SD_ACO if migrating an existing DB
            routes_sql_row = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='routes';"
            ).fetchone()
            if routes_sql_row and "'SD_ACO'" not in str(routes_sql_row["sql"]):
                conn.execute("PRAGMA foreign_keys=OFF;")
                conn.executescript(
                    """
                    CREATE TABLE routes_migrated (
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
                    INSERT INTO routes_migrated SELECT * FROM routes;
                    DROP TABLE routes;
                    ALTER TABLE routes_migrated RENAME TO routes;
                    CREATE INDEX IF NOT EXISTS idx_routes_snapshot_created ON routes (snapshot_id, created_at DESC);
                    """
                )
                conn.execute("PRAGMA foreign_keys=ON;")

    def get_journal_mode(self) -> str:
        """Return active SQLite journal_mode (expected 'wal' for file DBs)."""
        with self.connection() as conn:
            row = conn.execute("PRAGMA journal_mode;").fetchone()
            return str(row[0]).lower() if row else "unknown"

    def list_tables(self) -> list[str]:
        """Return sorted table names present in the SQLite database."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
            return [str(r["name"]) for r in rows]

    def list_indexes(self) -> list[str]:
        """Return sorted custom index names present in the SQLite database."""
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
            return [str(r["name"]) for r in rows]

    def seed_default_bins(self, entries: list[BinConfigEntry]) -> None:
        """Register configured bins idempotently without overwriting telemetry."""
        now_iso = to_utc_iso(utc_now())
        with self.connection() as conn:
            for entry in entries:
                existing = conn.execute(
                    "SELECT bin_id, source FROM bins WHERE bin_id = ?;",
                    (entry.bin_id,),
                ).fetchone()
                if existing is not None:
                    if existing["source"] != entry.source:
                        raise SourceMismatchError(
                            f"Registered bin '{entry.bin_id}' has source '{existing['source']}', "
                            f"cannot change to '{entry.source}'."
                        )
                    conn.execute(
                        """
                        UPDATE bins
                        SET label = ?, location_x = ?, location_y = ?,
                            d_empty_cm = ?, d_full_cm = ?, updated_at = ?
                        WHERE bin_id = ? AND source = ?;
                        """,
                        (
                            entry.label,
                            entry.location_x,
                            entry.location_y,
                            entry.d_empty_cm,
                            entry.d_full_cm,
                            now_iso,
                            entry.bin_id,
                            entry.source,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO bins (
                            bin_id, label, source, location_x, location_y,
                            d_empty_cm, d_full_cm, status, priority, eligible,
                            operator_review_required, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            entry.bin_id,
                            entry.label,
                            entry.source,
                            entry.location_x,
                            entry.location_y,
                            entry.d_empty_cm,
                            entry.d_full_cm,
                            BinStatus.OFFLINE.value,
                            0.0,
                            0,
                            1,
                            now_iso,
                            now_iso,
                        ),
                    )

    def get_bin_row(self, bin_id: str) -> sqlite3.Row:
        """Fetch raw bin row or raise BinNotFoundError."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM bins WHERE bin_id = ?;", (bin_id,)
            ).fetchone()
            if row is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")
            return row

    def list_bin_rows(self) -> list[sqlite3.Row]:
        """List all registered bins ordered by bin_id."""
        with self.connection() as conn:
            return conn.execute(
                "SELECT * FROM bins ORDER BY bin_id ASC;"
            ).fetchall()

    def get_latest_physical_packet_id(
        self, bin_id: str, boot_id: str
    ) -> Optional[int]:
        """Return highest recorded packet_id for a physical bin boot session."""
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT MAX(packet_id) AS max_packet_id
                FROM bin_readings
                WHERE bin_id = ? AND source = 'PHYSICAL' AND boot_id = ?;
                """,
                (bin_id, boot_id),
            ).fetchone()
            if row is None or row["max_packet_id"] is None:
                return None
            return int(row["max_packet_id"])

    def record_observation(
        self,
        obs: NormalizedObservation,
        *,
        status: BinStatus,
        priority: float,
        sensor_attraction: float = 0.0,
        eligible: bool,
        exclusion_reason: Optional[str],
        operator_review_required: bool,
    ) -> int:
        """Atomically persist a reading and update the bin's current state."""
        received_iso = to_utc_iso(obs.received_at)
        now_iso = to_utc_iso(utc_now())
        validity_json = obs.validity.model_dump_json()

        with self.connection() as conn:
            bin_row = conn.execute(
                "SELECT bin_id, source FROM bins WHERE bin_id = ?;",
                (obs.bin_id,),
            ).fetchone()
            if bin_row is None:
                raise BinNotFoundError(f"Bin '{obs.bin_id}' is not registered.")

            if bin_row["source"] != obs.source.value:
                raise SourceMismatchError(
                    f"Source isolation violation: bin '{obs.bin_id}' expects "
                    f"source '{bin_row['source']}', got '{obs.source.value}'."
                )

            if obs.source == BinSource.SIMULATED and obs.bin_id == "BIN_01":
                raise SourceMismatchError(
                    "Simulated observations must never target BIN_01."
                )

            try:
                cursor = conn.execute(
                    """
                    INSERT INTO bin_readings (
                        bin_id, source, received_at, distance_cm, fill_percent,
                        mq2_raw, temperature_c, humidity_percent, gas_indicator,
                        validity_json, gateway_id, boot_id, packet_id, rssi_dbm, snr_db
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        obs.bin_id,
                        obs.source.value,
                        received_iso,
                        obs.distance_cm,
                        obs.fill_percent,
                        obs.mq2_raw,
                        obs.temperature_c,
                        obs.humidity_percent,
                        obs.gas_indicator.value,
                        validity_json,
                        obs.gateway_id,
                        obs.boot_id,
                        obs.packet_id,
                        obs.rssi_dbm,
                        obs.snr_db,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                if "uq_bin_readings_physical_packet" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicatePacketError(
                        f"Duplicate physical packet for {obs.bin_id} "
                        f"(boot_id={obs.boot_id}, packet_id={obs.packet_id})."
                    ) from exc
                raise

            reading_id = int(cursor.lastrowid)

            # Enforce matching source in WHERE clause as defense-in-depth.
            updated = conn.execute(
                """
                UPDATE bins
                SET current_distance_cm = ?,
                    current_fill_percent = ?,
                    current_temperature_c = ?,
                    current_humidity_percent = ?,
                    current_mq2_raw = ?,
                    gas_indicator = ?,
                    status = ?,
                    priority = ?,
                    sensor_attraction = ?,
                    eligible = ?,
                    exclusion_reason = ?,
                    operator_review_required = ?,
                    validity_json = ?,
                    is_online = 1,
                    last_seen = ?,
                    gateway_id = ?,
                    boot_id = ?,
                    packet_id = ?,
                    rssi_dbm = ?,
                    snr_db = ?,
                    updated_at = ?
                WHERE bin_id = ? AND source = ?;
                """,
                (
                    obs.distance_cm,
                    obs.fill_percent,
                    obs.temperature_c,
                    obs.humidity_percent,
                    obs.mq2_raw,
                    obs.gas_indicator.value,
                    status.value,
                    priority,
                    sensor_attraction,
                    1 if eligible else 0,
                    exclusion_reason,
                    1 if operator_review_required else 0,
                    validity_json,
                    received_iso,
                    obs.gateway_id,
                    obs.boot_id,
                    obs.packet_id,
                    obs.rssi_dbm,
                    obs.snr_db,
                    now_iso,
                    obs.bin_id,
                    obs.source.value,
                ),
            )
            if updated.rowcount != 1:
                raise SourceMismatchError(
                    f"Failed source-guarded update for bin '{obs.bin_id}'."
                )
            return reading_id

    def set_bin_online_status(
        self,
        bin_id: str,
        *,
        is_online: bool,
        exclusion_reason: Optional[str] = None,
    ) -> None:
        """Toggle online status for a SIMULATED bin without fabricating telemetry."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT bin_id, source FROM bins WHERE bin_id = ?;",
                (bin_id,),
            ).fetchone()
            if row is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")
            if row["source"] != BinSource.SIMULATED.value:
                raise SourceMismatchError(
                    f"Cannot simulate offline/recovery state on physical bin '{bin_id}'."
                )
            conn.execute(
                """
                UPDATE bins
                SET is_online = ?,
                    status = CASE WHEN ? = 0 THEN 'OFFLINE' ELSE status END,
                    priority = CASE WHEN ? = 0 THEN 0.0 ELSE priority END,
                    sensor_attraction = CASE WHEN ? = 0 THEN 0.0 ELSE sensor_attraction END,
                    eligible = CASE WHEN ? = 0 THEN 0 ELSE eligible END,
                    operator_review_required = CASE WHEN ? = 0 THEN 1 ELSE operator_review_required END,
                    exclusion_reason = CASE WHEN ? = 0 THEN ? ELSE exclusion_reason END,
                    updated_at = ?
                WHERE bin_id = ? AND source = 'SIMULATED';
                """,
                (
                    1 if is_online else 0,
                    1 if is_online else 0,
                    1 if is_online else 0,
                    1 if is_online else 0,
                    1 if is_online else 0,
                    1 if is_online else 0,
                    1 if is_online else 0,
                    exclusion_reason or "Simulated bin set offline",
                    to_utc_iso(utc_now()),
                    bin_id,
                ),
            )

    def mark_physical_bin_offline(
        self,
        bin_id: str,
        *,
        exclusion_reason: str = "Physical telemetry timeout (offline)",
    ) -> bool:
        """Mark a PHYSICAL bin offline after exceeding telemetry timeout."""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT bin_id, source, is_online FROM bins WHERE bin_id = ?;",
                (bin_id,),
            ).fetchone()
            if row is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")
            if row["source"] != BinSource.PHYSICAL.value:
                raise SourceMismatchError(
                    f"Bin '{bin_id}' is not a PHYSICAL bin."
                )
            if int(row["is_online"]) == 0:
                return False
            conn.execute(
                """
                UPDATE bins
                SET is_online = 0,
                    status = 'OFFLINE',
                    priority = 0.0,
                    sensor_attraction = 0.0,
                    eligible = 0,
                    operator_review_required = 1,
                    exclusion_reason = ?,
                    updated_at = ?
                WHERE bin_id = ? AND source = 'PHYSICAL';
                """,
                (exclusion_reason, to_utc_iso(utc_now()), bin_id),
            )
            return True

    def get_bin_history(
        self, bin_id: str, *, limit: int = 100, offset: int = 0
    ) -> tuple[list[sqlite3.Row], int]:
        """Return paginated bin_readings ordered newest-first plus total count."""
        with self.connection() as conn:
            exists = conn.execute(
                "SELECT 1 FROM bins WHERE bin_id = ?;", (bin_id,)
            ).fetchone()
            if exists is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")

            total_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM bin_readings WHERE bin_id = ?;",
                (bin_id,),
            ).fetchone()
            total = int(total_row["cnt"]) if total_row else 0

            rows = conn.execute(
                """
                SELECT *
                FROM bin_readings
                WHERE bin_id = ?
                ORDER BY received_at DESC, reading_id DESC
                LIMIT ? OFFSET ?;
                """,
                (bin_id, limit, offset),
            ).fetchall()
            return rows, total

    def save_route_snapshot(
        self,
        *,
        snapshot_id: str,
        eligible_bins: list[str],
        state_payload: dict,
        distance_matrix_version: str = "v1",
        created_at: Optional[datetime] = None,
    ) -> None:
        """Persist a route snapshot for reproducible algorithm comparison."""
        created_iso = to_utc_iso(created_at or utc_now())
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO route_snapshots (
                    snapshot_id, created_at, eligible_bins_json,
                    state_json, distance_matrix_version
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (
                    snapshot_id,
                    created_iso,
                    json.dumps(eligible_bins),
                    json.dumps(state_payload),
                    distance_matrix_version,
                ),
            )

    def get_route_snapshot(self, snapshot_id: str) -> Optional[sqlite3.Row]:
        """Fetch route snapshot by ID."""
        with self.connection() as conn:
            return conn.execute(
                "SELECT * FROM route_snapshots WHERE snapshot_id = ?;",
                (snapshot_id,),
            ).fetchone()

    def save_route(
        self,
        *,
        snapshot_id: str,
        algorithm: str,
        route: list[str],
        distance: float,
        distance_basis: str,
        estimated_time: float,
        urgency_delay_score: float,
        objective_cost: float,
        computation_ms: float,
        parameters: Optional[dict] = None,
        created_at: Optional[datetime] = None,
    ) -> int:
        """Persist a computed route linked to a snapshot."""
        created_iso = to_utc_iso(created_at or utc_now())
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO routes (
                    snapshot_id, created_at, algorithm, route_json,
                    distance, distance_basis, estimated_time,
                    urgency_delay_score, objective_cost, computation_ms,
                    parameter_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    snapshot_id,
                    created_iso,
                    algorithm,
                    json.dumps(route),
                    distance,
                    distance_basis,
                    estimated_time,
                    urgency_delay_score,
                    objective_cost,
                    computation_ms,
                    json.dumps(parameters or {}),
                ),
            )
            return int(cursor.lastrowid)

    def get_latest_route(
        self, algorithm: Optional[str] = None
    ) -> Optional[sqlite3.Row]:
        """Return most recent persisted route (optionally filtered by algorithm)."""
        with self.connection() as conn:
            if algorithm is not None:
                return conn.execute(
                    """
                    SELECT * FROM routes
                    WHERE algorithm = ?
                    ORDER BY created_at DESC, route_id DESC
                    LIMIT 1;
                    """,
                    (algorithm,),
                ).fetchone()
            return conn.execute(
                """
                SELECT * FROM routes
                ORDER BY created_at DESC, route_id DESC
                LIMIT 1;
                """
            ).fetchone()

    def save_collection_event(
        self,
        *,
        bin_id: str,
        route_id: Optional[int] = None,
        notes: Optional[str] = None,
        collected_at: Optional[datetime] = None,
    ) -> int:
        """Record an operator-confirmed collection event and update last_service_at."""
        collected_iso = to_utc_iso(collected_at or utc_now())
        with self.connection() as conn:
            bin_row = conn.execute(
                "SELECT bin_id, source FROM bins WHERE bin_id = ?;",
                (bin_id,),
            ).fetchone()
            if bin_row is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")

            cursor = conn.execute(
                """
                INSERT INTO collection_events (
                    bin_id, source, route_id, collected_at, notes
                ) VALUES (?, ?, ?, ?, ?);
                """,
                (
                    bin_id,
                    bin_row["source"],
                    route_id,
                    collected_iso,
                    notes,
                ),
            )
            conn.execute(
                """
                UPDATE bins
                SET last_service_at = ?, updated_at = ?
                WHERE bin_id = ?;
                """,
                (collected_iso, to_utc_iso(utc_now()), bin_id),
            )
            return int(cursor.lastrowid)

    def list_collection_events(self, bin_id: str) -> list[sqlite3.Row]:
        """Return collection events for a bin newest-first."""
        with self.connection() as conn:
            return conn.execute(
                """
                SELECT * FROM collection_events
                WHERE bin_id = ?
                ORDER BY collected_at DESC, event_id DESC;
                """,
                (bin_id,),
            ).fetchall()

    def get_gas_baseline(self, bin_id: str) -> Optional[sqlite3.Row]:
        """Return persisted gas baseline record for a bin if configured."""
        with self.connection() as conn:
            return conn.execute(
                "SELECT * FROM gas_baselines WHERE bin_id = ?;",
                (bin_id,),
            ).fetchone()

    def upsert_gas_baseline(
        self,
        *,
        bin_id: str,
        sensor_type: str,
        baseline_raw: float,
        sample_count: int,
        elevated_relative_ratio: float,
        notes: Optional[str] = None,
        established_at: Optional[datetime] = None,
    ) -> sqlite3.Row:
        """Persist or update gas baseline across backend restarts."""
        ts_iso = to_utc_iso(established_at or utc_now())
        with self.connection() as conn:
            exists = conn.execute(
                "SELECT 1 FROM bins WHERE bin_id = ?;", (bin_id,)
            ).fetchone()
            if exists is None:
                raise BinNotFoundError(f"Bin '{bin_id}' is not registered.")

            conn.execute(
                """
                INSERT INTO gas_baselines (
                    bin_id, sensor_type, baseline_raw, sample_count,
                    elevated_relative_ratio, established_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(bin_id) DO UPDATE SET
                    sensor_type = excluded.sensor_type,
                    baseline_raw = excluded.baseline_raw,
                    sample_count = excluded.sample_count,
                    elevated_relative_ratio = excluded.elevated_relative_ratio,
                    established_at = excluded.established_at,
                    notes = excluded.notes;
                """,
                (
                    bin_id,
                    sensor_type,
                    baseline_raw,
                    sample_count,
                    elevated_relative_ratio,
                    ts_iso,
                    notes,
                ),
            )
            row = conn.execute(
                "SELECT * FROM gas_baselines WHERE bin_id = ?;", (bin_id,)
            ).fetchone()
            assert row is not None
            return row

    def delete_gas_baseline(self, bin_id: str) -> bool:
        """Remove persisted gas baseline for a bin."""
        with self.connection() as conn:
            cur = conn.execute(
                "DELETE FROM gas_baselines WHERE bin_id = ?;", (bin_id,)
            )
            return cur.rowcount > 0

    def get_recent_valid_gas_readings(
        self, bin_id: str, *, limit: int = 10
    ) -> list[int]:
        """Fetch recent valid non-null raw gas ADC readings newest-first."""
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT mq2_raw
                FROM bin_readings
                WHERE bin_id = ? AND mq2_raw IS NOT NULL
                ORDER BY received_at DESC, reading_id DESC
                LIMIT ?;
                """,
                (bin_id, limit),
            ).fetchall()
            return [int(r["mq2_raw"]) for r in rows]

    def update_bin_gas_classification(
        self,
        *,
        bin_id: str,
        gas_indicator: GasIndicator,
        status: BinStatus,
        priority: float,
        sensor_attraction: float = 0.0,
        eligible: bool,
        exclusion_reason: Optional[str],
        operator_review_required: bool,
    ) -> None:
        """Reclassify current bin gas & priority state after baseline update."""
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE bins
                SET gas_indicator = ?,
                    status = ?,
                    priority = ?,
                    sensor_attraction = ?,
                    eligible = ?,
                    exclusion_reason = ?,
                    operator_review_required = ?,
                    updated_at = ?
                WHERE bin_id = ?;
                """,
                (
                    gas_indicator.value,
                    status.value,
                    priority,
                    sensor_attraction,
                    1 if eligible else 0,
                    exclusion_reason,
                    1 if operator_review_required else 0,
                    to_utc_iso(utc_now()),
                    bin_id,
                ),
            )


def parse_validity_json(raw: str) -> SensorValidity:
    """Deserialize validity_json safely."""
    return SensorValidity.model_validate_json(raw)


def parse_gas_indicator(raw: str) -> GasIndicator:
    """Deserialize gas_indicator safely."""
    return GasIndicator(raw)
