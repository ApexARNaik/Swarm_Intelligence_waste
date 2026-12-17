#pragma once

// =============================================================================
// ESP8266 LoRa USB-Serial Gateway Configuration (GW_01)
// Confirmed GPIO mappings & matching radio settings (PRD / hardware.yaml)
// =============================================================================

#define GATEWAY_ID "GW_01"
#define SERIAL_BAUD_RATE 115200
#define MAX_LORA_PAYLOAD_BYTES 255

// LoRa Ra-02 (SX1278) SPI Pins on ESP8266
// Hardware SPI: SCK=GPIO14 (D5), MISO=GPIO12 (D6), MOSI=GPIO13 (D7)
#define PIN_LORA_NSS 5    // D1
#define PIN_LORA_RST 16   // D0
#define PIN_LORA_DIO0 4   // D2

// LoRa Radio Configuration (must match ESP32 transmitter)
#define LORA_FREQ_HZ 433920000L
#define LORA_SPREADING_FACTOR 7
#define LORA_BANDWIDTH_HZ 125000L
#define LORA_CODING_RATE 5
#define LORA_SYNC_WORD 0x12
