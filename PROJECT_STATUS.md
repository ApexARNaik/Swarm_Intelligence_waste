# Project Status

**Last Updated**: 2026-12-18  
**Single Source of Truth**: [`Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md`](Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md)  
**Current Phase**: Firmware (M1–M2) Implemented & Compiled — Ready for Physical Upload & End-to-End Hardware Testing

---

## Progress Summary

### Completed
- [x] **M0 — Repository, Config & Contracts**: Git repository, `.gitignore`, `.env.example`, `configs/*.yaml`, documentation, and `README.md`.
- [x] **M1 — ESP32 Smart Bin Transmitter Firmware (`firmware/esp32_bin/`)**:
  - Implemented `esp32_bin.ino`, `config.h`, and `sensors.h` using confirmed GPIO mappings (`HC-SR04`: 25/26, `DHT11`: 27, `MQ2`: 32, `Ra-02`: 18/19/23/21/14/22).
  - Median-filtered ultrasonic (`5` samples, `2–400 cm`, `30,000 us` timeout, `40 cm` empty / `10 cm` full diagnostic fill), `12-bit` MQ2 (`20` samples × `5 ms`, raw ADC only), independent DHT11 validation, `esp_random()` per-boot ID, monotonic `seq`, `json_v1` LoRa TX (`433.92 MHz`, `5 dBm`, `SF7`, `BW 125 kHz`, `CR 4/5`, `0x12`, `CRC=ON`, `10,000 ms` interval), and `null` for invalid sensors.
  - Compiled cleanly with `arduino-cli` (`esp32:esp32:esp32`). **Physical hardware bench/field test pending user upload.**
- [x] **M2 — ESP8266 LoRa Gateway Firmware (`firmware/esp8266_gateway/`)**:
  - Implemented `esp8266_gateway.ino` and `config.h` using confirmed GPIO mappings (`SCK=14/D5`, `MISO=12/D6`, `MOSI=13/D7`, `NSS=5/D1`, `RST=16/D0`, `DIO0=4/D2`).
  - Prints `GATEWAY_READY gateway_id=GW_01` after LoRa init, validates single-line JSON payloads, drops malformed/oversized RF frames safely, captures real `rssi_dbm` and `snr_db`, and emits `TELEMETRY:{...}` frames at `115200` baud with `[DIAG]`/`[WARN]`/`[ERR]` log separation.
  - Compiled cleanly with `arduino-cli` (`esp8266:esp8266:nodemcuv2`). **Physical LoRa reception test pending user upload.**
- [x] **M3–M9 — Backend, Simulation, Serial Ingestion, ACO & React/Vite Dashboard**: Implemented and verified (`42` backend pytest tests + frontend lint/vitest/build).

---

## Created & Modified Files (Firmware & Config Alignment Iteration)

- `configs/hardware.yaml` (confirmed GPIO pins, `433.92 MHz`, `5 dBm`, `10 s` TX interval, `40 cm` empty / `10 cm` full, `30,000 us` timeout, `20` MQ2 samples × `5 ms`, `baseline_raw: null`)
- `configs/bins.yaml` (updated `BIN_01` `d_full_cm: 10.0`)
- `firmware/common/telemetry_protocol.md`
- `firmware/esp32_bin/config.h`, `firmware/esp32_bin/sensors.h`, `firmware/esp32_bin/esp32_bin.ino`, `firmware/esp32_bin/README.md`
- `firmware/esp8266_gateway/config.h`, `firmware/esp8266_gateway/esp8266_gateway.ino`, `firmware/esp8266_gateway/README.md`
- `backend/tests/test_serial_ingestion.py`, `backend/tests/test_validation.py`, `backend/tests/test_simulation.py`
- `PROJECT_STATUS.md`

---

## Verified Compilation & Test Results

- **ESP32 Firmware Compile** (`arduino-cli compile --fqbn esp32:esp32:esp32 firmware/esp32_bin`): **exit code 0** (`305,644` bytes flash [23%], `22,372` bytes dynamic RAM [6%]).
- **ESP8266 Firmware Compile** (`arduino-cli compile --fqbn esp8266:esp8266:nodemcuv2 firmware/esp8266_gateway`): **exit code 0** (`242,328` bytes flash [23%], `28,308` bytes global RAM [35%]).
- **Backend Tests** (`python -m pytest backend/tests -v`): **42 passed** in `5.35s` (0 failed, 0 skipped), including literal firmware frame compatibility tests against `packet_parser.py`, `TelemetryService`, and SQLite.
- **Physical Radio / Sensor Verification**: **Not yet executed** (requires flashing both boards and bench testing).

---

## PRD Milestone Tracker

| Milestone | Deliverable | Status | Notes |
|---|---|---|---|
| **M0** | Repository, config, schema & boundaries | **DONE** | Complete |
| **M1** | ESP32 sensor node firmware | **COMPILED / PENDING TEST** | Compiled (`esp32:esp32:esp32`); awaiting upload & bench verification |
| **M2** | LoRa TX + ESP8266 gateway firmware | **COMPILED / PENDING TEST** | Compiled (`esp8266:esp8266:nodemcuv2`); awaiting upload & LoRa link verification |
| **M3** | Backend SQLite & serial ingestion | **DONE** | Verified with mocked streams & firmware frame tests |
| **M4** | Virtual-bin simulator (`BIN_02`–`BIN_05`) | **DONE** | Complete & verified |
| **M5** | Eligibility & priority engine | **DONE** | Complete & verified |
| **M6** | Graph & baseline algorithms | **DONE** | Complete & verified |
| **M7** | Ant Colony Optimization (ACO) | **DONE** | Complete & verified |
| **M8** | React + Vite dashboard | **DONE** | Complete & verified |
| **M9** | Dynamic events & resilience | **DONE** | Complete & verified |
| **M10** | Evaluation & documentation | **IN PROGRESS** | Hardware link & full demo validation pending upload |

---

## Next Steps (Physical Hardware Upload & Verification)

1. Verify electrical wiring (3.3V on both Ra-02 modules, antennas attached, voltage divider on HC-SR04 `ECHO`, MQ2 `AO` voltage check).
2. Flash `firmware/esp32_bin/esp32_bin.ino` and `firmware/esp8266_gateway/esp8266_gateway.ino`.
3. Run `python -m backend.ingestion.serial_diag --list-ports` and `--port COMx --baud 115200` to verify live LoRa packet reception.
4. Start the backend (`$env:SERIAL_PORT="COMx"`) and frontend (`npm run dev`) to verify end-to-end live telemetry on the dashboard.
