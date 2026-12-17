"""Non-blocking pyserial ingestion worker for ESP8266 LoRa gateway telemetry."""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any, Callable, Optional

import serial

from backend.config import Settings
from backend.db.database import (
    BinNotFoundError,
    Database,
    DuplicatePacketError,
    SourceMismatchError,
    from_utc_iso,
    utc_now,
)
from backend.ingestion.packet_parser import (
    PacketParseError,
    ParsedSerialLine,
    SerialLineKind,
    parse_serial_line,
)
from backend.models.records import SerialGatewayHealth
from backend.services.telemetry import TelemetryService

logger = logging.getLogger(__name__)


class SerialIngestionWorker:
    """Background daemon thread reading framed LoRa packets from ESP8266 USB serial."""

    def __init__(
        self,
        *,
        telemetry_service: TelemetryService,
        db: Database,
        settings: Settings,
        serial_factory: Optional[Callable[..., Any]] = None,
        clock: Callable[[], datetime] = utc_now,
        physical_bin_id: str = "BIN_01",
    ) -> None:
        self.telemetry_service = telemetry_service
        self.db = db
        self.settings = settings
        self._serial_factory = serial_factory or serial.Serial
        self._clock = clock
        self._physical_bin_id = physical_bin_id

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._active_serial: Any = None

        self._port = settings.serial_port.strip()
        self._port_configured = bool(self._port)
        self._gateway_id = settings.gateway_id
        self._connected = False
        self._gateway_ready = False
        self._status = self._initial_status()

        self._packets_received = 0
        self._packets_accepted = 0
        self._packets_duplicate = 0
        self._packets_malformed = 0
        self._sequence_gaps = 0
        self._missed_packets = 0
        self._reconnect_attempts = 0
        self._last_packet_at: Optional[datetime] = None
        self._last_rssi_dbm: Optional[float] = None
        self._last_snr_db: Optional[float] = None
        self._last_error: Optional[str] = None
        self._last_seq_by_boot: dict[tuple[str, str], int] = {}

    def _initial_status(self) -> str:
        if not self.settings.serial_enabled:
            return "disabled"
        if not self._port_configured:
            return "unconfigured_no_hardware"
        return "ready_not_started"

    def start(self) -> None:
        """Start the background serial worker without blocking caller."""
        if not self.settings.serial_enabled:
            logger.info("Serial ingestion disabled by configuration.")
            return
        if not self._port_configured:
            logger.info(
                "SERIAL_PORT not configured; backend starting without physical gateway."
            )
            return
        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()
        with self._lock:
            self._status = "connecting"
        self._thread = threading.Thread(
            target=self._run_loop,
            name="serial-ingestion-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "Serial ingestion worker started (port=%s, baud=%d).",
            self._port,
            self.settings.serial_baud_rate,
        )

    def stop(self, timeout_sec: float = 2.0) -> None:
        """Signal worker stop, close active serial handle, and join thread."""
        self._stop_event.set()
        with self._lock:
            ser = self._active_serial
            self._active_serial = None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_sec)
        self._thread = None
        with self._lock:
            self._connected = False
            if self.settings.serial_enabled and self._port_configured:
                self._status = "stopped"

    def process_raw_line(
        self, raw_line: str, *, now: Optional[datetime] = None
    ) -> Optional[ParsedSerialLine]:
        """Parse one gateway line, update counters, and persist valid telemetry."""
        ts = now or self._clock()
        try:
            parsed = parse_serial_line(raw_line, received_at=ts)
        except PacketParseError as exc:
            with self._lock:
                self._packets_malformed += 1
                self._last_error = str(exc)
            logger.warning("Malformed serial line skipped: %s", exc)
            return None

        if parsed.kind == SerialLineKind.IGNORED:
            return parsed

        if parsed.kind == SerialLineKind.DIAGNOSTIC:
            logger.debug("Gateway diagnostic: %s", parsed.raw_line)
            return parsed

        if parsed.kind == SerialLineKind.GATEWAY_READY:
            with self._lock:
                self._gateway_ready = True
                if parsed.gateway_id:
                    self._gateway_id = parsed.gateway_id
            logger.info("Gateway ready banner received (%s).", parsed.raw_line)
            return parsed

        # SerialLineKind.TELEMETRY
        assert parsed.ingest is not None
        ingest = parsed.ingest
        with self._lock:
            self._packets_received += 1

        try:
            self.telemetry_service.record_telemetry(ingest)
        except DuplicatePacketError as exc:
            with self._lock:
                self._packets_duplicate += 1
            logger.info("Duplicate physical packet rejected: %s", exc)
            return parsed
        except (SourceMismatchError, BinNotFoundError) as exc:
            with self._lock:
                self._packets_malformed += 1
                self._last_error = str(exc)
            logger.warning("Rejected telemetry packet: %s", exc)
            return parsed

        with self._lock:
            if ingest.boot_id is not None and ingest.packet_id is not None:
                key = (ingest.bin_id, ingest.boot_id)
                prev_seq = self._last_seq_by_boot.get(key)
                if prev_seq is not None and ingest.packet_id > prev_seq + 1:
                    gap = ingest.packet_id - prev_seq - 1
                    self._sequence_gaps += 1
                    self._missed_packets += gap
                self._last_seq_by_boot[key] = ingest.packet_id

            self._packets_accepted += 1
            self._last_packet_at = ingest.received_at
            self._last_rssi_dbm = ingest.rssi_dbm
            self._last_snr_db = ingest.snr_db
            self._last_error = None
            if ingest.gateway_id:
                self._gateway_id = ingest.gateway_id

        return parsed

    def check_physical_offline(self, *, now: Optional[datetime] = None) -> bool:
        """Mark physical bin offline when valid telemetry exceeds timeout."""
        eval_now = now or self._clock()
        timeout_sec = float(self.settings.physical_stale_timeout_sec)

        with self._lock:
            last_pkt = self._last_packet_at

        if last_pkt is None:
            try:
                row = self.db.get_bin_row(self._physical_bin_id)
                last_pkt = from_utc_iso(row["last_seen"])
            except BinNotFoundError:
                return False

        if last_pkt is None:
            return False

        elapsed = (eval_now - last_pkt).total_seconds()
        if elapsed > timeout_sec:
            changed = self.db.mark_physical_bin_offline(
                self._physical_bin_id,
                exclusion_reason=(
                    f"No valid physical telemetry for {int(elapsed)}s "
                    f"(timeout {int(timeout_sec)}s)"
                ),
            )
            if changed:
                logger.warning(
                    "Marked %s OFFLINE after %.1fs without valid telemetry.",
                    self._physical_bin_id,
                    elapsed,
                )
                self.telemetry_service.notify_change(
                    f"physical_offline:{self._physical_bin_id}", force=False
                )
            return changed
        return False

    def _close_serial(self) -> None:
        with self._lock:
            ser = self._active_serial
            self._active_serial = None
            self._connected = False
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    def _run_loop(self) -> None:
        reconnect_delay = max(0.05, float(self.settings.serial_reconnect_interval_sec))
        while not self._stop_event.is_set():
            try:
                ser = self._serial_factory(
                    port=self._port,
                    baudrate=self.settings.serial_baud_rate,
                    timeout=self.settings.serial_timeout_sec,
                )
                with self._lock:
                    self._active_serial = ser
                    self._connected = True
                    self._status = "connected"
                    self._last_error = None
                logger.info("Connected to serial gateway on %s.", self._port)
            except (serial.SerialException, OSError) as exc:
                with self._lock:
                    self._connected = False
                    self._gateway_ready = False
                    self._status = "reconnecting"
                    self._reconnect_attempts += 1
                    self._last_error = str(exc)
                logger.warning(
                    "Serial port %s unavailable (%s); retrying in %.1fs.",
                    self._port,
                    exc,
                    reconnect_delay,
                )
                self.check_physical_offline()
                self._stop_event.wait(reconnect_delay)
                continue

            try:
                while not self._stop_event.is_set():
                    raw_bytes = ser.readline()
                    if not raw_bytes:
                        self.check_physical_offline()
                        continue
                    if isinstance(raw_bytes, bytes):
                        line = raw_bytes.decode("utf-8", errors="replace")
                    else:
                        line = str(raw_bytes)
                    self.process_raw_line(line)
                    self.check_physical_offline()
            except (serial.SerialException, OSError, EOFError) as exc:
                with self._lock:
                    self._connected = False
                    self._gateway_ready = False
                    self._status = "reconnecting"
                    self._reconnect_attempts += 1
                    self._last_error = str(exc)
                logger.warning(
                    "Serial connection lost on %s (%s); reconnecting in %.1fs.",
                    self._port,
                    exc,
                    reconnect_delay,
                )
                self._close_serial()
                self.check_physical_offline()
                self._stop_event.wait(reconnect_delay)
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)
                logger.exception("Unexpected serial worker error on %s", self._port)
                self._close_serial()
                self._stop_event.wait(reconnect_delay)
            finally:
                self._close_serial()

    def get_health(self) -> SerialGatewayHealth:
        """Return thread-safe snapshot of serial worker & gateway metrics."""
        with self._lock:
            return SerialGatewayHealth(
                enabled=self.settings.serial_enabled,
                port_configured=self._port_configured,
                port=self._port or None,
                baud_rate=self.settings.serial_baud_rate,
                connected=self._connected,
                gateway_ready=self._gateway_ready,
                gateway_id=self._gateway_id,
                status=self._status,
                packets_received=self._packets_received,
                packets_accepted=self._packets_accepted,
                packets_duplicate=self._packets_duplicate,
                packets_malformed=self._packets_malformed,
                sequence_gaps=self._sequence_gaps,
                missed_packets=self._missed_packets,
                reconnect_attempts=self._reconnect_attempts,
                last_packet_at=self._last_packet_at,
                last_rssi_dbm=self._last_rssi_dbm,
                last_snr_db=self._last_snr_db,
                last_error=self._last_error,
            )
