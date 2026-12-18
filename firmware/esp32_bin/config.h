#pragma once

// =============================================================================
// ESP32 Smart Bin Transmitter Configuration (BIN_01)
// Confirmed GPIO mappings & radio parameters (PRD / hardware.yaml)
// =============================================================================

#define BIN_ID "BIN_01"
#define PROTOCOL_VERSION 1
#define SERIAL_BAUD_RATE 115200

// Transmission timing
#define TX_INTERVAL_MS 10000UL
#define DHT_STARTUP_SETTLE_MS 2000UL

// HC-SR04 Ultrasonic Sensor
#define PIN_US_TRIG 25
#define PIN_US_ECHO 26
#define US_TIMEOUT_US 30000UL
#define US_MIN_VALID_CM 2.0f
#define US_MAX_VALID_CM 400.0f
#define US_SAMPLE_COUNT 5
#define US_SAMPLE_DELAY_MS 30
#define US_EMPTY_CM 40.0f
#define US_FULL_CM 10.0f

// DHT11 Temperature & Humidity Sensor
#define PIN_DHT_DATA 27
#define DHT_MODEL DHT11
#define DHT_MIN_TEMP_C 0.0f
#define DHT_MAX_TEMP_C 50.0f
#define DHT_MIN_HUM_PCT 20.0f
#define DHT_MAX_HUM_PCT 90.0f

// MQ135 Gas Sensor (Raw 12-bit ADC only; never calibrated ppm)
#define GAS_SENSOR_TYPE "MQ135"
#define PIN_GAS_AO 32
#define PIN_MQ2_AO PIN_GAS_AO
#define GAS_ADC_BITS 12
#define GAS_SAMPLE_COUNT 20
#define GAS_SAMPLE_DELAY_MS 5

// LoRa Ra-02 (SX1278) SPI Pins
#define PIN_LORA_SCK 18
#define PIN_LORA_MISO 19
#define PIN_LORA_MOSI 23
#define PIN_LORA_NSS 21
#define PIN_LORA_RST 14
#define PIN_LORA_DIO0 22

// LoRa Radio Configuration (must match ESP8266 gateway)
#define LORA_FREQ_HZ 433920000L
#define LORA_TX_POWER_DBM 5
#define LORA_SPREADING_FACTOR 7
#define LORA_BANDWIDTH_HZ 125000L
#define LORA_CODING_RATE 5
#define LORA_SYNC_WORD 0x12
