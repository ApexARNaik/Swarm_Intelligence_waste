"""Parser for ESP8266 USB serial gateway frames and LoRa json_v1 payloads."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import ValidationError

from backend.db.database import utc_now
from backend.models.telemetry import (
    BinSource,
    GatewaySerialFrame,
    TelemetryIngest,
)

TELEMETRY_PREFIX = "TELEMETRY:"
GATEWAY_READY_PREFIX = "GATEWAY_READY"
DIAGNOSTIC_PREFIXES = ("[DIAG]", "[WARN]", "[ERR]")
_GATEWAY_ID_RE = re.compile(r"gateway_id=([A-Za-z0-9_\-]+)")


class SerialLineKind(str, Enum):
    """Classification of a single newline-delimited serial line from ESP8266."""

    IGNORED = "IGNORED"
    GATEWAY_READY = "GATEWAY_READY"
    DIAGNOSTIC = "DIAGNOSTIC"
    TELEMETRY = "TELEMETRY"


class PacketParseError(Exception):
    """Raised when a serial line cannot be parsed or fails schema validation."""


@dataclass(frozen=True)
class ParsedSerialLine:
    """Result of parsing one serial line from the ESP8266 gateway."""

    kind: SerialLineKind
    raw_line: str
    gateway_id: Optional[str] = None
    frame: Optional[GatewaySerialFrame] = None
    ingest: Optional[TelemetryIngest] = None


def parse_serial_line(
    raw_line: str, *, received_at: Optional[datetime] = None
) -> ParsedSerialLine:
    """Parse and validate a single serial line per firmware/common/telemetry_protocol.md."""
    line = raw_line.strip()
    if not line:
        return ParsedSerialLine(kind=SerialLineKind.IGNORED, raw_line=raw_line)

    if line.startswith(GATEWAY_READY_PREFIX):
        match = _GATEWAY_ID_RE.search(line)
        gw_id = match.group(1) if match else None
        return ParsedSerialLine(
            kind=SerialLineKind.GATEWAY_READY,
            raw_line=line,
            gateway_id=gw_id,
        )

    if any(line.startswith(prefix) for prefix in DIAGNOSTIC_PREFIXES):
        return ParsedSerialLine(kind=SerialLineKind.DIAGNOSTIC, raw_line=line)

    if not line.startswith(TELEMETRY_PREFIX):
        raise PacketParseError(
            f"Unrecognized serial frame (missing '{TELEMETRY_PREFIX}' prefix): {line[:120]}"
        )

    json_part = line[len(TELEMETRY_PREFIX) :].strip()
    if not json_part:
        raise PacketParseError("Empty JSON payload after TELEMETRY: prefix.")

    try:
        raw_obj = json.loads(json_part)
    except json.JSONDecodeError as exc:
        raise PacketParseError(f"Malformed telemetry JSON: {exc}") from exc

    if not isinstance(raw_obj, dict):
        raise PacketParseError("Telemetry frame JSON must be an object.")

    try:
        frame = GatewaySerialFrame.model_validate(raw_obj)
        ingest = frame_to_telemetry_ingest(frame, received_at=received_at)
    except ValidationError as exc:
        raise PacketParseError(f"Telemetry schema validation failed: {exc}") from exc

    return ParsedSerialLine(
        kind=SerialLineKind.TELEMETRY,
        raw_line=line,
        gateway_id=frame.gateway_id,
        frame=frame,
        ingest=ingest,
    )


def frame_to_telemetry_ingest(
    frame: GatewaySerialFrame, *, received_at: Optional[datetime] = None
) -> TelemetryIngest:
    """Convert validated GatewaySerialFrame into normalized TelemetryIngest (source=PHYSICAL)."""
    payload = frame.payload
    raw_gas = payload.raw_gas_adc
    return TelemetryIngest(
        bin_id=payload.id,
        source=BinSource.PHYSICAL,
        gateway_id=frame.gateway_id,
        boot_id=payload.boot,
        packet_id=payload.seq,
        received_at=received_at or utc_now(),
        distance_cm=payload.d_cm,
        fill_percent=None,  # Authoritative conversion happens in TelemetryService
        gas_sensor_type="MQ135",
        gas_raw=raw_gas,
        mq2_raw=raw_gas,
        gas_indicator=None,
        temperature_c=payload.temp_c,
        humidity_percent=payload.rh,
        rssi_dbm=frame.rssi_dbm,
        snr_db=frame.snr_db,
    )
