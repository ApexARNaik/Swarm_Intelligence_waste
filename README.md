# Swarm Intelligence Based Smart Waste Collection System

A hybrid IoT and optimization prototype combining **one physical LoRa smart bin (`BIN_01`)** with **four configurable simulated bins (`BIN_02`–`BIN_05`)**, unified in a local FastAPI + SQLite backend with custom Ant Colony Optimization (ACO) route planning and a React + Vite dashboard.

Single source of truth: [`Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md`](Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md)

---

## System Overview

- **Physical Smart Bin (`BIN_01`)**: ESP32 reading an HC-SR04 ultrasonic sensor (`40 cm` empty / `10 cm` full), **MQ135** gas sensor (raw 12-bit ADC response; relative baseline only, never calibrated ppm), and DHT11 (temperature & humidity), transmitting `json_v1` telemetry over Ra-02 SX1278 LoRa (`433.92 MHz`, `10 s` interval).
- **LoRa Gateway (`GW_01`)**: ESP8266 receiver forwarding LoRa packets and RSSI/SNR metadata to the laptop over USB serial (`115200` baud; no Wi-Fi or MQTT).
- **Persistent Gas Baseline**: Normal-condition raw ADC baseline for `BIN_01` can be captured via the **Set Normal Baseline** button (`POST /api/bins/BIN_01/gas-baseline`) and persisted across backend restarts in SQLite; until configured, the dashboard shows **Baseline not set**.
- **Virtual Bins (`BIN_02`–`BIN_05`)**: Configurable Python simulator feeding the exact same normalized schema, priority engine, and route optimizer (`source = SIMULATED`), while strictly isolated from overwriting `BIN_01`.
- **Priority & Swarm Intelligence (SD-ACO)**: Fill-dominant priority scoring (`0.80 * fill + 0.15 * gas + 0.05 * age`) drives a **Sensor-Driven Pheromone ACO (`SD_ACO`)** variant (`S_j = Priority_j^gamma`, `tau_initial(i,j) = tau_base + lambda * S_j`, pure-distance heuristic `eta = 1 / (d + eps)`), compared on identical snapshots against Conventional Fixed (all bins), Eligible Fixed Order, Nearest Neighbor, and Original Priority-Aware ACO (`20` ants × `50` iterations) with 3 interactive map modes (`Sensor Pheromone`, `Swarm Optimization`, `Final Route`) and real pheromone/ant trace replay.
- **Scope Boundaries**: No Wi-Fi, no MQTT, no load cells/weight sensors, no external map APIs, and no cloud dependencies.

---

## Repository Structure

```text
├── firmware/
│   ├── esp32_bin/           # ESP32 physical smart-bin firmware (BIN_01)
│   ├── esp8266_gateway/     # ESP8266 LoRa-to-USB-serial gateway firmware (GW_01)
│   └── common/              # Shared LoRa & serial framing protocol docs
├── backend/
│   ├── api/                 # FastAPI endpoints (health, bins, baseline, routes, simulation)
│   ├── db/                  # SQLite WAL schema and persistence layer
│   ├── ingestion/           # pyserial gateway worker, parser & diagnostic CLI
│   ├── models/              # Shared Pydantic telemetry & route contracts
│   ├── optimization/        # Graph cost, baselines, Original ACO, SD-ACO + trace & benchmark
│   ├── services/            # Telemetry normalization, gas baseline & priority/attraction engine
│   ├── simulation/          # Configurable virtual-bin simulator
│   └── tests/               # pytest unit and integration tests
├── frontend/
│   └── src/                 # React + Vite 3-section dashboard (Overview, Swarm Intelligence, Controls & Diagnostics)
├── configs/
│   ├── hardware.yaml        # Serial, LoRa, ultrasonic, MQ135 & DHT11 settings
│   ├── bins.yaml            # Depot, BIN_01..BIN_05 coords, thresholds & weights
│   ├── routing.yaml         # Synthetic graph, objective weights & ACO parameters
│   └── scenarios.yaml       # Reproducible simulation scenarios
├── data/                    # Runtime SQLite database location (gitignored)
├── docs/
│   ├── ARCHITECTURE.md      # Module boundaries and system design
│   ├── TELEMETRY_SCHEMA.md  # Canonical packet, serial, and backend schemas
│   ├── ACO_ROUTING_SPEC.md  # SD-ACO vs ACO math, pseudocode & methodology
│   ├── ACO_EVALUATION_RESULTS.md # Measured 5-algorithm multi-seed benchmark output
│   └── IMPLEMENTATION_PLAN.md
├── .env.example             # Configurable environment variables (no hardcoded COM ports)
├── requirements.txt         # Python dependencies
└── PROJECT_STATUS.md        # Current implementation progress and test results
```

---

## Quick Start (Local Windows PowerShell)

1. **Install Python dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
2. **Optional — Copy `.env.example` to `.env`** and set `SERIAL_PORT` (e.g. `COM3`) when connecting the ESP8266 gateway (or leave empty for simulation-only operation):
   ```powershell
   Copy-Item .env.example .env
   ```
3. **Optional — Test USB serial gateway communication**:
   ```powershell
   python -m backend.ingestion.serial_diag --list-ports
   python -m backend.ingestion.serial_diag --port COM3 --baud 115200
   ```
4. **Start the FastAPI Backend** (Terminal 1):
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
5. **Start the React + Vite Dashboard** (Terminal 2):
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   Open `http://127.0.0.1:5173` in your browser.
