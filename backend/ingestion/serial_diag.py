"""Standalone USB serial diagnostic tool for ESP8266 LoRa gateway (PRD Section 18.1)."""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, TextIO

import serial

from backend.config import get_settings, load_bins_config, load_hardware_config
from backend.db.database import to_utc_iso, utc_now
from backend.ingestion.packet_parser import (
    PacketParseError,
    SerialLineKind,
    parse_serial_line,
)
from backend.ingestion.ports import list_available_serial_ports


@dataclass
class DiagnosticStats:
    """Packet reception and link-quality statistics tracked during diagnostics."""

    total_lines: int = 0
    gateway_ready_events: int = 0
    diagnostic_lines: int = 0
    valid_packets: int = 0
    duplicate_packets: int = 0
    malformed_lines: int = 0
    sequence_gaps: int = 0
    missed_packets: int = 0
    disconnections: int = 0

    @property
    def reception_rate_percent(self) -> Optional[float]:
        """Observed packet reception ratio when valid packets and gaps are known."""
        expected = self.valid_packets + self.missed_packets
        if expected <= 0:
            return None
        return round(100.0 * self.valid_packets / expected, 2)


def _compute_fill(
    distance_cm: Optional[float], d_empty_cm: float, d_full_cm: float
) -> Optional[float]:
    if distance_cm is None or d_empty_cm <= d_full_cm:
        return None
    raw = 100.0 * (d_empty_cm - distance_cm) / (d_empty_cm - d_full_cm)
    return round(max(0.0, min(raw, 100.0)), 2)


