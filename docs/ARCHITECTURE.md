# System Architecture & Module Boundaries

Single source of truth: [Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md](../Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md).

## Architectural Principles

1. **Hybrid Physical + Simulated Parity**: `BIN_01` (`PHYSICAL`) and `BIN_02`–`BIN_05` (`SIMULATED`) converge at a single `TelemetryService` using the same normalized observation contract, priority engine, SQLite store, and route optimizer.
2. **Strict Source Isolation**: Simulation services cannot mutate `BIN_01`; serial ingestion only accepts physical telemetry for configured physical nodes (`BIN_01`).
3. **Local-Only MVP**: No Wi-Fi, no MQTT, no load cells/weight capacity constraints, and no cloud dependencies. All laptop components run locally.
4. **Configuration-Driven**: Serial port, baud rate, sensor calibration, bin coordinates, priority weights, and ACO hyperparameters live in `.env` and `configs/*.yaml`.

---

## Module Boundaries

### 1. `firmware/esp32_bin/` (Physical Smart-Bin Node)
- **Owns**: Sampling HC-SR04 ultrasonic, MQ2 analog gas sensor, and DHT11; median filtering and per-sensor validity flags; boot-session ID + monotonic sequence counter; periodic LoRa transmission of `json_v1` packets; USB serial debug diagnostics.
- **Does NOT own**: Wi-Fi/MQTT, fill-percent calibration storage (optional locally, authoritative in backend config), or multi-bin awareness.

### 2. `firmware/esp8266_gateway/` (LoRa-to-USB-Serial Gateway)
- **Owns**: Initializing receiving LoRa module with matching RF parameters; reading incoming packets + RSSI/SNR metadata; printing `GATEWAY_READY` and `TELEMETRY:{...}` lines over USB serial; isolating `[DIAG]` logs.
- **Does NOT own**: Sensor sampling, simulated bin generation, packet deduplication, or routing logic.

### 3. `firmware/common/` (Shared Radio & Wire Protocol Spec)
- **Owns**: Shared packet format definitions, RF parameter checklist, and serial framing specification consumed by both firmware folders.

### 4. `backend/models/` (Domain Contracts & Schemas)
- **Owns**: Pydantic models for `LoRaPacketV1`, `NormalizedObservation`, `BinState`, `RouteResult`, `RouteComparison`, simulation requests, and collection event payloads.
- **Boundary**: Pure data contracts and validation; no database I/O or business orchestration.

### 5. `backend/db/` (SQLite Persistence)
- **Owns**: Connection lifecycle, schema migrations/initialization (`bins`, `bin_readings`, `routes`, `route_snapshots`, `collection_events`), transactional state+history updates, and unique physical packet identity enforcement `(bin_id, boot_id, packet_id)`.
- **Boundary**: Persistence only; no priority math or optimization logic.

### 6. `backend/ingestion/` (USB Serial Worker & Parser)
- **Owns**: `packet_parser.py` (parsing `TELEMETRY:` serial frames and validating `json_v1` payloads) and `serial_worker.py` (independent background worker reading `pyserial`, auto-reconnecting on transient USB disconnects, tracking gateway health).
- **Boundary**: Emits `NormalizedObservation(source="PHYSICAL")` into `TelemetryService`. Never blocks FastAPI request handlers.

### 7. `backend/simulation/` (Virtual-Bin Simulator)
- **Owns**: `simulator.py` managing `BIN_02`–`BIN_05` state progression, seeded jitter, scenario application (`scenarios.yaml`), manual overrides, offline/online toggles, and virtual collection resets.
- **Boundary**: Emits `NormalizedObservation(source="SIMULATED")` into `TelemetryService`. Explicitly barred from modifying `BIN_01`.

### 8. `backend/services/` (Core Telemetry, Freshness & Priority)
- **Owns**:
  - `telemetry.py`: Central ingestion gatekeeper, physical deduplication/sequence-gap logging, `D_empty`/`D_full` fill calculation, MQ2 relative baseline evaluation, stale/offline watchdog (`PHYSICAL_STALE_TIMEOUT_SEC`), and triggering debounced route recalculation.
  - `priority.py`: Status classification (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`/`OFFLINE`/`UNKNOWN`), eligibility checks, and priority scoring (`0.80*F + 0.15*G + 0.05*A`).

### 9. `backend/optimization/` (Graph & Routing Engine)
- **Owns**:
  - `cost.py`: Synthetic planar/matrix graph construction, positive symmetric distance validation, shared objective function (`w_distance * (D / D_ref) + w_urgency * U`), and travel time estimation.
  - `baseline.py`: Deterministic Fixed-Order, Nearest-Neighbor, and optional All-Bin reference tour.
  - `aco.py`: Priority-aware Ant Colony Optimization (`eta`, `tau`, pheromone evaporation/update, bounded pheromones, seeded reproducibility, fallback handling).
- **Boundary**: Pure computation over a `RouteSnapshot`; never touches serial ports or UI state.

### 10. `backend/api/` (FastAPI HTTP Layer)
- **Owns**: REST endpoints defined in PRD Section 14 (`/api/health`, `/api/bins`, `/api/bins/{bin_id}`, `/api/bin-history/{bin_id}`, `/api/route/optimize`, `/api/route/current`, `/api/route/comparison`, `/api/simulation/*`, `/api/collection/events`).
- **Boundary**: Input validation, HTTP serialization, and orchestration via services.

### 11. `frontend/` (React + Vite Dashboard)
- **Owns**: Overview KPIs, physical gateway/LoRa link health, interactive 2D depot+bin route visualization, bin detail charts (fill, raw MQ2, temp, humidity, physical-only RSSI/SNR), simulation operator controls, and side-by-side ACO vs. baseline comparison views.
- **Boundary**: Consumes backend REST API (`VITE_API_BASE_URL`); contains no business/routing truth of its own.
