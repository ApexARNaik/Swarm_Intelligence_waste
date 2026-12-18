# Firmware Shared LoRa & Serial Protocol Contract

Both `firmware/esp32_bin/esp32_bin.ino` and `firmware/esp8266_gateway/esp8266_gateway.ino` implement this contract.

## 1. Confirmed LoRa Radio Parameters (Must Match on Both Nodes)
- **Module**: Ra-02 (SX1278)
- **Frequency**: `433.92 MHz` (`433920000L` Hz)
- **TX Power**: `5 dBm`
- **Bandwidth**: `125 kHz` (`125E3`)
- **Spreading Factor**: `SF7`
- **Coding Rate**: `4/5` (`setCodingRate4(5)`)
- **Sync Word**: `0x12`
- **CRC**: Enabled (`LoRa.enableCrc()`)

## 2. LoRa Payload (`json_v1`, UTF-8, <= 255 bytes)
```json
{"v":1,"id":"BIN_01","boot":"A7F2","seq":42,"d_cm":25.0,"mq2":740,"temp_c":27.0,"rh":65.0}
```
- `d_cm` is the filtered ultrasonic distance in cm; authoritative `fill_percent` calculation (`40 cm` empty, `10 cm` full) is performed in the Python backend.
- Use JSON `null` (never `0` or `-1`) for any failed or timed-out sensor reading.
- `mq2` is the legacy wire key carrying the physical **MQ135** raw 12-bit ADC (`0..4095`, 20-sample average) for backward compatibility; never interpret as calibrated ppm.

## 3. ESP8266 USB Serial Output (`115200` baud, `\n`-terminated)
- Startup ready marker: `GATEWAY_READY gateway_id=GW_01`
- Diagnostic logs: `[DIAG] <message>`, `[WARN] <message>`, `[ERR] <message>`
- Valid packet frame:
  `TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-72,"snr_db":8.5,"payload":{"v":1,"id":"BIN_01","boot":"A7F2","seq":42,"d_cm":25.0,"mq2":740,"temp_c":27.0,"rh":65.0}}`