def run_diagnostics(
    *,
    port: str,
    baud_rate: int = 115200,
    timeout_sec: float = 1.0,
    duration_sec: Optional[float] = None,
    d_empty_cm: float = 40.0,
    d_full_cm: float = 5.0,
    serial_factory: Optional[Callable[..., Any]] = None,
    out: TextIO = sys.stdout,
    max_reconnects: Optional[int] = None,
) -> DiagnosticStats:
    """Read framed serial lines from ESP8266 gateway and print parsed telemetry & stats."""
    factory = serial_factory or serial.Serial
    stats = DiagnosticStats()
    seen_keys: set[tuple[str, str, int]] = set()
    last_seq_by_boot: dict[tuple[str, str], int] = {}
    start_ts = time.monotonic()

    print(
        f"Opening serial diagnostic on port={port} baud={baud_rate} "
        f"(D_empty={d_empty_cm} cm, D_full={d_full_cm} cm)...",
        file=out,
    )

    reconnects = 0
    while True:
        if duration_sec is not None and (time.monotonic() - start_ts) >= duration_sec:
            break
        if max_reconnects is not None and reconnects > max_reconnects:
            break

        ser = None
        try:
            ser = factory(port=port, baudrate=baud_rate, timeout=timeout_sec)
            print(f"[INFO] Connected to {port}. Press Ctrl+C to stop.", file=out)
            while True:
                if duration_sec is not None and (time.monotonic() - start_ts) >= duration_sec:
                    break
                raw_bytes = ser.readline()
                if not raw_bytes:
                    continue
                line = (
                    raw_bytes.decode("utf-8", errors="replace")
                    if isinstance(raw_bytes, bytes)
                    else str(raw_bytes)
                )
                stats.total_lines += 1
                now_iso = to_utc_iso(utc_now())

                try:
                    parsed = parse_serial_line(line)
                except PacketParseError as exc:
                    stats.malformed_lines += 1
                    print(f"[{now_iso}] [MALFORMED] {exc}", file=out)
                    continue

                if parsed.kind == SerialLineKind.IGNORED:
                    continue
                if parsed.kind == SerialLineKind.GATEWAY_READY:
                    stats.gateway_ready_events += 1
                    print(f"[{now_iso}] [READY] {parsed.raw_line}", file=out)
                    continue
                if parsed.kind == SerialLineKind.DIAGNOSTIC:
                    stats.diagnostic_lines += 1
                    print(f"[{now_iso}] {parsed.raw_line}", file=out)
                    continue

                assert parsed.frame is not None
                p = parsed.frame.payload
                pkt_key = (p.id, p.boot, p.seq)
                if pkt_key in seen_keys:
                    stats.duplicate_packets += 1
                    print(
                        f"[{now_iso}] [DUPLICATE] id={p.id} boot={p.boot} seq={p.seq}",
                        file=out,
                    )
                    continue
                seen_keys.add(pkt_key)

                boot_key = (p.id, p.boot)
                prev_seq = last_seq_by_boot.get(boot_key)
                if prev_seq is not None and p.seq > prev_seq + 1:
                    gap = p.seq - prev_seq - 1
                    stats.sequence_gaps += 1
                    stats.missed_packets += gap
                    print(
                        f"[{now_iso}] [SEQ_GAP] id={p.id} boot={p.boot} "
                        f"expected={prev_seq + 1} got={p.seq} missed={gap}",
                        file=out,
                    )
                last_seq_by_boot[boot_key] = p.seq
                stats.valid_packets += 1

                fill_pct = _compute_fill(p.d_cm, d_empty_cm, d_full_cm)
                print(
                    f"[{now_iso}] [TELEMETRY] id={p.id} gw={parsed.frame.gateway_id} "
                    f"boot={p.boot} seq={p.seq} d_cm={p.d_cm} fill%={fill_pct} "
                    f"mq2_raw={p.mq2} temp_c={p.temp_c} rh%={p.rh} "
                    f"rssi={parsed.frame.rssi_dbm} snr={parsed.frame.snr_db}",
                    file=out,
                )
        except KeyboardInterrupt:
            print("\n[INFO] Stopping serial diagnostics (Ctrl+C).", file=out)
            break
        except (serial.SerialException, OSError, EOFError) as exc:
            stats.disconnections += 1
            reconnects += 1
            print(f"[WARN] Serial error on {port}: {exc}", file=out)
            if max_reconnects is not None and reconnects > max_reconnects:
                break
            time.sleep(min(1.0, timeout_sec))
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass

    print("\n--- Serial Reception Summary ---", file=out)
    print(f"Total lines read    : {stats.total_lines}", file=out)
    print(f"Valid packets       : {stats.valid_packets}", file=out)
    print(f"Duplicate packets   : {stats.duplicate_packets}", file=out)
    print(f"Malformed lines     : {stats.malformed_lines}", file=out)
    print(f"Sequence gaps       : {stats.sequence_gaps} (missed={stats.missed_packets})", file=out)
    print(f"Diagnostic lines    : {stats.diagnostic_lines}", file=out)
    print(f"Gateway ready banners: {stats.gateway_ready_events}", file=out)
    print(f"Disconnections      : {stats.disconnections}", file=out)
    print(f"Reception rate (%)  : {stats.reception_rate_percent}", file=out)
    return stats


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for serial diagnostics."""
    parser = argparse.ArgumentParser(
        description="ESP8266 LoRa USB Serial Diagnostic Tool",
    )
    parser.add_argument(
        "--list-ports",
        action="store_true",
        help="List available serial ports and exit.",
    )
    parser.add_argument(
        "--port",
        type=str,
        default=None,
        help="Serial port (e.g. COM3 or /dev/ttyUSB0). Defaults to SERIAL_PORT from .env.",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=None,
        help="Serial baud rate. Defaults to SERIAL_BAUD_RATE from .env (115200).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional duration in seconds before printing summary and exiting.",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_ports:
        ports = list_available_serial_ports()
        if not ports:
            print("No serial ports detected.")
            return 0
        print(f"Detected {len(ports)} serial port(s):")
        for p in ports:
            print(f"  - {p.device}: {p.description} [{p.hwid}]")
        return 0

    settings = get_settings()
    port = (args.port or settings.serial_port).strip()
    if not port:
        print(
            "Error: No serial port specified. Pass --port COMx or set SERIAL_PORT in .env.\n"
            "Run with --list-ports to inspect available ports.",
            file=sys.stderr,
        )
        return 2

    baud = args.baud or settings.serial_baud_rate
    hw_cfg = load_hardware_config(settings)
    bins_cfg = load_bins_config(settings)
    us_cfg = hw_cfg.get("physical_node", {}).get("ultrasonic", {})
    bin1 = next((b for b in bins_cfg.bins if b.bin_id == "BIN_01"), None)
    d_empty = float(bin1.d_empty_cm if bin1 and bin1.d_empty_cm is not None else us_cfg.get("d_empty_cm", 40.0))
    d_full = float(bin1.d_full_cm if bin1 and bin1.d_full_cm is not None else us_cfg.get("d_full_cm", 5.0))

    run_diagnostics(
        port=port,
        baud_rate=baud,
        timeout_sec=settings.serial_timeout_sec,
        duration_sec=args.duration,
        d_empty_cm=d_empty,
        d_full_cm=d_full,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
