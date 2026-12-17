# PRD — Swarm Intelligence Based Smart Waste Collection System

| Document field | Details |
|---|---|
| Version | 1.1 |
| Last updated | 2026-12-18 |
| Status | Revised prototype scope; implementation status not yet verified |
| Domain | IoT, LoRa, Swarm Intelligence, Route Optimization |
| Physical smart bins | 1 |
| Gateway | 1 ESP8266 with LoRa |
| Virtual smart bins | 4 by default; configurable |
| Optimization | Ant Colony Optimization (ACO) |
| Backend and dashboard | FastAPI, SQLite, React |

## 1. Executive Summary

The Swarm Intelligence Based Smart Waste Collection System combines a physical sensor-equipped waste bin with multiple software-simulated bins to demonstrate intelligent collection planning. The physical bin contains an ESP32, an ultrasonic sensor, an MQ2 gas sensor, a DHT11 temperature and humidity sensor, and a LoRa transceiver.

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
| ESP32 | 1 | Physical smart-bin controller |
| ESP8266 | 1 | LoRa receiving gateway |
| LoRa transceiver | 2 | One transmitter-side module and one receiver-side module |
| Ultrasonic sensor | 1 | Fill-level measurement |
| MQ2 gas sensor/module | 1 | Relative gas sensor response |
| DHT11 | 1 | Temperature and humidity |
| Prototype container | 1 | Physical waste bin |
| USB cables, suitable power supplies, jumper wires | As needed | Power and communication |
| Laptop | 1 | Serial receiver, backend, simulator and dashboard |

Assumption: the available ultrasonic sensor is an HC-SR04 or equivalent distance sensor. Confirm exact board and LoRa module models before assigning firmware pins or finalizing electrical connections.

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
  US[Ultrasonic sensor] --> N[ESP32 smart bin: BIN_01]
  MQ[MQ2 gas sensor] --> N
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

Responsibilities:

- Sample the ultrasonic sensor, MQ2 and DHT11.
- Filter invalid sensor values and preserve per-sensor validity.
- Attach the fixed ID BIN_01 and a monotonically increasing packet ID within each boot session.
- Transmit a compact telemetry message via LoRa periodically.
- Provide serial diagnostics for local sensor and transmission testing.

Default transmission interval: 5 seconds, configurable and subject to the chosen radio settings and applicable operating constraints.

### 6.2 ESP8266 gateway

Responsibilities:

- Initialize the receiving LoRa transceiver with matching radio parameters.
- Receive packets and record available RSSI/SNR metadata.
- Forward each validly received message to the laptop through USB serial.
- Print a distinct gateway-ready message and recognizable telemetry framing.
- Avoid generating simulated bin readings or modifying the physical sensor readings.

### 6.3 Integration requirements

- Configure both LoRa modules to use mutually compatible frequency, bandwidth, spreading factor, coding rate, sync word and packet format, as applicable to the exact hardware.
- Verify module frequency support and applicable radio regulations before transmission.
- Verify power-supply capacity and signal voltage compatibility for ESP32, ESP8266 and the exact sensor/radio modules before wiring. Use level interfacing where required.
- Define GPIO mappings in firmware configuration only after identifying the module pinouts.
- USB serial is the default gateway-to-laptop connection; configure the serial port and baud rate rather than hardcoding a machine-specific COM port.
- Keep diagnostic messages separate from machine-readable telemetry.

### 6.4 Sensor processing

**Ultrasonic fill sensing**

Measure the distance from the top-mounted sensor to the waste surface. Record an empty-container reference distance D_empty and a representative full-container distance D_full. Compute:

```text
fill_percent = 100 × (D_empty − D_current) / (D_empty − D_full)
```

Require D_empty > D_full, reject timeouts/invalid echoes, and clamp valid estimates to 0–100%. Apply a short median filter to reduce fluctuations. This is an estimated fill percentage based on surface height, not a measurement of true waste volume or mass.

**MQ2 gas sensing**

