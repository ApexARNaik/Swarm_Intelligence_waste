# Project Status

**Last Updated**: 2026-12-18  
**Single Source of Truth**: [`Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md`](Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md)  
**Current Phase**: Sensor-Driven Pheromone ACO (`SD_ACO`) & 3-Mode Swarm Dashboard Complete — Verified & Pushed

---

## Progress Summary

### Latest Upgrade — Sensor-Driven Pheromone ACO (`SD_ACO`) & 3-Mode Dashboard
- [x] **Sensor-Driven Pheromone Generation (`priority.py`, `telemetry.py`, `database.py`)**:
  - Added configurable $\gamma$ (`configs/routing.yaml` `sd_aco.gamma = 1.0`) and computed `sensor_attraction` ($S_j = \text{Priority}_j^\gamma$) alongside `Priority = 0.80F + 0.15G + 0.05A`, persisted in SQLite (`bins.sensor_attraction`) and exposed on `/api/bins`, `/api/route/current`, and `/api/route/comparison`.
  - Offline/stale bins clear `priority = 0.0` and `sensor_attraction = 0.0` cleanly and never enter automatic tours.
- [x] **SD-ACO Algorithm & Original ACO Preservation (`aco.py`, `optimization/service.py`)**:
  - Implemented `solve_sd_aco` (project-specific variant) with destination-dependent pheromone initialization ($\tau_{\text{initial}}(i, j) = \tau_{\text{base}} + \lambda \cdot S_j$, return-to-depot $= \tau_{\text{base}}$) and pure inverse-distance heuristic ($\eta(i, j) = 1 / (d_{ij} + \epsilon)$) to prevent urgency double-counting.
  - Preserved original `solve_aco`, running all 5 algorithms on identical eligible-bin snapshots: Conventional All-Bin Fixed (`ALL_BIN_FIXED` separate reference), Eligible Fixed Order (`FIXED_ORDER`), Nearest Neighbor (`NEAREST_NEIGHBOR`), Original ACO (`ACO`), and Sensor-Driven ACO (`SD_ACO` as primary active route) plus Exact Permutation Enumeration (`EXACT_OPTIMAL`).
  - Extended `OptimizationTrace` with `algorithm`, `sensor_attractions`, and `initial_pheromone_matrix` (Step 0).
- [x] **3-Mode Campus Map & Swarm Intelligence Dashboard (`CampusMap.tsx`, `RoutePanel.tsx`, `SwarmIntelligenceView.tsx`)**:
  - **Overview**: 3 KPI cards, Campus Map with **Mode A: Sensor Pheromone** (translucent digital attraction halos $S_j$), **Mode B: Swarm Optimization** (Step 0 initial sensor-driven matrix + real iteration replay & ant particles), and **Mode C: Final Route** (depot, skipped bins, numbered stops, directional arrows), plus `RoutePanel` comparing Conventional vs Demand-Driven distance and Original ACO vs SD-ACO cost, and compact `BinCardsGrid`.
  - **Swarm Intelligence**: Displays `SD_ACO` parameters ($\tau_{\text{base}}, \lambda, \gamma, \alpha, \beta, \rho$), per-bin digital attractions & initial edge pheromones, Step 0..50 trace player, 5-algorithm bar comparison, and dual `SD_ACO` vs `ACO` convergence curves.
  - **Controls & Diagnostics**: Retains virtual-bin controls (strictly isolated from `BIN_01`), persistent MQ135 baseline calibration (`Set Normal Baseline`), and ESP8266 serial gateway diagnostics.

---

## Verified Build, Lint, Benchmark & Test Results

- **Backend Tests** (`python -m pytest backend/tests -v`): **45 passed** in `12.80s` (0 failed, 0 skipped) — covers SD-ACO initial pheromone dependence on destination priority, evaporation/reinforcement bounds, fuller-bin attraction, post-collection attraction drop, offline exclusion, dynamic recalculation, source isolation, MQ135 baseline compatibility, and serial worker recovery.
- **Multi-Seed Algorithm Benchmark** (`python -m backend.optimization.benchmark`): Executed with centered `DEPOT` `(0.0, 0.0)` across 5 scenarios and 5 seeds `[7, 21, 42, 84, 128]`; full measured table saved in [`docs/ACO_EVALUATION_RESULTS.md`](docs/ACO_EVALUATION_RESULTS.md) (on 1–5 eligible bins, both `ACO` and `SD_ACO` achieved `0.00%` optimality gap against `EXACT_OPTIMAL`; Conventional All-Bin Fixed was `14.46 km` vs `4.53–14.26 km` demand-driven distance depending on eligible count).
- **Frontend Lint** (`npm run lint` in `frontend/`): **0 errors, 0 warnings**.
- **Frontend Tests** (`npm run test` in `frontend/`): **4 passed** (`src/App.test.tsx`, `4.39s`).
- **Frontend Production Build** (`npm run build` in `frontend/`): `tsc -b && vite build` succeeded in `3.17s` (`dist/index.html`, `dist/assets/index-HV-rJRrU.css`, `dist/assets/index-CBsNZa2f.js`).
- **ESP32 Firmware Compile** (prior check): `arduino-cli compile --fqbn esp32:esp32:esp32 firmware/esp32_bin` passed (`305,660` bytes flash); physical bench verification pending board upload/live gateway connection.

---

## Exact Commands to Launch & Verify

1. **Run Backend Tests & Benchmark**:
   ```powershell
   python -m pytest backend/tests -v
   python -m backend.optimization.benchmark
   ```
2. **Start FastAPI Backend** (Terminal 1; set `SERIAL_PORT=COMx` in `.env` when using live ESP8266 gateway):
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
3. **Start React + Vite Dashboard** (Terminal 2):
   ```powershell
   cd frontend
   npm run dev
   ```
   Open `http://127.0.0.1:5173`.
4. **Frontend Checks**:
   ```powershell
   cd frontend
   npm run lint
   npm run test
   npm run build
   ```
