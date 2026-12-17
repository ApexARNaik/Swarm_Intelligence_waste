# Swarm Intelligence Based Smart Waste Collection System

A hybrid IoT and optimization prototype combining **one physical LoRa smart bin (`BIN_01`)** with **four configurable simulated bins (`BIN_02`–`BIN_05`)**, unified in a local FastAPI + SQLite backend with Ant Colony Optimization (ACO) route planning and a React + Vite dashboard.

Single source of truth: [`Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md`](Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md)

---

## System Overview

- **Physical Smart Bin (`BIN_01`)**: ESP32 reading an ultrasonic distance sensor (HC-SR04 assumed), MQ2 gas sensor (raw ADC response), and DHT11 (temperature & humidity), transmitting `json_v1` telemetry over LoRa.
- **LoRa Gateway (`GW_01`)**: ESP8266 receiver forwarding LoRa packets and RSSI/SNR metadata to the laptop over USB serial (no Wi-Fi or MQTT).
- **Virtual Bins (`BIN_02`–`BIN_05`)**: Configurable Python simulator feeding the exact same normalized schema, priority engine, and route optimizer (`source = SIMULATED`), while strictly isolated from overwriting `BIN_01`.
- **Priority & Optimization**: Fill-dominant priority scoring (`0.80 * fill + 0.15 * gas + 0.05 * age`) and priority-aware ACO compared against deterministic Fixed-Order and Nearest-Neighbor baselines on an identical synthetic graph snapshot.
- **Scope Boundaries**: No Wi-Fi, no MQTT, no load cells/weight sensors, no GPS/camera modules, and no cloud dependencies.

---

## Repository Structure

```text
├── firmware/
│   ├── esp32_bin/           # ESP32 physical smart-bin firmware (BIN_01)
│   ├── esp8266_gateway/     # ESP8266 LoRa-to-USB-serial gateway firmware (GW_01)
│   └── common/              # Shared LoRa & serial framing protocol docs
├── backend/
│   ├── api/                 # FastAPI endpoints
│   ├── db/                  # SQLite schema and persistence layer
│   ├── ingestion/           # pyserial gateway worker & packet parser
│   ├── models/              # Shared Pydantic telemetry & route contracts
│   ├── optimization/        # Graph cost, baselines, and ACO solver
│   ├── services/            # Telemetry normalization, watchdog & priority engine
│   ├── simulation/          # Configurable virtual-bin simulator
│   └── tests/               # pytest unit and integration tests
├── frontend/
│   └── src/                 # React + Vite operator dashboard (planned M8)
├── configs/
│   ├── hardware.yaml        # Serial, LoRa, ultrasonic, MQ2 & DHT11 settings
│   ├── bins.yaml            # Depot, BIN_01..BIN_05 coords, thresholds & weights
│   ├── routing.yaml         # Synthetic graph, objective weights & ACO parameters
│   └── scenarios.yaml       # Reproducible simulation scenarios
├── data/                    # Runtime SQLite database location (gitignored)
├── docs/
│   ├── ARCHITECTURE.md      # Module boundaries and system design
│   ├── TELEMETRY_SCHEMA.md  # Canonical packet, serial, and backend schemas
│   └── IMPLEMENTATION_PLAN.md
├── .env.example             # Configurable environment variables (no hardcoded COM ports)
├── requirements.txt         # Python dependencies
└── PROJECT_STATUS.md        # Current implementation progress and next steps
```

---

## Configuration (No Hardcoded Paths or COM Ports)

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set `SERIAL_PORT` in `.env` when connecting the ESP8266 gateway (for example `COM3` on Windows or `/dev/ttyUSB0` on Linux), or set `SERIAL_ENABLED=false` for simulation-only testing.
3. Review `configs/hardware.yaml` before flashing firmware to confirm your exact LoRa operating frequency (`frequency_mhz`), board GPIO pinouts, and container `d_empty_cm` / `d_full_cm` calibration.

---

## Environment Setup (Backend Skeleton)

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

> **Current Status**: Repository initialization, configuration files, shared schemas, and architecture docs are in place. Application modules and firmware implementations are tracked in [`PROJECT_STATUS.md`](PROJECT_STATUS.md).
