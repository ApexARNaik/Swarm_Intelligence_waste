# PRD — Swarm Intelligence Based Smart Waste Collection System

| Document field | Details |
|---|---|
| Version | 1.1 (Synced with implemented prototype) |
| Last updated | 2026-12-18 |
| Status | Software stack implemented & verified; firmware compiled (physical upload & bench verification pending) |
| Domain | IoT, LoRa, Swarm Intelligence, Route Optimization |
| Physical smart bins | 1 (`BIN_01`: ESP32 + HC-SR04 + MQ135 + DHT11 + Ra-02 SX1278) |
| Gateway | 1 ESP8266 (NodeMCU v2) + Ra-02 SX1278 (`GW_01`) |
| Virtual smart bins | 4 by default (`BIN_02`–`BIN_05`); configurable |
| Optimization | Custom Priority-Aware ACO & Sensor-Driven Pheromone ACO (`SD_ACO`) |
| Backend and dashboard | FastAPI, SQLite (WAL), React 19 + Vite + TypeScript |

## 1. Executive Summary

The Swarm Intelligence Based Smart Waste Collection System combines a physical sensor-equipped waste bin with multiple software-simulated bins to demonstrate intelligent collection planning. The physical bin contains an ESP32, an HC-SR04 ultrasonic sensor, an MQ135 gas sensor, a DHT11 temperature and humidity sensor, and a Ra-02 (SX1278) LoRa transceiver.

The ESP32 transmits sensor readings through LoRa to an ESP8266-based receiving gateway. The gateway forwards received packets to a laptop over USB serial. A Python backend integrates these live observations with virtual-bin readings, evaluates collection urgency, and uses Ant Colony Optimization to recommend an efficient collection route.

The dashboard presents the state of all bins, collection priorities, optimized routes and comparisons with conventional routing techniques. The project demonstrates the complete IoT-to-optimization workflow without requiring several physical bins or a real collection vehicle.

## 2. Problem Statement

Conventional waste collection frequently relies on fixed schedules and predetermined routes that do not account for current waste levels. Consequently, collection vehicles may visit nearly empty bins, miss overflowing bins, and travel unnecessary distances.

The proposed system addresses this by monitoring waste conditions, identifying bins that require service, and dynamically planning collection routes that balance travel distance and urgency.

## 3. Objectives

- Build one physical smart-bin sensing node using the available hardware.
- Establish wireless LoRa communication between the ESP32 transmitter and ESP8266 receiver.
- Collect fill level, raw gas sensor response, temperature and humidity.
- Model additional bins through a configurable simulation.
- Integrate real and simulated telemetry in a common backend.
- Determine collection eligibility and urgency using transparent, configurable rules.
- Construct a graph of bin locations and optimize collection routes using ACO.
- Compare ACO against fixed-order and nearest-neighbor routing.
- Display telemetry, source type, network status, route and comparison metrics on a dashboard.
- Demonstrate route changes when physical or virtual bin conditions change.

## 4. Revised Project Scope

### 4.1 Available hardware and allocation

| Component | Quantity | Assignment |
|---|---:|---|
| ESP32 | 1 | Physical smart-bin controller (`BIN_01`) |
| ESP8266 (NodeMCU v2) | 1 | LoRa receiving gateway (`GW_01`) |
| Ra-02 (SX1278) LoRa transceiver (433.92 MHz) | 2 | One transmitter-side module and one receiver-side module |
| HC-SR04 ultrasonic sensor | 1 | Fill-level measurement |
| MQ135 gas sensor/module | 1 | Relative gas sensor response (raw 12-bit ADC) |
| DHT11 | 1 | Temperature and humidity |
| Prototype container (`40 cm` empty / `10 cm` full) | 1 | Physical waste bin |
| USB cables, suitable power supplies, voltage divider, jumper wires | As needed | Power, level interfacing, and communication |
| Laptop | 1 | Serial receiver, backend, simulator and dashboard |

Confirmed hardware mappings and container dimensions (`D_empty = 40.0 cm`, `D_full = 10.0 cm`) are defined in `configs/hardware.yaml` and firmware `config.h` headers. Verify 3.3V power for both Ra-02 modules, attached antennas, a 5V-to-3.3V divider on HC-SR04 `ECHO`, and `AO <= 3.3V` on MQ135 before powering hardware.

### 4.2 Bin configuration

| Bin ID | Source | Data generation |
|---|---|---|
| BIN_01 | PHYSICAL | ESP32 sensors via LoRa gateway |
| BIN_02 | SIMULATED | Software simulator |
| BIN_03 | SIMULATED | Software simulator |
| BIN_04 | SIMULATED | Software simulator |
| BIN_05 | SIMULATED | Software simulator |

Five total bins are the default demonstration configuration; the virtual-bin count is configurable. The ESP8266 is exclusively a gateway, not a second physical smart bin.

### 4.3 Excluded from MVP

