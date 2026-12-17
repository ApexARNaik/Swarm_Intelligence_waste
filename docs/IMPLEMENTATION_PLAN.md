# Implementation Plan

Aligned with [Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md](../Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md) Section 21 (Milestones M1–M10).

## Phase 0 — Repository & Contract Initialization (Current)
- [x] Initialize Git repository and directory layout.
- [x] Create `.gitignore`, `.env.example`, `requirements.txt`, and `configs/*.yaml`.
- [x] Define shared telemetry schema (`docs/TELEMETRY_SCHEMA.md` & `backend/models/telemetry.py`) and module boundaries (`docs/ARCHITECTURE.md`).
- [ ] **Prerequisite check before M1/M2**: Confirm exact ESP32/ESP8266 board models, LoRa transceiver chip/frequency band (433/868/915 MHz), and container `D_empty`/`D_full` measurements.

## Phase 1 — Physical Node & LoRa Gateway Firmware (M1–M2)
- **M1 (`firmware/esp32_bin/`)**:
  - Implement HC-SR04 distance sampling with timeout handling and median filter.
  - Implement MQ2 raw ADC sampling and DHT11 temperature/humidity sampling (preserving `null`/invalid flags on read failure).
  - Emit local USB serial diagnostics for bench verification.
- **M2 (`firmware/esp8266_gateway/` + ESP32 LoRa TX)**:
  - Configure matching LoRa parameters on ESP32 and ESP8266.
  - Implement `json_v1` packet encoding with `boot` ID and monotonic `seq`.
  - Implement ESP8266 `GATEWAY_READY` banner and `TELEMETRY:{...}` serial framing with RSSI/SNR metadata.
  - Run hardware smoke test: verify live packets arrive over laptop USB serial.

## Phase 2 — Backend Core, Ingestion & Simulation (M3–M5)
- **M3 (SQLite & Serial Ingestion)**:
  - Implement `backend/db/` SQLite schema (`bins`, `bin_readings`, `routes`, `route_snapshots`, `collection_events`) and repositories.
  - Implement `backend/ingestion/packet_parser.py` and `serial_worker.py` with auto-reconnect and malformed-packet resilience.
  - Implement `backend/services/telemetry.py` (deduplication, sequence-gap logging, fill % conversion, MQ2 relative indicator, stale watchdog).
- **M4 (Virtual-Bin Simulator)**:
  - Implement `backend/simulation/simulator.py` for `BIN_02`–`BIN_05` using `configs/bins.yaml` and `configs/scenarios.yaml`.
  - Enforce guard preventing virtual writes to `BIN_01`.
- **M5 (Eligibility & Priority Engine)**:
  - Implement `backend/services/priority.py` status classification and priority scoring (`0.80*F + 0.15*G + 0.05*A`).
  - Write unit & integration tests covering boundary thresholds, partial sensor nulls, and physical/virtual isolation.

## Phase 3 — Graph, Baselines & ACO Optimization (M6–M7)
- **M6 (Graph & Baselines)**:
  - Implement `backend/optimization/cost.py` (graph distances, `D_ref`, urgency delay `U`, shared objective cost).
  - Implement `backend/optimization/baseline.py` (Fixed-Order, Nearest-Neighbor, and all-bin reference).
- **M7 (ACO Optimizer)**:
  - Implement `backend/optimization/aco.py` with transition probabilities, pheromone evaporation/updates, bounds, seeded determinism, and edge cases (0, 1, N eligible bins).
  - Validate with `pytest` including exact enumeration comparison for `N <= 5` eligible bins.

## Phase 4 — FastAPI Endpoints & Dynamic Orchestration (M3–M9 API Surface)
- Implement `backend/api/` endpoints per PRD Section 14 and `backend/main.py` lifespan management (starting/stopping serial worker, simulator, and stale monitor).
- Implement debounced, non-overlapping route recalculation on eligibility/criticality/offline/collection triggers.

## Phase 5 — React + Vite Dashboard (M8–M9)
- Scaffold `frontend/` with React + Vite.
- Build views: Overview & Gateway Health, Interactive Map/Route Graph, Bin Detail Telemetry Charts, Simulation Control Panel, and Algorithm Comparison Table/Charts.
- Verify live updates, synthetic distance labeling, physical-only RSSI/SNR rendering, and offline/stale alerts.

## Phase 6 — End-to-End Evaluation & Documentation (M10)
- Run multi-seed ACO vs. baseline experiments across defined scenarios (`scenarios.yaml`) and record actual metrics.
- Run physical hardware integration checklist (PRD Section 18.1) and full demonstration workflow (PRD Section 22).
- Update `README.md` and `PROJECT_STATUS.md` with measured results and verified instructions.
