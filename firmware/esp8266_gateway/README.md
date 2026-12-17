# ESP8266 LoRa Gateway Firmware (`GW_01`)

## Module Boundary
- **Role**: Transparent LoRa-to-USB-serial receiving bridge (`gateway_id = GW_01`).
- **Responsibilities**:
  - Initialize receiving LoRa module with RF settings matching `firmware/esp32_bin/`.
  - Print `GATEWAY_READY gateway_id=GW_01` after initialization.
  - Forward each valid received LoRa packet framed as `TELEMETRY:{...}` with available RSSI/SNR metadata.
  - Separate diagnostic output using `[DIAG]` prefixes.
- **Excluded**: No Wi-Fi, no MQTT, no simulated bin generation, no sensor modification.

## Before Writing Firmware Code
Confirm:
1. Exact ESP8266 board model (e.g., NodeMCU / Wemos D1 mini) and LoRa SPI pin mapping.
2. Exact LoRa module frequency and library compatibility.