- Multiple physical sensor-equipped bins.
- Load cells, HX711 and actual waste-weight measurement.
- Weight-based vehicle-capacity constraints.
- Wi-Fi communication between the hardware devices or between gateway and laptop.
- GPS, camera-based classification, waste segregation and autonomous robots.
- Calibrated gas concentration measurement or a certified hazardous-gas alarm.
- Production deployment, real vehicle tracking, and mandatory cloud services.
- Machine-learning forecasting.

A larger deployment or these advanced features can be considered later without changing the core MVP.

## 5. System Architecture

```mermaid
flowchart TD
  US[HC-SR04 ultrasonic] --> N[ESP32 smart bin: BIN_01]
  MQ[MQ135 gas sensor] --> N
  DH[DHT11 temperature and humidity] --> N
  N --> TX[LoRa transmitter]
  TX -->|LoRa wireless link| RX[LoRa receiver]
  RX --> GW[ESP8266 gateway]
  GW -->|USB serial| ING[Python serial ingestion]
  SIM[Virtual bins simulator: BIN_02–BIN_05] --> ING2[Simulation ingestion]
  ING --> CORE[Shared telemetry service / FastAPI]
  ING2 --> CORE
  CORE --> DB[(SQLite)]
  CORE --> P[Collection eligibility and priority]
  P --> ACO[ACO route optimizer]
  P --> BASE[Baseline route algorithms]
  ACO --> UI[React dashboard]
  BASE --> UI
  CORE --> UI
```

### 5.1 Data flow

1. ESP32 reads the connected sensors and generates a telemetry packet containing its bin ID and sequence number.
2. The transmitting LoRa module broadcasts the packet to the receiving LoRa module.
3. ESP8266 reads the packet, obtains radio metadata available from the module, and writes a framed serial message to the laptop.
4. The Python serial worker validates and timestamps the message and writes the observation through a common telemetry service.
5. The simulator independently generates equivalent observations for virtual bins.
6. The backend updates current bin state and historical readings, computes collection priorities and selects eligible bins.
7. The routing engine calculates ACO and baseline collection routes using the same configured graph and current snapshot.
8. The dashboard updates the displayed state and displays the selected route.

No Wi-Fi or internet connection is required for the configured on-laptop prototype. The dashboard can run locally over localhost.

### 5.2 Swarm intelligence interpretation

The physical bins perform distributed sensing, while the swarm optimization algorithm executes centrally on the laptop. The system uses a population of artificial ants that explore alternative collection routes and reinforce promising solutions. It does not claim that the hardware nodes perform decentralized swarm computation or communicate with one another.

## 6. Hardware and Firmware Requirements

### 6.1 ESP32 transmitter

Responsibilities (`firmware/esp32_bin/`):

- Sample the HC-SR04 ultrasonic sensor, MQ135 gas sensor, and DHT11.
- Filter invalid sensor values and preserve per-sensor validity (emitting JSON `null` for failed/timed-out sensors).
- Attach the fixed ID `BIN_01`, an `esp_random()` per-boot session ID (`boot`), and a monotonically increasing packet ID (`seq`) within each boot session.
- Transmit a compact `json_v1` telemetry message via LoRa Ra-02 (`433.92 MHz`, `5 dBm`, `SF7`, `BW 125 kHz`, `CR 4/5`, sync word `0x12`, CRC enabled) periodically.
- Provide serial diagnostics (`115200` baud) for local sensor and transmission testing.

Default transmission interval: 10 seconds (`10,000 ms`, configurable via `TX_INTERVAL_MS` and `configs/hardware.yaml`), subject to the chosen radio settings and applicable operating constraints.

### 6.2 ESP8266 gateway

Responsibilities (`firmware/esp8266_gateway/`):

- Initialize the receiving Ra-02 LoRa transceiver with matching radio parameters (`433.92 MHz`, `SF7`, `BW 125 kHz`, `CR 4/5`, sync word `0x12`, CRC enabled).
- Receive single-line JSON packets (<= 255 bytes), drop malformed/oversized frames safely, and record `rssi_dbm` and `snr_db` metadata.
- Forward each validly received message to the laptop through USB serial at `115200` baud as `TELEMETRY:{...}`.
- Print a distinct gateway-ready marker (`GATEWAY_READY gateway_id=GW_01`) and separate `[DIAG]`/`[WARN]`/`[ERR]` logs from machine-readable telemetry framing.
- Avoid generating simulated bin readings or modifying the physical sensor readings.

### 6.3 Integration requirements

- Confirmed radio configuration (must match on both nodes): Ra-02 (SX1278), `433.92 MHz`, `5 dBm` TX, `125 kHz` bandwidth, `SF7`, coding rate `4/5`, sync word `0x12`, CRC enabled.
- Verify module frequency support and applicable radio regulations before transmission.
- Verify power-supply capacity and signal voltage compatibility for ESP32, ESP8266, and the sensor/radio modules before wiring (3.3V-only supply on Ra-02 modules, antennas attached, 5V-to-3.3V voltage divider on HC-SR04 `ECHO`, `AO <= 3.3V` check on MQ135).
- Confirmed GPIO mappings (defined in `configs/hardware.yaml` and firmware `config.h`):
  - **ESP32 (`BIN_01`)**: HC-SR04 `TRIG=25`, `ECHO=26`; DHT11 `DATA=27`; MQ135 `AO=32`; Ra-02 VSPI `SCK=18`, `MISO=19`, `MOSI=23`, `NSS=21`, `RST=14`, `DIO0=22`.
  - **ESP8266 (`GW_01`)**: Ra-02 SPI `SCK=14 (D5)`, `MISO=12 (D6)`, `MOSI=13 (D7)`, `NSS=5 (D1)`, `RST=16 (D0)`, `DIO0=4 (D2)`.