Store the raw ADC response (mq2_raw) and optionally compare the filtered response against an established normal-condition baseline. A configurable relative-change threshold may flag an elevated sensor response. Allow sensor stabilization and obtain the baseline under ordinary conditions. Do not report raw ADC readings as ppm, toxicity, verified decomposition, or evidence of a hazardous atmosphere. If a baseline is unavailable, display the raw reading and an UNKNOWN gas indicator.

**DHT11 environmental sensing**

Record temperature (°C) and relative humidity (%). Treat failed readings as unavailable rather than substituting zero. Display these values as contextual environmental conditions; thresholds, if configured, are demonstration indicators and not hazard diagnoses.

## 7. Telemetry Design

### 7.1 LoRa packet

Illustrative compact JSON payload (example numbers are not experimental readings):

```json
{
  "v": 1,
  "id": "BIN_01",
  "boot": "A7",
  "seq": 42,
  "d_cm": 8.7,
  "mq2": 740,
  "temp_c": 27.0,
  "rh": 65.0
}
```

Unavailable readings are null or accompanied by an explicit validity indicator. Keep messages within the packet limits of the selected radio implementation; a compact delimited encoding may be substituted if needed.

### 7.2 Normalized backend observation

```json
{
  "bin_id": "BIN_01",
  "source": "PHYSICAL",
  "gateway_id": "GW_01",
  "boot_id": "A7",
  "packet_id": 42,
  "received_at": "2026-12-18T09:00:00Z",
  "distance_cm": 8.7,
  "fill_percent": 78.0,
  "mq2_raw": 740,
  "gas_indicator": "NORMAL",
  "temperature_c": 27.0,
  "humidity_percent": 65.0,
  "rssi_dbm": -72,
  "snr_db": null
}
```

Values above illustrate the schema only; fill percentage is determined using the actual container configuration. Received time is assigned by the laptop in UTC. Source type is assigned by the trusted ingestion path, not inferred from sensor values.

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

- Default virtual bins: BIN_02 through BIN_05.
- Fixed, explicitly configured sample locations on a campus-style map.
- Configurable initial fill level and fill rate.
- Configurable raw gas response, temperature, humidity and sensor validity.
- Configurable update interval and seeded random variation for reproducible scenarios.
- Enable/disable simulation and reset virtual states independently of physical data.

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
G = 1 if elevated relative MQ2 response is valid, otherwise 0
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

A separate traditional all-bin fixed route may illustrate the impact of eligibility selection. Clearly distinguish this scenario from fair routing-algorithm comparisons, which use the same eligible set.

## 12. Ant Colony Optimization

### 12.1 Purpose

ACO searches for collection routes that account for both route distance and collection urgency. The problem is a priority-aware, single-vehicle routing problem with no measured weight constraint.

### 12.2 Inputs and outputs

Inputs: current eligible bins, priority scores, distance matrix, depot, algorithm parameters and deterministic seed (for experiments).

Outputs: ordered visit sequence, distance, estimated time if speed is configured, urgency-delay metric, objective cost, computation time and eligible/visited counts.

### 12.3 Heuristic and transition rule

For an ant at node i choosing an unvisited eligible node j:

```text
eta(i,j) = (epsilon + priority[j]) / (distance[i,j] + epsilon)
P(i,j) = tau(i,j)^alpha × eta(i,j)^beta
         / sum over allowed k of tau(i,k)^alpha × eta(i,k)^beta
```

tau is the pheromone value; alpha controls pheromone influence; beta controls heuristic influence; epsilon avoids division by zero. Ants construct valid tours without repeated bin visits.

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

| Parameter | Default |
|---|---:|
| Ants | 20 |
| Iterations | 50 |
| Alpha | 1.0 |
| Beta | 2.0 |
| Evaporation rho | 0.3 |
| Q | 1.0 |
| Initial pheromone | 1.0 |
| Random seed | Configurable |

These are starting values for implementation and experimentation, not tuned performance results.

### 12.7 Dynamic route updates

