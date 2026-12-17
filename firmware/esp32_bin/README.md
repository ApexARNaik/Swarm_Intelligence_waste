# ESP32 Smart Bin Firmware (`BIN_01`)

## Module Boundary
- **Role**: Physical sensing node (`source = PHYSICAL`, `bin_id = BIN_01`).
- **Sensors**:
  - Ultrasonic distance sensor (HC-SR04 assumed)
  - MQ2 gas sensor (raw ADC response only)
  - DHT11 temperature & relative humidity sensor
- **Radio**: LoRa transceiver configured to match `firmware/esp8266_gateway/`.
- **Excluded**: No Wi-Fi, no MQTT, no load cell/HX711, no local simulation.

## Before Writing Firmware Code
Confirm:
1. Exact ESP32 dev board model and pinout.
2. Exact LoRa module model, operating frequency (433/868/915 MHz), and SPI pins.
3. Voltage compatibility / divider requirements for HC-SR04 ECHO and MQ2 AO pins on 3.3V ESP32 GPIOs.
