# Project Status

**Last Updated**: 2026-12-18  
**Single Source of Truth**: [`Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md`](Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md)  
**Current Phase**: Redesign & Enhancement Complete — Ready for Operator Review & Physical Bench Test

---

## Progress Summary

### Latest Improvements Completed
- [x] **MQ135 Sensor Correction & Persistent Baseline (`BIN_01`)**:
  - Updated sensor identification from MQ2 to **MQ135** across firmware (`firmware/esp32_bin/`), `configs/hardware.yaml`, documentation, and UI (`MQ135 RAW`), while keeping backward compatibility with legacy `"mq2"` wire keys and SQLite columns (no mandatory firmware reflash needed).
  - Added generic `gas_sensor_type`, `gas_raw`, `gas_baseline_raw`, `gas_deviation_percent`, `gas_baseline_configured`, and `gas_status_label` (`"Baseline not set"` until configured) fields.
  - Added SQLite `gas_baselines` persistence and `GET` / `POST` / `DELETE /api/bins/{bin_id}/gas-baseline` endpoints plus a **"Set Normal Baseline"** control for `BIN_01` that persists across backend restarts and classifies relative readings as `NORMAL` or `ELEVATED` (never ppm).
- [x] **Simplified 3-Section Dashboard (`Overview`, `Swarm Intelligence`, `Controls & Diagnostics`)**:
  - **Overview**: 3 summary KPI cards (Total bins, Bins requiring collection, Critical bins), stylized campus SVG collection map, Recommended Collection Sequence panel, and compact expandable Bin Monitoring cards.
  - **Controls & Diagnostics**: Consolidated virtual-bin simulation controls, MQ135 baseline calibration, and ESP8266 gateway / `BIN_01` hardware diagnostics.
- [x] **Stylized Campus SVG Map (`CampusMap.tsx`)**:
  - Replaced the Cartesian grid with stylized campus grounds, green spaces, buildings, illustrative walkways, recognizable depot/bin icons, `PHY`/`SIM` differentiation, status colors, directional route arrows, numbered stops, hover/click inspection card, and zoom/reset controls while keeping route geometry consistent with the synthetic routing graph.
- [x] **Swarm Intelligence Process Visualization & Improved Comparison (`SwarmIntelligenceView.tsx`, `aco.py`)**:
  - Extended `solve_aco` to return a bounded `OptimizationTrace` (`node_ids`, `candidate_routes_evaluated`, and up to `20` sampled iterations containing real `sampled_ant_tours` and `pheromone_matrix` values).
  - Built an interactive ACO replay canvas showing animated ant particles moving along real candidate tours, edge thickness/opacity driven by actual pheromone strength $\tau(i,j)$, emergent global-best route, and Play/Pause, Replay, Iteration Slider, and Speed (`0.5×`–`4×`) controls.
  - Added bar-chart comparison (Distance, Urgency Delay, Objective Cost) highlighting best measured results, identical-snapshot % improvement calculations, and the ACO convergence chart.

---

## Verified Build, Lint & Test Results

- **Backend Tests** (`python -m pytest backend/tests -v`): **43 passed** in `19.74s` (0 failed, 0 skipped) — includes gas baseline persistence/reclassification tests, legacy `mq2` + generic `gas` packet compatibility tests, and `OptimizationTrace` validation.
- **ESP32 Firmware Compile** (`arduino-cli compile --fqbn esp32:esp32:esp32 firmware/esp32_bin`): **exit code 0** (`305,660` bytes flash [23%], `22,372` bytes dynamic RAM [6%]).
- **Frontend Lint** (`npm run lint` in `frontend/`): **0 errors, 0 warnings**.
- **Frontend Tests** (`npm run test` in `frontend/`): **4 passed** in `2.87s` (`src/App.test.tsx`).
- **Frontend Production Build** (`npm run build` in `frontend/`): **succeeded in 5.57s** (`dist/index.html`, `dist/assets/index-QckEUq_E.css`, `dist/assets/index-tRaNoNZ4.js`).
- **Physical Hardware Verification**: Pending board upload and live bench testing.

---

## Exact Commands to Launch

1. **Start Backend** (Terminal 1; omit `SERIAL_PORT` for simulation-only or set `COMx` for live gateway):
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
2. **Start Frontend** (Terminal 2):
   ```powershell
   cd frontend
   npm run dev
   ```
   Open `http://127.0.0.1:5173`.
