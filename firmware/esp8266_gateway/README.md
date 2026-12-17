# ESP8266 LoRa USB-Serial Gateway (`GW_01`)

## Overview
Receives `json_v1` LoRa packets from `BIN_01` via Ra-02 (SX1278) at `433.92 MHz` and forwards them to the laptop over USB serial (`115200` baud) framed as `TELEMETRY:{...}` with real `rssi_dbm` and `snr_db` metadata. No Wi-Fi, MQTT, or simulated readings.

---

## Confirmed Wiring Table (ESP8266 -> LoRa Ra-02 SX1278)

| Ra-02 Pin | ESP8266 GPIO | NodeMCU / D1 Mini Pin | Electrical / Safety Notes |
|---|---:|---|---|
| `3.3V` | — | `3V3` | **3.3V ONLY — do NOT connect to 5V** |
| `GND` | — | `GND` | Common ground |
| `SCK` | `GPIO 14` | `D5` | Hardware SPI SCK |
| `MISO` | `GPIO 12` | `D6` | Hardware SPI MISO |
| `MOSI` | `GPIO 13` | `D7` | Hardware SPI MOSI |
| `NSS` | `GPIO 5` | `D1` | Chip select |
| `RST` | `GPIO 16` | `D0` | Reset (GPIO16 cannot act as interrupt; valid for RST) |
| `DIO0` | `GPIO 4` | `D2` | Interrupt / RX done |

> Always attach the 433 MHz antenna to the Ra-02 before powering the board.

---

## Required Arduino Libraries & Board
- **Board Package**: `esp8266` (`3.1.2`) — Board: `NodeMCU 1.0 (ESP-12E Module)` (`esp8266:esp8266:nodemcuv2`)
- **Library**:
  - `LoRa` by Sandeep Mistry (`0.8.0`)
