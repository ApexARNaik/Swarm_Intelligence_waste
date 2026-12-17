"""Serial port discovery helpers using pyserial (PRD Section 6.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from serial.tools import list_ports


@dataclass(frozen=True)
class SerialPortInfo:
    """Metadata describing an available local USB/serial port."""

    device: str
    description: str
    hwid: str
    manufacturer: Optional[str] = None
    vid: Optional[int] = None
    pid: Optional[int] = None


def list_available_serial_ports() -> list[SerialPortInfo]:
    """Enumerate available serial ports sorted by device name."""
    ports = sorted(list_ports.comports(), key=lambda p: p.device)
    return [
        SerialPortInfo(
            device=p.device,
            description=p.description or "Unknown device",
            hwid=p.hwid or "",
            manufacturer=getattr(p, "manufacturer", None),
            vid=getattr(p, "vid", None),
            pid=getattr(p, "pid", None),
        )
        for p in ports
    ]


def main() -> int:
    """CLI entry point to list available serial ports."""
    ports = list_available_serial_ports()
    if not ports:
        print("No serial ports detected.")
        return 0
    print(f"Detected {len(ports)} serial port(s):")
    for p in ports:
        mfg = f" | manufacturer={p.manufacturer}" if p.manufacturer else ""
        print(f"  - {p.device}: {p.description} [{p.hwid}]{mfg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