Recalculate when an eligible-bin set changes, a critical state is reached, priority changes materially, a bin goes offline/online, a collection event occurs or the operator requests optimization. Debounce repetitive changes and avoid overlapping optimizer runs. Save each route with its source telemetry snapshot and generation time. The MVP plans future collection from the depot, not mid-trip vehicle navigation.

### 12.8 Capacity assumptions

No load cell is available; therefore actual weight, load capacity and weight utilization are outside scope. Assume the demonstration vehicle can service all selected bins in one trip. No fabricated weight readings or capacity metrics are required. Future versions may support measured weight or explicitly modelled volumetric limits.

## 13. Software Technology Stack

| Layer | Technology |
|---|---|
| ESP32 and ESP8266 firmware | Arduino IDE / C++ |
| LoRa driver | Compatible Arduino library selected for exact modules |
| USB serial ingestion | Python, pyserial |
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| Database | SQLite |
| Optimizer | Python, NumPy (optional NetworkX) |
| Frontend | React + Vite |
| Map/graph | Leaflet or local coordinate/graph visualization |
| Tests | pytest and firmware/serial smoke tests |

All components run locally for the MVP.

## 14. Backend API Specification

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Backend, serial/gateway and simulator health |
| GET | /api/bins | Current physical and simulated bin states |
| GET | /api/bins/{bin_id} | Bin detail and data quality |
| GET | /api/bin-history/{bin_id} | Historical observations |
| POST | /api/route/optimize | Recalculate routes from current snapshot |
| GET | /api/route/current | Latest route and optimization metrics |
| GET | /api/route/comparison | ACO and baseline results for matching snapshot |
| POST | /api/simulation/scenario | Apply a virtual-bin scenario |
| PATCH | /api/simulation/bins/{bin_id} | Change simulated properties only |
| POST | /api/simulation/reset | Reset virtual bins |
| POST | /api/collection/events | Record operator-confirmed collection |

Physical observations enter via an internal serial ingestion service; simulation observations enter via the simulation service. A privileged telemetry API may be added later but is not required for USB serial operation. Operator controls must validate IDs and prevent writes to physical telemetry.

Illustrative route response:

