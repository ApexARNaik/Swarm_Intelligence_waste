# ESP32 Smart Bin Transmitter (`BIN_01`)

## Overview
Reads the HC-SR04 ultrasonic sensor, MQ135 analog gas sensor (raw 12-bit ADC), and DHT11 temperature/humidity sensor every `10,000 ms`, transmitting compact `json_v1` packets over LoRa Ra-02 (SX1278) at `433.92 MHz`. No Wi-Fi, MQTT, load cell, or simulated values are used.

---

## Confirmed Wiring Table (ESP32 -> Peripherals)

| Module | Module Pin | ESP32 GPIO | Electrical / Safety Notes |
|---|---|---:|---|
| **HC-SR04** | `VCC` | `5V` (VIN) | Standard HC-SR04 requires 5V supply |
| **HC-SR04** | `GND` | `GND` | Common ground |
| **HC-SR04** | `TRIG` | `GPIO 25` | 3.3V output from ESP32 triggers 5V HC-SR04 |
| **HC-SR04** | `ECHO` | `GPIO 26` | **Use a 1kΩ / 2kΩ voltage divider** (5V ECHO -> 3.3V GPIO) unless using a 3.3V-tolerant variant |
| **DHT11** | `VCC` | `3.3V` | 3.3V-safe module supply |
| **DHT11** | `GND` | `GND` | Common ground |
| **DHT11** | `DATA` | `GPIO 27` | Pull-up resistor (4.7kΩ–10kΩ to 3.3V if bare sensor) |
| **MQ135** | `VCC` | `5V` (VIN) | Internal heater requires 5V supply |
| **MQ135** | `GND` | `GND` | Common ground |
| **MQ135** | `AO` | `GPIO 32` | ADC1 channel (safe alongside LoRa). Verify `AO <= 3.3V` under clean air / use divider if module outputs up to 5V |
| **LoRa Ra-02** | `3.3V` | `3.3V` | **3.3V ONLY — do NOT connect to 5V** |
| **LoRa Ra-02** | `GND` | `GND` | Common ground |
| **LoRa Ra-02** | `SCK` | `GPIO 18` | VSPI SCK |
| **LoRa Ra-02** | `MISO` | `GPIO 19` | VSPI MISO |
| **LoRa Ra-02** | `MOSI` | `GPIO 23` | VSPI MOSI |
| **LoRa Ra-02** | `NSS` | `GPIO 21` | Chip select |
| **LoRa Ra-02** | `RST` | `GPIO 14` | Reset |
| **LoRa Ra-02** | `DIO0` | `GPIO 22` | Interrupt / TX done |

> Always verify antenna attachment on the Ra-02 module **before** powering on to avoid damaging the SX1278 RF output stage.

---

## Required Arduino Libraries & Board
- **Board Package**: `esp32` by Espressif Systems (verified with `3.3.10`) — Board: `ESP32 Dev Module` (`esp32:esp32:esp32`)
- **Libraries**:
  - `LoRa` by Sandeep Mistry (`0.8.0`)
  - `DHT sensor library` by Adafruit (`1.4.6`)
  - `Adafruit Unified Sensor` (`1.1.15`)