- USB serial is the default gateway-to-laptop connection; configure `SERIAL_PORT` via `.env` (never hardcode machine-specific COM ports in code or YAML).
- Keep diagnostic messages separate from machine-readable telemetry.

### 6.4 Sensor processing

**Ultrasonic fill sensing (HC-SR04)**

Measure the distance from the top-mounted sensor to the waste surface using a 5-sample median filter (`30 ms` spacing, `2.0–400.0 cm` valid bounds, `30,000 us` timeout). Confirmed prototype container reference distances are `D_empty = 40.0 cm` and `D_full = 10.0 cm`. Authoritative fill computation in the Python backend uses:

```text
fill_percent = 100 × (D_empty − D_current) / (D_empty − D_full)
```

Require `D_empty > D_full`, reject timeouts/invalid echoes, and clamp valid estimates to `0–100%`. This is an estimated fill percentage based on surface height, not a measurement of true waste volume or mass.

**MQ135 gas sensing**

Sample raw 12-bit ADC (`0..4095`, 20-sample average with `5 ms` spacing, `60 s` warmup) on GPIO 32 and store `mq2_raw` / `gas_raw` (`gas_sensor_type = "MQ135"`). Optionally compare the reading against a stored normal-condition baseline (`gas_baselines` table or `configs/hardware.yaml`); a configurable `elevated_relative_ratio` (default `1.5`) flags an `ELEVATED` indicator. Do not report raw ADC readings as ppm, toxicity, verified decomposition, or evidence of a hazardous atmosphere. If a baseline is unavailable, display the raw reading and an `UNKNOWN` gas indicator.

**DHT11 environmental sensing**

Record temperature (`0.0–50.0 °C`) and relative humidity (`20.0–90.0%`) after a `2,000 ms` startup settle. Treat out-of-range or failed readings as unavailable (`null`) rather than substituting zero. Display these values as contextual environmental conditions; thresholds, if configured, are demonstration indicators and not hazard diagnoses.

## 7. Telemetry Design

### 7.1 LoRa packet and gateway serial framing

Illustrative compact `json_v1` LoRa payload (example numbers are not experimental readings; `mq2` is the legacy wire key carrying the physical MQ135 raw 12-bit ADC, with optional `gas` alias supported by the parser):

```json
{
  "v": 1,
  "id": "BIN_01",
  "boot": "A7F2",
  "seq": 42,
  "d_cm": 16.6,
  "mq2": 740,
  "temp_c": 27.0,
  "rh": 65.0
}
```

Unavailable readings are `null` and tracked with explicit per-field validity flags in the backend. Keep messages within the 255-byte SX1278 packet limit (`firmware/common/telemetry_protocol.md`). The ESP8266 gateway wraps each valid LoRa frame for USB serial transmission as:

```text
TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-72,"snr_db":8.5,"payload":{"v":1,"id":"BIN_01","boot":"A7F2","seq":42,"d_cm":16.6,"mq2":740,"temp_c":27.0,"rh":65.0}}
```

### 7.2 Normalized backend observation

```json
{
  "bin_id": "BIN_01",
  "source": "PHYSICAL",
  "gateway_id": "GW_01",
  "boot_id": "A7F2",
  "packet_id": 42,
  "received_at": "2026-12-18T09:00:00Z",
  "distance_cm": 16.6,
  "fill_percent": 78.0,
  "gas_sensor_type": "MQ135",
  "gas_raw": 740,
  "mq2_raw": 740,
  "gas_indicator": "NORMAL",
  "temperature_c": 27.0,
  "humidity_percent": 65.0,
  "rssi_dbm": -72,
  "snr_db": 8.5
}
```

Values above illustrate the schema only (`16.6 cm` corresponds to `78.0%` fill for `D_empty = 40.0 cm`, `D_full = 10.0 cm`). Received time is assigned by the laptop in UTC. Source type is assigned by the trusted ingestion path, not inferred from sensor values.

### 7.3 Data quality

- Validate IDs, source, range, numeric types and packet schema.
- Reject duplicate physical packets using bin ID, boot ID and sequence number; log sequence gaps when observable.
- Retain valid readings even if another sensor field is unavailable.
- Expose per-field validity, last seen, and connection state.
- Store missing values as null. Virtual bins have no physical radio RSSI/SNR or gateway packet-loss claims.
- Never let simulated input overwrite BIN_01, including when the physical node is offline.

## 8. Simulation Module

