/*
 * ESP32 Smart Bin Transmitter Firmware (BIN_01)
 *
 * Sensors : HC-SR04 Ultrasonic (GPIO 25/26), DHT11 (GPIO 27), MQ135 AO (GPIO 32)
 * Radio   : LoRa Ra-02 SX1278 @ 433.92 MHz (SPI: 18/19/23, NSS: 21, RST: 14, DIO0: 22)
 * Scope   : No Wi-Fi, no MQTT, no simulated values, raw ADC MQ135 only.
 */

#include <Arduino.h>
#include <DHT.h>
#include <LoRa.h>
#include <SPI.h>
#include <esp_system.h>
#include <stdio.h>

#include "config.h"
#include "sensors.h"

static DHT dht(PIN_DHT_DATA, DHT_MODEL);
static char bootId[8] = {0};
static uint32_t seqCounter = 0;
static unsigned long lastTxMs = 0;
static bool loraReady = false;

static void generateBootId(char* outBuf, size_t bufLen) {
  uint32_t rnd = esp_random() & 0xFFFFU;
  snprintf(outBuf, bufLen, "%04X", static_cast<unsigned int>(rnd));
}

static bool initLoRaTransmitter() {
  SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_NSS);
  LoRa.setPins(PIN_LORA_NSS, PIN_LORA_RST, PIN_LORA_DIO0);

  if (!LoRa.begin(LORA_FREQ_HZ)) {
    return false;
  }

  LoRa.setTxPower(LORA_TX_POWER_DBM);
  LoRa.setSpreadingFactor(LORA_SPREADING_FACTOR);
  LoRa.setSignalBandwidth(LORA_BANDWIDTH_HZ);
  LoRa.setCodingRate4(LORA_CODING_RATE);
  LoRa.setSyncWord(LORA_SYNC_WORD);
  LoRa.enableCrc();
  return true;
}

static size_t buildTelemetryJson(
    char* outBuf,
    size_t bufLen,
    const char* boot,
    uint32_t seq,
    const SensorSnapshot& snap
) {
  char distStr[16];
  char mq2Str[16];
  char tempStr[16];
  char humStr[16];

  if (snap.distanceValid) {
    snprintf(distStr, sizeof(distStr), "%.1f", snap.distanceCm);
  } else {
    snprintf(distStr, sizeof(distStr), "null");
  }

  if (snap.mq2Valid) {
    snprintf(mq2Str, sizeof(mq2Str), "%d", snap.mq2Raw);
  } else {
    snprintf(mq2Str, sizeof(mq2Str), "null");
  }

  if (snap.tempValid) {
    snprintf(tempStr, sizeof(tempStr), "%.1f", snap.tempC);
  } else {
    snprintf(tempStr, sizeof(tempStr), "null");
  }

  if (snap.humidityValid) {
    snprintf(humStr, sizeof(humStr), "%.1f", snap.humidityPct);
  } else {
    snprintf(humStr, sizeof(humStr), "null");
  }

  int written = snprintf(
      outBuf,
      bufLen,
      "{\"v\":%d,\"id\":\"%s\",\"boot\":\"%s\",\"seq\":%lu,"
      "\"d_cm\":%s,\"mq2\":%s,\"temp_c\":%s,\"rh\":%s}",
      PROTOCOL_VERSION,
      BIN_ID,
      boot,
      static_cast<unsigned long>(seq),
      distStr,
      mq2Str,
      tempStr,
      humStr
  );

  if (written < 0 || static_cast<size_t>(written) >= bufLen) {
    return 0;
  }
  return static_cast<size_t>(written);
}

static void transmitTelemetryCycle() {
  SensorSnapshot snap = acquireAllSensors(dht);

  Serial.print(F("[DIAG] Sensors -> dist="));
  if (snap.distanceValid) {
    Serial.print(snap.distanceCm, 1);
    Serial.print(F("cm (diag_fill="));
    Serial.print(snap.diagnosticFillPct, 1);
    Serial.print(F("%)"));
  } else {
    Serial.print(F("INVALID(null)"));
  }

  Serial.print(F(", mq135_raw="));
  if (snap.mq2Valid) {
    Serial.print(snap.mq2Raw);
  } else {
    Serial.print(F("INVALID(null)"));
  }

  Serial.print(F(", temp_c="));
  if (snap.tempValid) {
    Serial.print(snap.tempC, 1);
  } else {
    Serial.print(F("INVALID(null)"));
  }

  Serial.print(F(", rh="));
  if (snap.humidityValid) {
    Serial.print(snap.humidityPct, 1);
  } else {
    Serial.print(F("INVALID(null)"));
  }
  Serial.println();

  char payload[256];
  uint32_t currentSeq = ++seqCounter;
  size_t payloadLen = buildTelemetryJson(
      payload, sizeof(payload), bootId, currentSeq, snap
  );

  if (payloadLen == 0) {
    Serial.println(F("[ERR] Telemetry JSON buffer overflow; packet skipped."));
    return;
  }

  if (!loraReady) {
    Serial.println(F("[ERR] LoRa radio not ready; cannot transmit."));
    return;
  }

  LoRa.beginPacket();
  LoRa.write(reinterpret_cast<const uint8_t*>(payload), payloadLen);
  int txStatus = LoRa.endPacket();

  if (txStatus == 1) {
    Serial.print(F("[DIAG] LoRa TX OK ("));
    Serial.print(payloadLen);
    Serial.print(F(" bytes): "));
    Serial.println(payload);
  } else {
    Serial.println(F("[ERR] LoRa endPacket() failed."));
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD_RATE);
  delay(200);

  pinMode(PIN_US_TRIG, OUTPUT);
  digitalWrite(PIN_US_TRIG, LOW);
  pinMode(PIN_US_ECHO, INPUT);

  analogReadResolution(GAS_ADC_BITS);
  dht.begin();

  generateBootId(bootId, sizeof(bootId));

  Serial.println();
  Serial.print(F("[DIAG] ESP32 Smart Bin Transmitter starting: id="));
  Serial.print(BIN_ID);
  Serial.print(F(" boot="));
  Serial.println(bootId);

  loraReady = initLoRaTransmitter();
  if (loraReady) {
    Serial.println(F("[DIAG] LoRa Ra-02 initialized at 433.92 MHz (SF7, BW125k, CR4/5, TX=5dBm)."));
  } else {
    Serial.println(F("[ERR] LoRa Ra-02 initialization failed. Check 3.3V power, SPI wiring, and antenna."));
  }

  // Allow DHT11 initial stabilization before first cycle
  delay(DHT_STARTUP_SETTLE_MS);
  transmitTelemetryCycle();
  lastTxMs = millis();
}

void loop() {
  unsigned long now = millis();
  if (now - lastTxMs >= TX_INTERVAL_MS) {
    lastTxMs = now;
    transmitTelemetryCycle();
  }
}
