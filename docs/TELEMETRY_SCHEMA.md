# Shared Telemetry Schema & Protocol Contract

Single source of truth: [Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md](../Swarm_Intelligence_Smart_Waste_Collection_PRD_v1.1.md) (Sections 6, 7, 8, 9, 14, 15).

This document defines the canonical data contracts shared across the ESP32 transmitter, ESP8266 USB-serial gateway, Python ingestion/simulation services, SQLite persistence layer, and React dashboard.

---

## 1. Over-the-Air LoRa Packet (`json_v1`)

Sent periodically by `BIN_01` (ESP32) over LoRa (default interval: `5s`, configurable).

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

| Field | Type | Constraints / Semantics |
|---|---|---|
| `v` | `int` | Protocol version; must equal `1`. |
| `id` | `string` | Fixed physical node identifier (`"BIN_01"`). |
| `boot` | `string` | Short per-boot session ID generated at ESP32 startup (used with `id` and `seq` for deduplication). |
| `seq` | `int` | Monotonically increasing packet counter (`>= 0`) within the boot session. |
| `d_cm` | `float \| null` | Median-filtered ultrasonic distance from top sensor to waste surface in cm. `null` on timeout/invalid echo. |
| `mq2` | `int \| null` | Raw ADC reading from MQ2 sensor (`>= 0`). Never reported as ppm or calibrated gas concentration. `null` if unavailable. |
| `temp_c` | `float \| null` | DHT11 temperature in °C. `null` on failed read (never substitute `0`). |
| `rh` | `float \| null` | DHT11 relative humidity in %. `null` on failed read (never substitute `0`). |

---

## 2. Gateway-to-Laptop USB Serial Framing

The ESP8266 gateway (`GW_01`) separates human-readable diagnostics from machine-readable telemetry lines.

- **Ready banner** (printed once after LoRa init):
  `GATEWAY_READY gateway_id=GW_01`
- **Diagnostic lines** (ignored by telemetry parser, logged for debugging):
  Prefixed with `[DIAG]` or `[WARN]` or `[ERR]`.
- **Telemetry frame** (one JSON object per line, newline-terminated `\n`):
  Prefixed with `TELEMETRY:` followed immediately by a single-line JSON object containing the received LoRa payload plus gateway radio metadata:

```text
TELEMETRY:{"gateway_id":"GW_01","rssi_dbm":-72,"snr_db":8.5,"payload":{"v":1,"id":"BIN_01","boot":"A7","seq":42,"d_cm":8.7,"mq2":740,"temp_c":27.0,"rh":65.0}}
```

- `rssi_dbm` (`float | int | null`): Receiver RSSI in dBm if provided by the LoRa library, else `null`.
- `snr_db` (`float | null`): Receiver SNR in dB if provided by the LoRa library, else `null`.
- The ESP8266 must **never** fabricate sensor readings or alter `payload` sensor fields.

---

## 3. Normalized Backend Observation

Both the serial ingestion worker (`source = "PHYSICAL"`) and the simulation service (`source = "SIMULATED"`) produce this normalized contract before passing observations to the shared `TelemetryService`.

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
  "snr_db": null,
  "validity": {
    "distance": true,
    "fill": true,
    "mq2": true,
    "temperature": true,
    "humidity": true
  }
}
```

### Normalization & Data Quality Rules

1. **Trusted Source Assignment**: `source` (`"PHYSICAL"` or `"SIMULATED"`) is assigned strictly by the ingestion pathway, never by payload fields.
2. **Physical Isolation**: Observations with `source == "SIMULATED"` are rejected if `bin_id == "BIN_01"`. Virtual inputs can never overwrite physical bin state, even when `BIN_01` is `OFFLINE`/`STALE`.
3. **Timestamps**: `received_at` is assigned on the laptop in UTC (ISO-8601 `Z`).
4. **Fill Calculation** (for physical ultrasonic readings):
   `fill_percent = clamp(100.0 * (D_empty - distance_cm) / (D_empty - D_full), 0.0, 100.0)` where `D_empty > D_full`.
5. **Gas Indicator Enum**: `"NORMAL"`, `"ELEVATED"`, `"UNKNOWN"`. When `mq2_raw` is `null` or no clean-air baseline is established (and not overridden in simulation), use `"UNKNOWN"`.
6. **Physical Deduplication**: Reject duplicate physical packets sharing `(bin_id, boot_id, packet_id)`. Log observable `packet_id` gaps within the same `boot_id`.
7. **Virtual Null Radio Fields**: For `source == "SIMULATED"`, `gateway_id`, `boot_id`, `packet_id`, `rssi_dbm`, and `snr_db` MUST be `null`.
8. **Partial Sensor Validity**: Retain valid fields in an observation even if another sensor in the same packet is `null` (`false` in `validity`).

---

## 4. Bin Status & Priority Contract

| Status Enum | Condition |
|---|---|
| `LOW` | Valid fill `0 <= fill_percent < 40` |
| `MEDIUM` | Valid fill `40 <= fill_percent < 60` |
| `HIGH` | Valid fill `60 <= fill_percent < 80` |
| `CRITICAL` | Valid fill `80 <= fill_percent <= 100` |
| `OFFLINE` / `STALE` | Physical bin exceeded `stale_timeout_sec` (default 30s) or virtual bin set offline |
| `UNKNOWN` | Online/recent bin with invalid or missing `fill_percent` |

**Priority formula** (PRD Section 9.2):
```text
F = fill_percent / 100.0
G = 1.0 if (gas_indicator == "ELEVATED" and validity.mq2) else 0.0
A = min(hours_since_last_service / age_reference_hours, 1.0) if last_service_at is known else 0.0
priority = 0.80 * F + 0.15 * G + 0.05 * A
```
If `fill_percent` is invalid/stale/offline, the bin is excluded from automatic routing and flagged for operator review.