The simulator is an integral part of the revised MVP, not an optional fallback. It supplies virtual bins to enable multi-bin routing with the available hardware.

### 8.1 Configuration

- Default virtual bins: `BIN_02` through `BIN_05` (`configs/bins.yaml`).
- Fixed, explicitly configured sample locations on a local planar campus-style map (`DEPOT` at `(0.0, 0.0)` and `BIN_01`–`BIN_05`).
- Configurable initial fill level and fill rate (`fill_rate_per_min`).
- Configurable raw gas response, temperature, humidity and sensor validity.
- Configurable update interval (`5.0 s` default) and seeded random variation (`random_seed: 42`) for reproducible scenarios (`11` predefined scenarios in `configs/scenarios.yaml`).
- Enable/disable/start/stop simulation and reset virtual states independently of physical data.

### 8.2 Supported events

- Increment or decrease fill level.
- Mark a virtual bin as full/critical.
- Simulate an elevated relative gas response.
- Set a bin offline and restore it.
- Mark a virtual bin collected, resetting its simulated fill state.
- Reset all virtual bins to a predefined scenario.

The simulator uses the same normalized telemetry schema, priority logic and route pipeline as the physical bin, with source = SIMULATED. It must not send packets through the actual LoRa link or create fake radio diagnostics.

## 9. Collection Eligibility and Priority Engine

### 9.1 Status classification

| Fill level | Status |
|---|---|
| 0–39% | LOW |
| 40–59% | MEDIUM |
| 60–79% | HIGH |
| 80–100% | CRITICAL |
| No recent valid telemetry | OFFLINE or STALE |
| Invalid/missing fill value | UNKNOWN |

Intervals apply continuously: LOW <40, MEDIUM ≥40 and <60, HIGH ≥60 and <80, CRITICAL ≥80. These thresholds are configurable operational defaults, not universal waste-management standards.

### 9.2 Priority score

Use a fill-dominant rule applicable to both physical and virtual bins:

```text
F = fill_percent / 100
G = 1 if elevated relative gas response (MQ135/simulated) is valid, otherwise 0
A = min(hours_since_last_service / reference_hours, 1) if available
priority = 0.80 × F + 0.15 × G + 0.05 × A
```

Weights are proposed initial parameters. For missing optional factors, use zero contribution and retain explicit UNKNOWN metadata. Use a consistent weighting policy for comparisons. Temperature and humidity are displayed but do not affect routing by default. An invalid or stale fill value prevents automatic priority-based inclusion and produces an operator review flag rather than falsely indicating an empty bin.

### 9.3 Eligibility

A default fill threshold of 60% makes a bin eligible for collection. A configurable elevated gas-response rule may also flag a bin for operator attention and include it in the collection plan if fill data is valid. Critical fill bins receive higher urgency. Do not treat a gas-response flag as a verified safety alarm. Offline or unknown bins are listed separately for inspection.

A collection event for a physical bin must not manufacture a new measured fill value; subsequently received sensor data establishes the new fill state.

## 10. Routing Model

Represent bins and a depot as nodes in a graph.

- Default graph: one depot and five bin locations.
- Physical-bin location: assigned manually for the prototype; no GPS is required.
- Virtual locations: configured illustrative positions.
- Distances: derived from a configured synthetic symmetric distance matrix or straight-line distances from local planar coordinates.
- Use positive distances between distinct nodes and consistent distance units.
- Every route starts and ends at the depot and visits each eligible bin exactly once.
- Ineligible and offline bins are not included in the active automatic route; they remain visible.
- Route estimates based on the synthetic graph are illustrative, not actual municipal-road distances or driving directions.

For zero eligible bins, return an idle route with zero distance. For one eligible bin, use depot → bin → depot.

## 11. Baseline Algorithms

Implement two deterministic baselines:

1. **Fixed-order route:** visit eligible bins in their configured ID order, returning to the depot.
2. **Nearest Neighbor:** start at the depot, select the nearest unvisited eligible bin repeatedly, and return to the depot.

A separate traditional all-bin fixed route (`ALL_BIN_FIXED`) and exact permutation enumeration (`EXACT_OPTIMAL` for small `N`) are also supported as analytical references. Clearly distinguish all-bin tours from fair routing-algorithm comparisons, which use the same eligible set.

## 12. Ant Colony Optimization & Sensor-Driven Pheromone Variant (`SD_ACO`)

### 12.1 Purpose

ACO and its project-specific Sensor-Driven Pheromone variant (`SD_ACO`) search for collection routes balancing travel distance and collection urgency across a single-vehicle, priority-aware routing problem with no weight constraint. In `SD_ACO`, each bin's normalized priority generates a digital sensor attraction $S_j$ that seeds initial pheromone paths toward urgent bins. Both the original `ACO` algorithm and `SD_ACO` are preserved for transparent, identical-snapshot comparison.

### 12.2 Inputs and outputs

