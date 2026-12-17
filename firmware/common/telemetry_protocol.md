# Firmware Shared LoRa & Serial Protocol Contract

Both `firmware/esp32_bin/` and `firmware/esp8266_gateway/` must adhere to this contract.

## 1. LoRa Radio Parameters (Must Match on Both Nodes)
Confirm hardware module capabilities and regional ISM band regulations before setting values:
- Frequency: TBD (`433 MHz` / `868 MHz` / `915 MHz` — verify exact transceiver module)
- Bandwidth: `125 kHz`
- Spreading Factor: `SF7`
- Coding Rate: `4/5`
- Sync Word: `0x12`

## 2. LoRa Payload (`json_v1`, UTF-8, <= 255 bytes)
```json
{"v":1,"id":"BIN_01","boot":"A7","seq":42,"d_cm":8.7,"mq2":740,"temp_c":27.0,"rh":65.0}
```
- Use JSON `null` (never `0` or `-1`) for any failed or timed-out sensor reading.

## 3. ESP8266 USB Serial Output (`115200` baud, `\n`-terminated)
- Startup ready marker: `GATEWAY_READY gateway_id=GW_01`
- Diagnostic logs: `[DIAG] <message>`
- Valid packet frame:
  `TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-72,"snr_db":8.5,"payload":<raw_lora_json>}`
