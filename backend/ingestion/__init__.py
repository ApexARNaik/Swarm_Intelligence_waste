"""USB serial ingestion worker, port discovery, and packet parser (PRD Section 6–7)."""

from backend.ingestion.packet_parser import (
    PacketParseError,
    ParsedSerialLine,
    SerialLineKind,
    frame_to_telemetry_ingest,
    parse_serial_line,
)
from backend.ingestion.ports import SerialPortInfo, list_available_serial_ports
from backend.ingestion.serial_worker import SerialIngestionWorker

__all__ = [
    "PacketParseError",
    "ParsedSerialLine",
    "SerialIngestionWorker",
    "SerialLineKind",
    "SerialPortInfo",
    "frame_to_telemetry_ingest",
    "list_available_serial_ports",
    "parse_serial_line",
]