Inputs: current eligible bins, priority scores, sensor attractions $S_j = \text{priority}_j^\gamma$, distance matrix, depot, algorithm parameters (`tau_base`, `lambda_sensor`, `gamma`, `alpha`, `beta`, `evaporation_rho`) and deterministic seed.

Outputs: ordered visit sequence, distance, estimated time if speed is configured, urgency-delay metric, objective cost, computation time, eligible/visited counts, `sensor_attractions`, `initial_pheromone_matrix`, convergence curves for `ACO` and `SD_ACO`, and bounded `OptimizationTrace`.

### 12.3 Heuristic, pheromone initialization and transition rule

**Original Priority-Aware ACO (`ACO`)** uses uniform initialization $\tau(i,j) = 1.0$ and priority-weighted heuristic $\eta(i,j) = (\epsilon + \text{priority}[j]) / (\text{distance}[i,j] + \epsilon)$.

**Sensor-Driven Pheromone ACO (`SD_ACO`)** separates sensor urgency into initial pheromone and uses pure inverse-distance in $\eta$ to avoid double-counting urgency:

```text
S_j = priority[j]^gamma
tau_initial(i, j) = tau_base + lambda_sensor * S_j   (for eligible destination bin j)
tau_initial(i, 0) = tau_base                         (return to DEPOT)
eta(i, j) = 1 / (distance[i, j] + epsilon)
P(i, j) = [tau(i, j)^alpha * eta(i, j)^beta]
          / sum over allowed k of [tau(i, k)^alpha * eta(i, k)^beta]
```

tau is the directed edge pheromone value; alpha controls pheromone influence; beta controls distance-heuristic influence; epsilon avoids division by zero. Ants construct valid tours without repeated bin visits.

### 12.4 Objective function

Let D be the total route distance including return to depot, D_ref be a positive reference distance (e.g., fixed-order tour distance), and L_j be the cumulative distance travelled upon reaching bin j.

```text
U = sum(priority[j] × L_j) / (D_ref × max(sum(priority[j]), epsilon))
cost = w_distance × (D / D_ref) + w_urgency × U
```

U penalizes late servicing of high-priority bins. It makes urgency relevant even when every eligible bin must be visited. Use the same D_ref and objective weights for all compared algorithms on a snapshot. Default weights: w_distance = 0.70, w_urgency = 0.30. Handle an empty route separately.

### 12.5 Pheromone update

After each iteration:

```text
tau(i,j) = (1 − rho) × tau(i,j) + delta_tau(i,j)
delta_tau = sum of Q / max(route_cost, epsilon) for ants using edge (i,j)
```

Apply a positive lower bound to pheromone values and optionally cap their maximum. Track the best valid solution across iterations.

### 12.6 Proposed initial parameters

| Parameter | Default (`configs/routing.yaml`) |
|---|---:|
| Ants | 20 |
| Iterations | 50 |
| Alpha | 1.0 |
| Beta | 2.0 |
| Evaporation rho | 0.3 |
| Q | 1.0 |
| Initial pheromone (ACO / SD-ACO) | `1.0` uniform (`ACO`); `tau_base = 0.1`, `lambda_sensor = 1.0`, `gamma = 1.0` (`SD_ACO`) |
| Min / Max pheromone | 0.01 / 10.0 |
| Default seed | 42 (configurable) |

These are configured prototype defaults (`demo_vehicle_speed_kmh = 18.0`, `debounce_sec = 1.0`, `material_priority_delta = 0.05`, `target_max_compute_ms = 2000`), not globally tuned production parameters.

### 12.7 Dynamic route updates

Recalculate when an eligible-bin set changes, a critical state is reached, priority changes materially, a bin goes offline/online, a collection event occurs or the operator requests optimization. Debounce repetitive changes and avoid overlapping optimizer runs. Save each route with its source telemetry snapshot and generation time. The MVP plans future collection from the depot, not mid-trip vehicle navigation.

### 12.8 Capacity assumptions

No load cell is available; therefore actual weight, load capacity and weight utilization are outside scope. Assume the demonstration vehicle can service all selected bins in one trip. No fabricated weight readings or capacity metrics are required. Future versions may support measured weight or explicitly modelled volumetric limits.

## 13. Software Technology Stack

| Layer | Technology |
|---|---|
| ESP32 and ESP8266 firmware | Arduino C++ (`arduino-cli` / Arduino IDE) |
| LoRa driver & sensors | `LoRa` (SX1278) + `DHT sensor library` |
| USB serial ingestion | Python, `pyserial`, `serial_diag.py` |
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| Database | SQLite (WAL mode, `foreign_keys=ON`) |
| Optimizer | Python, NumPy |
| Frontend | React 19 + Vite + TypeScript (`lucide-react`) |
| Map/graph | Custom SVG local planar campus map with Mode A (Sensor Pheromone), Mode B (Swarm Replay), Mode C (Final Route) (`CampusMap.tsx`) |
| Tests | `pytest` (backend), `vitest` + `eslint` (frontend), `arduino-cli` compilation |

All components run locally for the MVP.