```json
{
  "algorithm": "ACO",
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
| bins | bin_id, source, location_x, location_y, current_fill_percent, current_temperature_c, current_humidity_percent, current_mq2_raw, gas_indicator, status, priority, last_seen, last_service_at |
| bin_readings | reading_id, bin_id, source, received_at, distance_cm, fill_percent, mq2_raw, temperature_c, humidity_percent, gas_indicator, validity_json, gateway_id, boot_id, packet_id, rssi_dbm, snr_db |
| routes | route_id, snapshot_id, created_at, algorithm, route_json, distance, distance_basis, estimated_time, urgency_delay_score, objective_cost, computation_ms, parameter_json |
| route_snapshots | snapshot_id, created_at, eligible_bins_json, state_json, distance_matrix_version |
| collection_events | event_id, bin_id, source, route_id, collected_at, notes |

Use source-consistent foreign keys, transactions for state/history updates, UTC timestamps, and a unique physical-packet identity constraint. Keep simulated readings distinguishable from measured observations in all exports.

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

Show time-series fill, raw MQ2 response, temperature and humidity, status/priority history and the latest timestamp. Display RSSI/SNR only for the physical node and only when provided.

### 16.4 Simulation controls

Provide a compact operator panel to select a virtual bin, adjust fill level and environmental readings, simulate offline/urgent events, reset a scenario and trigger route optimization.

### 16.5 Algorithm comparison

Compare fixed order, nearest neighbor and ACO using distance, estimated travel time, urgency delay, objective cost and compute time from the same snapshot. Show measured improvements only after experiments have been run.

## 17. Reliability, Performance and Security

- Keep the serial ingestion worker independent from web request handling and optimization.
- Recover automatically from transient serial disconnections where possible; expose connection errors and configurable reconnect behavior.
- Use a configurable stale timeout, initially 30 seconds for a 5-second telemetry interval.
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
| MQ2 normal response | Raw ADC readings and stable reference available; indicator follows configured relative-change rule |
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

Evaluate fixed order, nearest neighbor and ACO on identical graphs and snapshots. Run ACO with multiple recorded seeds and report mean, spread and best observed cost. Report both distance and urgency trade-offs: a route with higher distance can have lower total objective cost if urgent bins are served earlier. No guarantee that ACO always outperforms baselines is assumed.

Use actual hardware logs and actual algorithm outputs. Clearly identify the software-generated scenario data and do not present simulated travel distance, fuel savings, emissions reduction or overflow reductions as observed real-world outcomes.

## 20. Suggested Repository Structure

```text
smart-waste-swarm/
├── firmware/
│   ├── esp32_bin/
│   │   └── esp32_bin.ino
│   ├── esp8266_gateway/
│   │   └── esp8266_gateway.ino
│   └── common/
├── backend/
│   ├── main.py
│   ├── api/
│   ├── models/
│   ├── ingestion/
│   │   ├── serial_worker.py
│   │   └── packet_parser.py
│   ├── services/
│   │   ├── telemetry.py
│   │   └── priority.py
│   ├── simulation/
│   │   └── simulator.py
│   ├── optimization/
│   │   ├── aco.py
│   │   ├── baseline.py
│   │   └── cost.py
│   └── tests/
├── frontend/
│   ├── src/
│   └── package.json
├── configs/
│   ├── hardware.yaml
│   ├── bins.yaml
│   ├── routing.yaml
│   └── scenarios.yaml
├── data/
├── docs/
├── requirements.txt
├── .env.example
└── README.md
```

## 21. Implementation Milestones

| Milestone | Deliverable | Acceptance criterion |
|---|---|---|
| M1 | ESP32 sensor node | Distance, MQ2 and DHT11 readings visible in serial monitor |
| M2 | LoRa transmitter and ESP8266 gateway | Correct readings received on laptop via gateway serial |
| M3 | Backend ingestion and SQLite | Physical readings validated, persisted and returned by API |
| M4 | Virtual-bin simulator | Four configurable virtual bins coexist with BIN_01 |
| M5 | Eligibility and priority engine | Bin states update from real and virtual observations |
| M6 | Graph and baseline algorithms | Valid fixed-order and nearest-neighbor routes |
| M7 | ACO | Valid priority-aware route and cost calculation |
| M8 | Dashboard | Live telemetry, source labels, graph and comparison |
| M9 | Dynamic events and resilience | Route updates and offline/reconnect behavior demonstrated |
| M10 | Evaluation and documentation | Recorded hardware and algorithm tests; reproducible demo |

Available components are confirmed by the project owner. No implementation milestone is marked complete solely because the hardware is available.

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

- [ ] One physical ESP32 node reads all three available sensors.
- [ ] ESP32-to-ESP8266 LoRa communication and gateway-to-laptop USB serial transfer work.
- [ ] Backend receives and persists actual physical observations.
- [ ] Four default virtual bins feed the same telemetry and routing engine.
- [ ] Source type is visible and virtual data never replaces physical data.
- [ ] Eligibility and priority calculation function for both sources.
- [ ] Fixed-order, nearest-neighbor and ACO routes are implemented and compared.
- [ ] Dynamic changes trigger valid route updates.
- [ ] Dashboard displays live readings, offline conditions, route and comparison metrics.
- [ ] Evaluation is recorded honestly, with a clear distinction between measured hardware results and simulated routing scenarios.
- [ ] README contains setup, run and demonstration instructions.

## 24. Future Extensions

The architecture may later support additional real LoRa smart bins, long-range field trials, calibrated environmental sensing, measured waste weight, vehicle capacity constraints, multi-vehicle routing, real road-network distances or fill-level forecasting. These are not required for the present implementation.

## 25. Project Objective Statement

The revised hybrid prototype demonstrates how a physical LoRa-enabled smart waste bin and software-simulated distributed bins can supply a unified collection-planning engine. The central Ant Colony Optimization algorithm evaluates alternative routes based on current fill conditions, collection urgency and travel distance, thereby enabling adaptive waste collection planning within the constraints of the available hardware.