## 14. Backend API Specification

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Backend, SQLite WAL, serial/gateway and simulator health |
| GET | `/api/bins` | Current physical and simulated bin states |
| GET | `/api/bins/{bin_id}` | Bin detail and data quality |
| GET | `/api/bin-history/{bin_id}` | Paginated historical observations |
| POST | `/api/route/optimize` | Recalculate ACO and baseline routes from current snapshot |
| GET | `/api/route/current` | Latest persisted ACO route and optimization metrics |
| GET | `/api/route/comparison` | Fixed-Order, Nearest-Neighbor, Original ACO, and SD-ACO results for matching snapshot (plus All-Bin & Exact references) |
| GET | `/api/simulation/status` | Virtual-bin simulator status and configured virtual bin states |
| POST | `/api/simulation/start` | Start periodic virtual-bin telemetry generation |
| POST | `/api/simulation/stop` | Stop periodic virtual-bin telemetry generation |
| POST | `/api/simulation/scenario` | Apply a predefined virtual-bin scenario |
| PATCH | `/api/simulation/bins/{bin_id}` | Change simulated properties only (rejects `BIN_01`) |
| POST | `/api/simulation/reset` | Reset virtual bins to default or scenario state |
| POST | `/api/collection/events` | Record operator-confirmed collection (resets simulated fill only) |

Physical observations enter via an internal serial ingestion service; simulation observations enter via the simulation service. A privileged telemetry API may be added later but is not required for USB serial operation. Operator controls must validate IDs and prevent writes to physical telemetry.

Illustrative route response:

```json
{
  "algorithm": "SD_ACO",
  "snapshot_id": "snapshot-17",
  "route": ["DEPOT", "BIN_03", "BIN_01", "BIN_05", "DEPOT"],
  "eligible_bins": 3,
  "visited_bins": 3,
  "distance_km": 6.8,
  "estimated_time_min": 24,
  "urgency_delay_score": 0.42,
  "objective_cost": 0.85,
  "computation_ms": 35,
  "distance_basis": "SIMULATED_GRAPH"
}
```

All numerical outputs above are illustrative schema examples only.

## 15. Database Model

| Table | Essential fields |
|---|---|
| `bins` | `bin_id, label, source, location_x, location_y, d_empty_cm, d_full_cm, current_distance_cm, current_fill_percent, current_temperature_c, current_humidity_percent, current_mq2_raw, gas_indicator, status, priority, eligible, exclusion_reason, operator_review_required, is_online, validity_json, last_seen, last_service_at, gateway_id, boot_id, packet_id, rssi_dbm, snr_db, created_at, updated_at` |
| `bin_readings` | `reading_id, bin_id, source, received_at, distance_cm, fill_percent, mq2_raw, temperature_c, humidity_percent, gas_indicator, validity_json, gateway_id, boot_id, packet_id, rssi_dbm, snr_db` |
| `routes` | `route_id, snapshot_id, created_at, algorithm, route_json, distance, distance_basis, estimated_time, urgency_delay_score, objective_cost, computation_ms, parameter_json` |
| `route_snapshots` | `snapshot_id, created_at, eligible_bins_json, state_json, distance_matrix_version` |
| `collection_events` | `event_id, bin_id, source, route_id, collected_at, notes` |
| `gas_baselines` | `bin_id, sensor_type, baseline_raw, sample_count, elevated_relative_ratio, established_at, notes` |

SQLite runs in WAL mode (`PRAGMA journal_mode=WAL`) with enforced foreign keys (`PRAGMA foreign_keys=ON`), transactions for state/history updates, UTC timestamps, and a unique partial index (`uq_bin_readings_physical_packet`) on `(bin_id, boot_id, packet_id)` for physical packets. Keep simulated readings distinguishable from measured observations in all exports.

## 16. Dashboard Requirements

### 16.1 Overview

- Physical connection status and last valid LoRa packet.
- Total bins, eligible bins, critical bins and offline bins.
- Explicit Physical / Simulated source labels on every bin.
- Current fill %, gas-response indicator, temperature and humidity.
- Last update and data-quality indicators.

### 16.2 Map and routing

- Show depot and all five configured bin locations.
- Color-code statuses and distinguish physical vs virtual locations.
- Connect stops in route order with numbered markers or an ordered list.
- Display distance, eligible bins served, priority-delay score and objective cost.
- Label synthetic map distances and estimated times accordingly.
- Show why a bin was excluded or flagged for attention.

### 16.3 Bin detail

Show time-series fill, raw gas response (MQ135 on `BIN_01` / simulated on virtual bins), temperature and humidity, status/priority history and the latest timestamp. Display RSSI/SNR only for the physical node and only when provided.

### 16.4 Simulation controls

Provide a compact operator panel to select a virtual bin, adjust fill level and environmental readings, simulate offline/urgent events, reset a scenario and trigger route optimization.

### 16.5 Algorithm comparison

Compare Conventional Fixed (all bins, separate reference), Eligible Fixed Order, Nearest Neighbor, Original Priority-Aware ACO, and SD-ACO using distance, estimated travel time, urgency delay, objective cost and compute time from the same snapshot. Show measured improvements only after experiments have been run.

## 17. Reliability, Performance and Security

- Keep the serial ingestion worker independent from web request handling and optimization.
- Recover automatically from transient serial disconnections where possible; expose connection errors and configurable reconnect behavior.
- Use a configurable stale timeout, initially 30 seconds for the 10-second physical telemetry interval (`configs/hardware.yaml`).
- Reject malformed packets and continue processing subsequent valid messages.
- Never replace disconnected physical telemetry with virtual readings.
- If optimization fails, retain the previous route labeled with its original generation timestamp and expose a fresh baseline route or an error; do not label stale routes as current.
- Bound simulation update rates and ACO workload. Target a responsive local dashboard and route computation within two seconds for the demo-sized graph; measure actual performance.
- Restrict operator simulation and configuration controls to an authorized/local context. Validate all inputs; avoid exposing an unauthenticated service to public networks.
- Keep the physical LoRa link's prototype limitations clear; custom point-to-point telemetry is not automatically authenticated or encrypted.

## 18. Testing and Evaluation Strategy

### 18.1 Physical hardware verification

| Test | Acceptance |
|---|---|
| Ultrasonic empty, partially filled, full container | Correct direction of fill change, plausible repeatable distance readings |
| MQ135 normal response | Raw 12-bit ADC readings and stable reference available; indicator follows configured relative-change rule (`1.5×`) |
| DHT11 | Valid temperature and relative humidity, failed samples flagged |
| LoRa link | Physical packet received correctly through ESP8266 USB serial |
| Disconnect/reconnect | Physical stale/offline state is visible; new valid telemetry restores online state |
| Malformed or duplicate packet | Reject/log without crashing or overwriting unrelated bins |

Test the gas indicator using safe approved test methods or controlled software replay of sensor values; do not intentionally create a hazardous gas exposure.

### 18.2 Backend and simulation verification

- Validate schema, database persistence and timestamp handling.
- Verify simulation updates, source labels, virtual scenario reset and offline transitions.
- Assert that virtual updates cannot modify BIN_01.
- Verify sensor failure is distinct from a zero reading.
- Verify the physical node and virtual bins appear simultaneously on the dashboard.
- Test priority calculations and thresholds at boundary values.
- Verify collection events and subsequent physical sensor updates.

### 18.3 Optimization verification

- Zero, one and multiple eligible bins.
- All bins critical and all bins below threshold.
- Nearby vs distant high-priority bins.
- Newly critical virtual or physical bin.
- Offline bin excluded and operator notified.
- Valid tours begin/end at depot, include the exact eligible set once and contain no duplicate visits.
- Compare objective and distances using identical input snapshots.
- With five eligible bins, optionally enumerate all 120 visit orders as an exact reference for ACO solution quality.

## 19. Experimental Metrics

| Metric | Definition |
|---|---|
| Total route distance | Sum of all route edge distances, including return to depot |
| Estimated travel time | Route distance divided by configured demo speed, with consistent units |
| Priority-weighted arrival delay | Normalized cumulative arrival distance weighted by priority |
| Objective cost | Shared weighted distance and urgency objective |
| Eligible service coverage | Eligible bins visited / eligible bins, when eligible count > 0 |
| Computation time | Measured optimizer runtime |
| Physical packet reception | Received/expected sequence counts within a defined test interval where sequence continuity is verified |
| Route recalculation latency | Time from accepted triggering event to updated route availability |

Evaluate Conventional Fixed, Eligible Fixed Order, Nearest Neighbor, Original ACO, and SD-ACO on identical graphs and snapshots (`python -m backend.optimization.benchmark`, with measured synthetic benchmark results recorded in `docs/ACO_EVALUATION_RESULTS.md`). Run both ACO variants with multiple recorded seeds and report mean, spread and best observed cost. Report both distance and urgency trade-offs: a route with higher distance can have lower total objective cost if urgent bins are served earlier, and do not assume SD-ACO strictly beats original ACO across every snapshot.

Use actual hardware logs and actual algorithm outputs. Clearly identify the software-generated scenario data and do not present simulated travel distance, fuel savings, emissions reduction or overflow reductions as observed real-world outcomes.

## 20. Repository Structure

```text
├── firmware/
│   ├── esp32_bin/
│   │   ├── esp32_bin.ino
│   │   ├── config.h
│   │   ├── sensors.h
│   │   └── README.md
│   ├── esp8266_gateway/
│   │   ├── esp8266_gateway.ino
│   │   ├── config.h
│   │   └── README.md
│   └── common/
│       └── telemetry_protocol.md
├── backend/
│   ├── config.py
│   ├── main.py
│   ├── api/
│   │   └── routes.py
│   ├── db/
│   │   ├── database.py
│   │   └── schema.py
│   ├── models/
│   │   ├── records.py
│   │   └── telemetry.py
│   ├── ingestion/
│   │   ├── packet_parser.py
│   │   ├── ports.py
│   │   ├── serial_diag.py
│   │   └── serial_worker.py
│   ├── services/
│   │   ├── telemetry.py
│   │   └── priority.py
│   ├── simulation/
│   │   └── simulator.py
│   ├── optimization/
│   │   ├── aco.py
│   │   ├── baseline.py
│   │   ├── benchmark.py
│   │   ├── cost.py
│   │   └── service.py
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── api/client.ts
│   │   ├── components/
│   │   ├── hooks/useWasteDashboard.ts
│   │   ├── types/api.ts
│   │   ├── utils/format.ts
│   │   ├── App.tsx
│   │   └── App.test.tsx
│   └── package.json
├── configs/
│   ├── hardware.yaml
│   ├── bins.yaml
│   ├── routing.yaml
│   └── scenarios.yaml
├── data/
├── docs/
├── PROJECT_STATUS.md
├── requirements.txt
├── .env.example
└── README.md
```

## 21. Implementation Milestones

| Milestone | Deliverable | Acceptance criterion | Current Status |
|---|---|---|---|
| M1 | ESP32 sensor node (`BIN_01`) | Distance, MQ135 and DHT11 readings visible in serial monitor | Compiled (`esp32:esp32:esp32`); bench upload pending |
| M2 | LoRa transmitter and ESP8266 gateway (`GW_01`) | Correct readings received on laptop via gateway serial | Compiled (`esp8266:esp8266:nodemcuv2`); RF link test pending |
| M3 | Backend ingestion and SQLite | Physical readings validated, persisted and returned by API | Done (verified via mocked/firmware-frame pytest) |
| M4 | Virtual-bin simulator | Four configurable virtual bins coexist with `BIN_01` | Done (verified via pytest) |
| M5 | Eligibility and priority engine | Bin states update from real and virtual observations | Done (verified via pytest) |
| M6 | Graph and baseline algorithms | Valid fixed-order and nearest-neighbor routes | Done (verified via pytest) |
| M7 | ACO | Valid priority-aware route and cost calculation | Done (verified via pytest & benchmark) |
| M8 | Dashboard | Live telemetry, source labels, graph and comparison | Done (verified via vitest, eslint, build) |
| M9 | Dynamic events and resilience | Route updates and offline/reconnect behavior demonstrated | Done (verified via pytest; physical reconnect pending) |
| M10 | Evaluation and documentation | Recorded hardware and algorithm tests; reproducible demo | In Progress (synthetic ACO results recorded; hardware logs pending) |

Available components are confirmed by the project owner. No implementation milestone is marked complete solely because the hardware is available or firmware compiles.

## 22. Demonstration Workflow

1. Power the ESP32 smart bin and connect the ESP8266 gateway to the laptop.
2. Start the backend with the gateway serial port and enable simulation.
3. Open the dashboard and verify one physical bin plus four virtual bins.
4. Change the physical bin's fill level with safe inert material and observe its live readings over LoRa.
5. Change a virtual bin to a critical fill level using the simulation controls.
6. Observe eligibility, priority and optimized route update.
7. Display baseline and ACO routes and computed metrics.
8. Optionally simulate a virtual-bin outage or disconnect the physical node to demonstrate truthful offline handling.
9. Restore normal operation and save the scenario output for reports and presentation.

## 23. Definition of Done

- [ ] One physical ESP32 node reads all three available sensors (firmware compiled; bench verification pending).
- [ ] ESP32-to-ESP8266 LoRa communication and gateway-to-laptop USB serial transfer work (firmware compiled; live RF link verification pending).
- [x] Backend receives, validates, and persists physical-format observations (`TelemetryService` + `packet_parser.py` + SQLite WAL verified in automated tests).
- [x] Four default virtual bins (`BIN_02`–`BIN_05`) feed the same telemetry and routing engine.
- [x] Source type is visible and virtual data never replaces physical data (`BIN_01` isolation enforced and tested).
- [x] Eligibility and priority calculation function for both sources.
- [x] Fixed-order, nearest-neighbor and ACO routes are implemented and compared.
- [x] Dynamic changes trigger valid route updates.
- [x] Dashboard displays live readings, offline conditions, route and comparison metrics.
- [ ] Evaluation is recorded honestly, with a clear distinction between measured hardware results and simulated routing scenarios (synthetic ACO benchmarks recorded in `docs/ACO_EVALUATION_RESULTS.md`; live hardware logs pending).
- [ ] README contains full setup, run, and live demonstration instructions (initial setup documented; final live demo runbook pending hardware verification).

## 24. Future Extensions

The architecture may later support additional real LoRa smart bins, long-range field trials, calibrated environmental sensing, measured waste weight, vehicle capacity constraints, multi-vehicle routing, real road-network distances or fill-level forecasting. These are not required for the present implementation.

## 25. Project Objective Statement

The revised hybrid prototype demonstrates how a physical LoRa-enabled smart waste bin and software-simulated distributed bins can supply a unified collection-planning engine. The central Ant Colony Optimization algorithm evaluates alternative routes based on current fill conditions, collection urgency and travel distance, thereby enabling adaptive waste collection planning within the constraints of the available hardware.
